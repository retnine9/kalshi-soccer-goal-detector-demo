# kalshi soccer goal detector (post-mortem & demo)

this is a write-up of a trading bot project that didn't pan out. the idea was to detect live soccer goals purely by watching kalshi's order books and buy stale contracts before market makers could pull their quotes.

couldn't make it profitable. every version lost money in realistic out-of-sample simulation. i stripped the repo down to just the write-up, the test results, and a small ~230-line offline demo (~12 MB) on 60 real matches so you can see what the model actually learns and where it runs into a wall.

## the idea

every soccer match on kalshi has 10 to 25 linked markets (moneyline, totals, spreads, btts, etc). when a goal happens, they don't all reprice on the exact same millisecond. usually one market moves first and the related ones lag behind for a second or two.

looking back with hindsight, buying still-unmoved contracts right when the first market twitched was worth **$155 to $222 per goal**. two or three seconds later, once multiple markets moved together, that dropped to **$45 to $49**, and a few seconds after that it was down to **$14**.

## why it didn't work

1. **market makers cancel way faster than the book can confirm a goal.**
   resting quotes get pulled a median **0.02 seconds** after the first contract moves, and fast takers sweep ~20% of the stale size inside **0.2 seconds**. watching only the order book, the model had to wait about **4.5 seconds** for enough trades and cross-market movement to be sure a goal happened. by then everyone else saw it too and the stale quotes were gone.

2. **in the first second, a goal looks like normal trading.**
   on the ~58% of goals where one contract moves early, that first second (~5¢ jump) looks pretty much identical to **~425 normal goal-free moves per hour**. even requiring 2 to 4 markets to move together within 3 seconds still fires **28 to 35 false alarms per hour** on near-misses and normal swings.

3. **false alarms lose ~10x more than catches make.**
   across 2,041 out-of-sample test matches (60 days, 1 false alarm/hour), **~80% of caught goals fired too late** anyway (net **-$46k** on real goals), while ~4,700 false alarms lost **-$842k to -$898k**. worse, about 2/3 of false alarms fire *before* prices move, so filters trying to avoid chasing already-moved books cut out ~88-89% of early catches while still letting plenty of false alarms through. every rule i tested lost money (**-$845/day** best case).

4. **going from 100 ms snapshots to raw tick-by-tick data didn't help.**
   the **low-fidelity** model sampled books every 100 ms (606 features). to check if rounding away sub-100 ms order flow was the bottleneck, i built a **high-fidelity** pipeline on **every single raw book update** (974 features across **416.4 million training rows**). it only fired about **50 ms** earlier, and actually caught fewer goals (`68.6%` vs `84.4%` at `0.5` FA/h) because busy major leagues produced ~10x more book updates than minor leagues, skewing the model away from liquid games. *(even its apparent profit on early catches came from two ~1¢ jackpot fills worth +$127.6k; without those two trades, early catches lost -$24.4k.)*

5. **waiting to confirm the goal and riding passive drift didn't work either.**
   after giving up on beating market makers, i tested a 4-second causal confirmation filter (which hit `80-89%` goal precision and an `80%` win rate on passive resting bids). it still lost **-6.3% to -32.0%** out-of-sample. VAR-disallowed goals and penalties look identical on the book at `t + 4 s`, crash `-8¢` to `-12¢/ct`, and fill ~2.5x more contracts on resting bids than clean goals do.

basically, an order-book-only model is just reacting to footprints left by people who already have faster stadium/scout feeds. normal live feeds like a tv stream, radio, or public sports api won't beat the makers either since they show up well after kalshi reprices. to win the snipe, you'd need an independent signal faster than the people already setting prices on the book.

## out-of-sample test results (`2,041` matches, `5,567` goals, `60` days)

| false-alarm budget | model | median delay after goal start | goals caught | false alarms | simulation pnl (no filter) | best val-picked filter pnl |
|---:|---|---:|---:|---:|---:|---|
| 0.5 / hr | **low-fidelity** (100 ms snapshots) | 6.90 s | **4,696** (84.4%) | 2,360 | -$534,097 | **-$845 / day** |
| 0.5 / hr | **high-fidelity** (every raw update) | 6.71 s | **3,820** (68.6%) | 2,353 | -$536,876 | **-$1,639 / day** |
| 1.0 / hr | **low-fidelity** | 6.85 s | **4,842** (87.0%) | 4,716 | -$879,905 | — |
| 1.0 / hr | **high-fidelity** | 6.76 s | **4,601** (82.6%) | 4,680 | -$952,003 | — |

## running the small demo (`demo/`)

the full 216 GB / 5,347-match dataset and numba engine aren't in this repo. instead, [`demo/`](demo/README.md) has **2 raw kalshi matches**, a compact **60-match feature table (~12 MB total)**, and a ~230-line script that runs offline in about 3 seconds:

```bash
pip install -r requirements.txt
python demo/run_demo.py
```

## what's in here

* [`POSTMORTEM.md`](POSTMORTEM.md) - full write-up covering the low-fidelity vs high-fidelity runs, why the pivots failed, and the passive confirmation-filter test
* [`docs/RESEARCH_FINDINGS.md`](docs/RESEARCH_FINDINGS.md) - order-book microstructure numbers, feature attribution, dead-end ml tests, and taker vs maker results
* [`docs/LOW_FIDELITY_BASELINE.md`](docs/LOW_FIDELITY_BASELINE.md) - setup and held-out numbers for the 100 ms snapshot baseline
* [`docs/results/`](docs/results/TEST_DECOMPOSITION.md) - raw out-of-sample test decomposition and ioc dollar-replay tables across all 2,041 shared test matches
* [`demo/`](demo/README.md) - 2 raw matches + 60-match feature table (~12 MB) + [`run_demo.py`](demo/run_demo.py)
