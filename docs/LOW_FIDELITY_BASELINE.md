# low-fidelity baseline (100 ms snapshot grid)

the 100 ms snapshot detector was the best baseline before the lossless raw-tick (high-fidelity) test.

## setup

* **data:** 100 ms grid over deduplicated L2 books (`3,296` development / `1,051` selection / `1,064` final matches).
* **features:** **606 columns** covering per-slot L2 touch and depth, liquidity pulls, cross-contract sync (`sync50_1s`), expected-jump (`J`), and order flow.
* **target:** positives `[t0, label_end)` with `'t0'` shape (`1.0` through `min(t1 + 1s, VMS)`, `0.1` tail); `[t0 - 10s, t0)` ignored (not negative); hard-negative windows for flickers, near-misses, and VAR; `k=12` ordinary-tick thinning (~14.3M rows).
* **model:** lightgbm (`lr=0.03`, `num_leaves=31`, `min_data_in_leaf=200`, `feature_fraction=0.7`, `bagging_fraction=0.8`), plus a 300-tree side head (`home` vs `away`). deployed checkpoint used **613 trees**.

## held-out numbers (folds 2-3, 1,316 matches, 3,361 goals @ 1.0 FA/h)

* **total caught:** `82.5%` (`2,772 / 3,361`)
* **by `t0` / `+1 s` / `+2 s` / `+5 s`:** `0.7%` / `1.5%` / `4.0%` / `30.6%`
* **median `alert - t0`:** `6.68 s` (`p25 = 3.50 s`, `p75 = 11.86 s`, roughly `~0.25 s` after `VMS` and `~4.5 s` after `t1`)
* **side accuracy:** `~98.1-98.6%` on caught goals

on the later 2,041-match shared out-of-sample test (`5,567` goals), the low-fidelity model still beat the high-fidelity model by a wide margin (`4,696` vs `3,820` caught at `0.5 FA/h`), mostly because its time-grid negative sampling put false-alarm budget on busy top-league books instead of quiet illiquid games.
