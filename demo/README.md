# concept demo (`demo/`)

this folder has a small, readable demo (~230 lines of python, ~12 MB total) that runs offline in ~3-4 seconds. it shows both what an order-book goal detector can learn (spotting goals out-of-sample) and what it can't (firing before multi-contract repricing and market-maker cancels).

```bash
pip install -r requirements.txt
python demo/run_demo.py
```

## 1. sample data (`demo/data/`)

* **`matches/<fx>/{orderbook.parquet, fills.parquet, match.json}`** - 2 full raw kalshi matches (~5.0 MB total) so you can inspect real L2 bids/asks and trade prints and see `build_match_features()` parse them live.
* **`features_60m.parquet`** (~6.5 MB) - the same 16 causal 1-second features pre-extracted across **60 real kalshi matches** (`40` train / `20` held-out test, `515k` rows), so lightgbm trains on a real sample (`121` train goals, `71` test goals) without bloating the repo with 150+ MB of raw books.
* **`goals.parquet`** and **`split.json`** - retrospective goal timestamps (`t0` goal onset, `t1` first move, `VMS` multi-contract reprice, scoring side) and the `40`/`20` train/test split.

## 2. what `demo/run_demo.py` does

1. **raw-data check:** runs `build_match_features()` directly on the 2 bundled raw matches and checks parity (`max diff = 0.0`) against `features_60m.parquet`.
2. **trains lightgbm on 40 real matches (`121` goals):** uses 16 cross-contract features (mid-price jumps over 1/3/5 s, count and fraction of contracts moving `>= 2¢` or `>= 5¢`, resting depth pulls, spread widening, trade-tape fill counts and volume).
3. **scores on 20 held-out test matches (`71` goals, `~48` session hours):** applies a 60-second cooldown latch at `0.5`, `1.0`, and `2.0` false alarms/hour and prints total goals caught, how many fired *before* `VMS`, and median detection delay.

## 3. how the full pipelines differed

the demo uses 1-second snapshots and 16 features so everything fits in one script. the full pipelines in [POSTMORTEM.md](../POSTMORTEM.md) scaled the same idea way further:

| dimension | concept demo | full low-fidelity pipeline | full high-fidelity pipeline |
|---|---|---|---|
| **dataset** | 60 matches (~12 MB bundled, 192 goals) | 5,347 matches (100 ms deduplicated grid) | 5,347 matches, **3.31B raw rows (216 GB)** |
| **time resolution** | 1-second snapshots | 100 ms snapshots | every raw order-book update (no rounding) |
| **features** | 16 cross-contract features | **606 features** across contract slots (`moneyline`, `total`, `spread`, `btts`, `team_total`, `first_to_score`) | **974 fused numba features** including intra-ms ordering, micro-ladders, and cross-match context |
| **training scale** | ~340k rows (~1 s on laptop) | ~14.3M rows (`k=12` thinning) | **416.4M kept rows** (`k=3` thinning), streamed on aws `m7a.48xlarge` (192 vCPU, 768 GiB RAM) |
| **direction & replay** | detection only | + 300-tree `home`/`away` side head + strict IOC sweep replay | + 300-tree side head + strict IOC sweep replay |

even going from 16 features to 974 lossless features across 416M rows didn't get past the maker cancel speed. see [POSTMORTEM.md](../POSTMORTEM.md) and [docs/RESEARCH_FINDINGS.md](../docs/RESEARCH_FINDINGS.md) for the full numbers.
