# research findings (low-fidelity & high-fidelity)

notes and numbers from the microstructure experiments across the 5,347-match L2 dataset.

## 1. pre-bundle book microstructure

* **multi-contract lag:** about 58% of kept goals have a single contract move >= 1 s before `VMS`. on those led goals, the leader's first second moves a median **~5¢** (~27% of the expected jump), which looks basically identical to **~425 goal-free single-contract moves/hour** (`~4¢`, 27%).
* **taker trade imbalance:** goal-direction taker volume >= $200 within 2 s on still-stale sibling contracts only has a likelihood ratio of ~3.7x (`6.7%` of led goals vs `1.8%` of goal-free moves).
* **simple multi-contract triggers:** requiring `K >= 2..4` contracts to move >= 2¢ within 3 s catches 81-98% of goals before `VMS`, but fires **27.5-34.7 false alarms/hour**. so the hard part isn't spotting multi-contract moves, it's separating real goal onsets from ~30/hour look-alike swings in real time.

## 2. why the detector fires when it does (low-fidelity attribution)

* goal-free ticks sit around log-odds `-5.0`.
* when the leader moves on a led goal, log-odds climb to `-2.3` (depth pulls `+0.6`, sync drops `+0.8`, time-since `+0.5`), sit flat for ~1 s, then cross threshold (`+1.4`) once trade fills (`+1.3`), cross-contract agreement (`+0.7`), price moves (`+0.7`), and sync drops (`+0.6`) line up.
* false alarms mostly hit threshold through **depth pulls + sync drops with zero or tiny fills** (median `0` fills on false alarms vs `34` fills on real goal alerts).

## 3. target, loss, and architecture dead ends

everything below was tested against the low-fidelity baseline on the 100 ms grid scorer at equal FA/h and didn't beat it:

* moving the target to `t1`, 2 s windows, or `t1 -> VMS`
* exponential earliness decay weights (`exp(-dt/tau)`): killed recall down to ~1-2% (only catching rare early-leader goals)
* hard-negative mining (top 400 goal-free ticks/match): no better than uniform sampling
* one-catch-per-goal (noisy-OR) loss: produced spiky single-tick scores (88% of false alarms lasted 1 tick vs 30% for the baseline)
* set-CNN over raw `(16 contracts x 3 s)` books: 1.4-2.5% of led goals caught at `t1` at 1 FA/h vs 2.4% baseline
* leader-gated two-line / leader-veto rules on stored scores: cut caught goals roughly in half (`1,504` / `834` vs `2,772`) without separating false alarms

## 4. taker, maker, and confirmation-filter reality check

| strategy | selection | held-out test | main failure mode |
|---|---|---|---|
| broad 5¢ IOC sweep (1 FA/h `all`) | negative | **-$14.7k to -$15.9k / day** | ~4,700 false alarms lose -$179 to -$192 each |
| best val-picked filter (`0.5 FA/h + toolate+stale2c`) | +$28/day (low-fid), -$161/day (high-fid) | **-$845/day (low-fid), -$1,639/day (high-fid)** | reprice filter drops ~88% of early catches; 20-30% of FAs still get through |
| selective veto + single-IOC | +$109/day | **+$109-$150/day** (earlier window) | all from 1-2% of matches (`-$34/day` ex-top-10); decayed in nov as makers pulled ~1 s faster |
| 4 s causal confirmation + passive ML bid (`w5s`) | +$77 / 300 matches (100 ct cap) | **-6.3% to -32.0%** (`$2,500` compounding) | 80% win rate wiped out by 10-20% VAR/penalty tail filling ~2.5x larger size on crashes |
| fading false alarms / quick post-goal taker round trips | negative | **-31% to -59% / -20% to -24%** | prices don't mean-revert within 10 s; wide post-goal spreads |
| passive match-winner maker rules | -2.47¢ to +0.06¢ / ct | not promoted | informed flow picks off slow resting bids (1 s arrival/cancel delay) |
| half-time over join maker rule (`T1`) | +1.42¢ / ct | **-1.61¢ / ct (-3.6%)** | selection luck; broke out-of-sample on oct 16-nov |
