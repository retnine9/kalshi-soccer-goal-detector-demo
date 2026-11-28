# post-mortem: why neither model made money

this covers how the project went from the **low-fidelity (100 ms snapshot)** detector to the **high-fidelity (raw tick-by-tick)** pipeline trained on 416.4M rows on an aws `m7a.48xlarge`, and why none of the versions or pivots could get past the market microstructure.

*(shorthand used below: `t0` = retrospective start of a goal window; `t1` = first contract to move; `VMS` = moment 2+ contracts reprice together; `FA/h` = false alarms per hour; `C3` = liquid major-league matches.)*

## 1. from low-fidelity to high-fidelity

**low-fidelity model (100 ms snapshot grid):**
* resampled deduplicated L2 books onto a 100 ms grid with **606 features** across contract slots (`moneyline`, `total`, `spread`, `team_total`, `btts`, `first_to_score`), cross-contract sync (`sync50_1s`), depth pulls, and fill bursts.
* trained on ~14.3M rows (`k=12` ordinary-tick thinning) with lightgbm (`lr=0.03`, `num_leaves=31`, `min_data_in_leaf=200`).
* held-out recall was ~82.5-87.5% at 1 FA/h, but median alert latency sat at **~6.7-6.9 s** after `t0` (~4.5 s after the first contract moved at `t1`, and ~0.25 s after `VMS`).

**high-fidelity model (lossless raw-row L2):**
* built to check if 100 ms grid rounding, deduplication, or missing microstructure features were what made the low-fidelity model slow.
* stored **5,347 matches / 3.31B raw YES order-book rows (216 GB)** losslessly, keeping zero-change reprints, hundredth-contract sizes, and half-cent (`px_per_cent=2`) quotes.
* built fused numba row-clock kernels for **974 features** (`fam_slow`, `fam_book`, `fam_win_g3`, `fam_event_core`, `fam_fine`, `fam_onset`, `fam_ladder`, `fam_fastagg`, `fam_focalms`, `f1t3`, `mkt_context`), strictly separating own-contract intra-ms order from cross-contract ms-close visibility.
* shifted target weights earlier: added ramped positive weight (`10%` mass) in `[t0 - 10 s, t0)` and decayed post-reprice weight (`0.01`) after `VMS + 0.5 s`.
* streamed **416,389,300 kept rows** (`k=3` quiet-row thinning) from 1,979 training matches into lightgbm 4.6.0 on an aws `m7a.48xlarge` (192 vCPU, 768 GiB RAM, 402.8 GB peak dataset RSS, ~1.04 KB/row). validation (`val300`) picked **200 trees** (`D=0.1852` at 1 FA/h; 500 and 1,000 trees were slightly worse).

## 2. why the high-fidelity model lost to the low-fidelity model

on **2,041 shared out-of-sample test matches** (5,567 goals, 4,724 session hours, 60 days; full breakdown in [TEST_DECOMPOSITION.md](docs/results/TEST_DECOMPOSITION.md)):

| metric (0.5 FA/h) | low-fidelity | high-fidelity |
|---|---:|---:|
| goals caught | **4,696 / 5,567** | **3,820 / 5,567** (-876) |
| median `alert - t0` | 6.90 s | 6.71 s |
| side accuracy | **98.6%** | 97.0% |
| top-league (`C3`) catch rate | **95.0%** | **58.0%** |

on goals both models caught, the high-fidelity model only fired about **50 ms earlier** (`-0.06 s` median at 0.5 FA/h, `-0.05 s` at 1 FA/h).

the reason it did worse came down to how negative weight scaled. the high-fidelity trainer weighted ordinary negatives per raw book update, while the scorer meters false alarms **per session hour**. busy major-league matches generate almost **10x** more raw updates per hour than quiet ones:

| busyness fifth | median raw rows/h | top-league (`C3`) share | low-fid FA/h | low-fid caught | high-fid FA/h | high-fid caught |
|---|---:|---:|---:|---:|---:|---:|
| quietest | 65,477 | 1% | 0.22 | 58.1% | **0.94** | 67.9% |
| 2 | 145,386 | 6% | 0.29 | 85.0% | 0.44 | 75.3% |
| 3 | 215,005 | 15% | 0.42 | 87.9% | 0.43 | 73.6% |
| 4 | 329,310 | 38% | 0.63 | 92.6% | 0.37 | 70.1% |
| busiest | 592,778 | 60% | 0.95 | 93.3% | **0.30** | **56.1%** |

because busy matches dominated training negative mass, the high-fidelity model pushed base scores way down on liquid top-league books. under a single global threshold, it burned its FA budget on quiet illiquid games and starved the liquid ones (`525` of its `876` extra misses were `C3` top-league goals).

## 3. why neither model works as a taker

**makers cancel in 20 ms while the model fires in seconds.**
across the dataset, market makers pull stale quotes a median **0.02 s** after `t1`, and fast takers sweep ~20% of displayed stale depth within **0.2 s**. even with lossless raw-row features, the high-fidelity model still fires ~4.4-4.5 s after `t1` (right around `VMS`, when the repricing is already public). on the 58% of goals where one contract moves >= 1 s early, that first second looks pretty much the same as ~425 goal-free single-contract moves per hour (`~5¢` vs `~4¢`).

**false alarms cost ~10x what catches make.**
in the strict IOC replay (sweep `touch..touch+5¢`, 50% displayed size, `$1k` cap, kalshi taker fees, passive exit after 180-600 s or settlement; see [REPLAY_LOW_FIDELITY_TEST.md](docs/results/REPLAY_LOW_FIDELITY_TEST.md) and [REPLAY_HIGH_FIDELITY_TEST.md](docs/results/REPLAY_HIGH_FIDELITY_TEST.md)):
* all 15 `(FA/h, filter)` combinations lost money on test for both models.
* at `1.0 FA/h` (`filter=all`), false alarms lost **-$842,281** (low-fidelity, `-$178.6`/FA) and **-$897,959** (high-fidelity, `-$191.9`/FA), while total catches lost **-$46,093** and **-$46,059**.
* the best validation-picked setting (`0.5 FA/h + toolate+stale2c`) still lost **-$50,691 (-$844.8/day)** for low-fidelity and **-$98,335 (-$1,638.9/day)** for high-fidelity on test.

**the `+$103k` before-VMS illusion and why reprice filters fail.**
at `0.5 FA/h`, the high-fidelity model's catches before `VMS` summed to `+$103,191` (939 goals) vs low-fidelity's `+$41,188` (889 goals). but:
1. almost all of that came from **two ~1¢ jackpot fills**: `26OCT09BVBSVW` (`+$82.9k`, where high-fidelity fired `7 ms` before `VMS` and low-fidelity fired at `VMS + 0.000 s`) and `26OCT14ROMRMA` (`+$44.7k`).
2. without those two trades, the rest of the before-VMS catches lost **-$24,358** on test (median **-$0.80** per catch).
3. filtering out alerts where the market already moved (`toolate`) kills **~88-89% of before-VMS catches** without stopping false alarms, because **~2/3 of false alarms fire before anything on the book has moved**, leaving 20-30% of false alarms untouched.

## 4. goal confirmation filter + passive moneyline drift

once stale-quote sniping was clearly dead, the next idea was to stop trying to beat market makers altogether: wait a few seconds to confirm a goal cleanly off the book, then rest a passive BUY bid on the scoring team's moneyline (`best_bid + 1¢`) to catch lagging retail flow.

on standing goals alone (`goals.parquet`), that looked pretty promising: resting a passive bid at `VMS + 5 s` made `+5.00¢/ct` (and didn't decay in late oct-nov), and even at `VMS + 12 s` it still made `+3.96¢/ct`.

to test it without survivorship bias, i built a strictly causal 4-second confirmation filter on validation (`300` matches, oct 10-24) requiring a held `>= +15¢` moneyline jump, opponent drop `<= -3¢`, `<= 2¢` fade from peak, spread `<= 6¢`, `>= 2` other contracts moving, and recent fills, then froze it and ran a compounding **$2,500 bankroll** replay on **500 held-out test matches** (oct 24-nov 7, 1 s arrival delay, pessimistic fills strictly `< my_bid`, capped at 50% of printed trade-through volume).

**what actually happened:**
* **it really does cull false alarms, and it's fast enough to catch the drift.** precision jumped from raw low/high-fidelity's `50-67%` up to **`79.7%`** at median **`VMS + 3.5 s`** (`184` real goals, `47` non-goal/VAR triggers). adding a signed `Totals UP >= +10¢` check on validation cleanly stripped out red cards with zero lost goals (`86.9%` precision, topping out at `89.4%` at `Totals UP >= +30¢`). real standing goals still drifted up **`+1.72¢` to `+3.01¢/ct`**, and **`80.3%` of filled trades won** (`53/76` hit a `+6¢` passive sell target).
* **it still lost money out-of-sample across every config.** on the 500 held-out test matches (`bid_win = 5 s` to dodge late VAR crashes, `10%` risk/trade):
  * passive buy -> taker exit (`+180 s`): **$2,334 (-6.6%, 14.2% max DD)** (`GOAL_OK +$140`, `FA/VAR -$306`)
  * passive buy -> passive `+6¢` sell (`300 s` fallback): **$2,342 (-6.3%, 15.2% max DD)** (`GOAL_OK +$150`, `FA/VAR -$308`)
  * widening the resting bid window to `10 s` or raising risk to `20%` made it worse (**-11.4% to -32.0%**).
* **why an 80% win rate still loses:**
  1. **hard L2 precision ceiling (~89%):** even with strict multi-contract and totals rules, VAR-disallowed goals and penalties produce the exact same order-book shock as real goals at `t + 4 s`.
  2. **volume-weighted adverse selection:** that remaining 10-20% tail loses **`-8¢` to `-12¢/ct`** (4-6x the winner) *and* fills **~2.5x more contracts** on resting bids (median `250` cts vs `100` cts on validation) because crashes dump huge volume straight through your bid while clean goals rise away from it. just 9 trades losing `> 15¢` wiped out all 61 winners.
  3. **no clean fix on L2 alone:** stop-losses (`-4¢` to `-10¢`) made validation worse because real goals themselves dip `5.2¢` in post-goal spread noise before drifting up. switching to taker entry to kill passive adverse selection shrank `GOAL_OK` down to `+0.5¢` to `+0.7¢/ct` after spread + 2x taker fees, losing `-1.5¢` to `-2.1¢/ct` overall. filtering to lower/non-VAR leagues was actually worse (`77.0%` precision vs `82.2%` on major leagues).

so a causal L2 confirmation filter is genuinely decent at spotting goals fast (`~87-89%` precision at `VMS + 3.5 s` with zero external feeds), which is a decent finding on its own, just not enough to survive the asymmetric VAR/adverse-selection math of passive trading.

## 5. why the other pivots didn't save it

* **narrow selective taker rule:** an early-goal veto lightgbm plus a strict single-IOC contract filter (`reward/cost >= 2`, `< 30%` moved, `<= 300` contracts, `$1k` cap) made **+$109 to $150/day** held-out alongside low-fidelity alerts. but 100% of that profit came from **1-2% of matches** (dropping the top 10 matches flipped it to **-$34/day**), +300 ms latency cut it in half, and it **decayed in late oct-nov** as makers started pulling stale size ~1 s earlier (`~85 -> 34-41` contracts).
* **passive soccer market making:** testing 5 match-winner quoting rules and 3 totals/btts rules under a realistic 1 s arrival/cancel queue replay showed slow resting orders get picked off by informed goal/news flow. every match-winner rule failed selection (`-2.47¢` to `+0.06¢`/contract), and the one totals rule that passed selection (`+1.42¢`/contract) fell to **-1.61¢/contract (`-3.6%`)** on the oct 16-nov held-out split.
