"""Minimal, self-contained demo of the Kalshi soccer goal-detector concept.

Runs completely offline in ~4 seconds using real Kalshi L2 data in demo/data/:
  1. Verifies live feature extraction from 2 raw Kalshi matches (orderbook.parquet + fills.parquet)
     against the pre-extracted 60-match 1-second feature table (features_60m.parquet, ~6.5 MB)
  2. Trains a compact LightGBM model on 40 real matches (121 goals)
  3. Evaluates on 20 held-out test matches (71 goals, ~48 session hours) with a 60 s alert latch,
     showing both what the model learns (goal detection) and what it can't learn (beating VMS)

Usage:
    python demo/run_demo.py
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import lightgbm as lgb
import numpy as np
import polars as pl

DATA = Path(__file__).resolve().parent / "data"
US = 1_000_000

FEATURE_NAMES = [
    "max_abs_dmid_1s",
    "max_abs_dmid_3s",
    "max_abs_dmid_5s",
    "mean_abs_dmid_3s",
    "n_moved_2c_3s",
    "n_moved_2c_5s",
    "n_moved_5c_5s",
    "frac_moved_2c_3s",
    "depth_drop_frac_1s",
    "depth_drop_frac_3s",
    "n_depth_pull_3s",
    "mean_spread_change_3s",
    "fills_count_1s",
    "fills_count_3s",
    "fills_vol_3s",
    "n_markets_traded_3s",
]


def build_match_features(fx: str) -> tuple[np.ndarray, np.ndarray]:
    """Convert raw orderbook.parquet + fills.parquet into a causal 1-second feature matrix."""
    mdir = DATA / "matches" / fx
    meta = json.loads((mdir / "match.json").read_text(encoding="utf8"))
    start_s = int(meta["span_start_us"]) // US
    end_s = int(meta["span_end_us"]) // US
    grid_s = np.arange(start_s, end_s + 1, dtype=np.int64)
    n_t = grid_s.size

    # 1. Read YES-side order-book snapshots and extract top-of-book & depth per second
    ob = (
        pl.scan_parquet(mdir / "orderbook.parquet")
        .filter(pl.col("outcome_index") == 0)
        .select(
            "market_id",
            (pl.col("timestamp").dt.epoch("us") // US).alias("sec"),
            pl.col("bids").list.eval(pl.element().struct.field("price")).list.max().alias("bb"),
            pl.col("asks").list.eval(pl.element().struct.field("price")).list.min().alias("ba"),
            pl.col("bids").list.eval(pl.element().struct.field("size")).list.sum().fill_null(0.0).alias("b_depth"),
            pl.col("asks").list.eval(pl.element().struct.field("size")).list.sum().fill_null(0.0).alias("a_depth"),
        )
        .filter((pl.col("sec") >= start_s) & (pl.col("sec") <= end_s))
        .group_by(["market_id", "sec"])
        .agg(
            pl.col("bb").last(),
            pl.col("ba").last(),
            pl.col("b_depth").last(),
            pl.col("a_depth").last(),
        )
        .collect()
    )

    markets = sorted(ob["market_id"].unique().to_list())
    m_idx = {m: i for i, m in enumerate(markets)}
    n_m = len(markets)

    bb = np.full((n_t, n_m), np.nan, dtype=np.float32)
    ba = np.full((n_t, n_m), np.nan, dtype=np.float32)
    depth = np.full((n_t, n_m), np.nan, dtype=np.float32)

    secs = ob["sec"].to_numpy() - start_s
    mids_col = np.array([m_idx[m] for m in ob["market_id"].to_list()], dtype=np.int32)
    bb[secs, mids_col] = ob["bb"].to_numpy()
    ba[secs, mids_col] = ob["ba"].to_numpy()
    depth[secs, mids_col] = (ob["b_depth"] + ob["a_depth"]).to_numpy()

    # Forward-fill each contract's resting book state across seconds (strictly causal)
    for arr in (bb, ba, depth):
        for t in range(1, n_t):
            mask = np.isnan(arr[t])
            arr[t, mask] = arr[t - 1, mask]

    mid = 0.5 * (bb + ba)
    spread = ba - bb
    tot_depth = np.nansum(depth, axis=1)

    def lag_diff(a: np.ndarray, k: int) -> np.ndarray:
        out = np.full_like(a, np.nan)
        out[k:] = a[k:] - a[:-k]
        return out

    dmid_1s = np.abs(lag_diff(mid, 1))
    dmid_3s = np.abs(lag_diff(mid, 3))
    dmid_5s = np.abs(lag_diff(mid, 5))
    dspread_3s = lag_diff(spread, 3)

    depth_prev3 = np.full_like(depth, np.nan)
    depth_prev3[3:] = depth[:-3]
    depth_pull_3s = (depth_prev3 > 50.0) & (depth < 0.7 * depth_prev3)

    tot_drop_1s = np.zeros(n_t, dtype=np.float32)
    tot_drop_3s = np.zeros(n_t, dtype=np.float32)
    tot_drop_1s[1:] = np.clip((tot_depth[:-1] - tot_depth[1:]) / np.maximum(tot_depth[:-1], 1.0), -1.0, 1.0)
    tot_drop_3s[3:] = np.clip((tot_depth[:-3] - tot_depth[3:]) / np.maximum(tot_depth[:-3], 1.0), -1.0, 1.0)

    # 2. Aggregate raw trade fills onto the same 1-second grid
    fl = (
        pl.scan_parquet(mdir / "fills.parquet")
        .select(
            "market_id",
            (pl.col("timestamp").dt.epoch("us") // US).alias("sec"),
            pl.col("size").fill_null(0.0).alias("size"),
        )
        .filter((pl.col("sec") >= start_s) & (pl.col("sec") <= end_s))
        .group_by("sec")
        .agg(
            pl.len().alias("cnt"),
            pl.col("size").sum().alias("vol"),
            pl.col("market_id").n_unique().alias("n_mkts"),
        )
        .collect()
    )
    f_cnt = np.zeros(n_t, dtype=np.float32)
    f_vol = np.zeros(n_t, dtype=np.float32)
    f_mkt = np.zeros(n_t, dtype=np.float32)
    if fl.height:
        fsec = fl["sec"].to_numpy() - start_s
        f_cnt[fsec] = fl["cnt"].to_numpy()
        f_vol[fsec] = fl["vol"].to_numpy()
        f_mkt[fsec] = fl["n_mkts"].to_numpy()

    def roll_sum(v: np.ndarray, w: int) -> np.ndarray:
        cs = np.cumsum(np.insert(v, 0, 0.0))
        return np.pad(cs[w:] - cs[:-w], (w - 1, 0), mode="edge")

    def safe_row_mean(a: np.ndarray) -> np.ndarray:
        cnt = np.sum(np.isfinite(a), axis=1)
        tot = np.nansum(np.where(np.isfinite(a), a, 0.0), axis=1)
        return np.where(cnt > 0, tot / np.maximum(cnt, 1), 0.0)

    active = np.maximum(np.sum(np.isfinite(mid), axis=1), 1)
    X = np.column_stack([
        np.nan_to_num(np.max(np.where(np.isfinite(dmid_1s), dmid_1s, 0.0), axis=1), nan=0.0),
        np.nan_to_num(np.max(np.where(np.isfinite(dmid_3s), dmid_3s, 0.0), axis=1), nan=0.0),
        np.nan_to_num(np.max(np.where(np.isfinite(dmid_5s), dmid_5s, 0.0), axis=1), nan=0.0),
        safe_row_mean(dmid_3s),
        np.sum(dmid_3s >= 0.02, axis=1),
        np.sum(dmid_5s >= 0.02, axis=1),
        np.sum(dmid_5s >= 0.05, axis=1),
        np.sum(dmid_3s >= 0.02, axis=1) / active,
        tot_drop_1s,
        tot_drop_3s,
        np.sum(depth_pull_3s, axis=1),
        safe_row_mean(dspread_3s),
        f_cnt,
        roll_sum(f_cnt, 3),
        roll_sum(f_vol, 3),
        roll_sum(f_mkt, 3),
    ]).astype(np.float32)

    # Stamp each 1-second bucket at its causal close time (sec + 1) so no intra-second lookahead leaks
    return (grid_s + 1) * US, X


def paint_labels(ts_us: np.ndarray, goals_df: pl.DataFrame) -> np.ndarray:
    """1 = positive [t0, VMS + 5s), -1 = ignored early/post-goal buffer, 0 = normal play."""
    y = np.zeros(ts_us.size, dtype=np.int8)
    for row in goals_df.iter_rows(named=True):
        t0 = int(row["label_start_us"])
        vms = int(row["vms_us"])
        y[(ts_us >= t0 - 10 * US) & (ts_us < t0)] = -1
        y[(ts_us >= vms + 5 * US) & (ts_us < vms + 20 * US)] = -1
    for row in goals_df.iter_rows(named=True):
        t0 = int(row["label_start_us"])
        vms = int(row["vms_us"])
        y[(ts_us >= t0) & (ts_us < vms + 5 * US)] = 1
    return y


def latch_alerts(ts_us: np.ndarray, scores: np.ndarray, threshold: float, cooldown_s: int = 60) -> np.ndarray:
    """Fire when score >= threshold, then stay silent for cooldown_s seconds."""
    alerts = []
    last_t = -10**18
    for idx in np.flatnonzero(scores >= threshold):
        t = int(ts_us[idx])
        if (t - last_t) >= cooldown_s * US:
            alerts.append(t)
            last_t = t
    return np.asarray(alerts, dtype=np.int64)


def evaluate_at_fa_rate(
    eval_data: list[tuple[str, np.ndarray, np.ndarray, pl.DataFrame, float]],
    target_fa_per_h: float,
) -> dict:
    """Pick the threshold that matches target_fa_per_h across held-out matches and score catches."""
    total_h = sum(h for *_, h in eval_data)
    all_scores = np.concatenate([sc for _, _, sc, _, _ in eval_data])
    cand_thetas = np.unique(np.quantile(all_scores, np.linspace(0.95, 0.99995, 400)))

    best = None
    for theta in cand_thetas:
        caught, before_vms, total_goals, fas = 0, 0, 0, 0
        delays_t0, delays_vms = [], []
        for _, ts_us, sc, gdf, _ in eval_data:
            alerts = latch_alerts(ts_us, sc, float(theta))
            used = np.zeros(alerts.size, dtype=bool)
            for row in gdf.iter_rows(named=True):
                total_goals += 1
                t0, vms = int(row["label_start_us"]), int(row["vms_us"])
                hits = np.flatnonzero((alerts >= t0 - 10 * US) & (alerts <= vms + 20 * US) & (~used))
                if hits.size:
                    used[hits[0]] = True
                    caught += 1
                    dt0 = (alerts[hits[0]] - t0) / US
                    dvms = (alerts[hits[0]] - vms) / US
                    delays_t0.append(dt0)
                    delays_vms.append(dvms)
                    if dvms < 0.0:
                        before_vms += 1
            fas += int((~used).sum())
        fa_h = fas / max(total_h, 1e-9)
        err = abs(fa_h - target_fa_per_h)
        rec = {
            "fa_per_h": fa_h,
            "fas": fas,
            "caught": caught,
            "before_vms": before_vms,
            "goals": total_goals,
            "med_t0_s": float(np.median(delays_t0)) if delays_t0 else None,
            "med_vms_s": float(np.median(delays_vms)) if delays_vms else None,
        }
        if best is None or err < best[0]:
            best = (err, rec)
    return best[1]


def main() -> None:
    t0 = time.time()
    split = json.loads((DATA / "split.json").read_text(encoding="utf8"))
    goals = pl.read_parquet(DATA / "goals.parquet")
    feats = pl.read_parquet(DATA / "features_60m.parquet")

    # 1. Verify live raw-parquet feature extraction on the 2 bundled raw sample matches
    print("=== Step 1: Verify live feature extraction from raw Kalshi parquets ===")
    for fx in split["raw_sample"]:
        ts_live, X_live = build_match_features(fx)
        sub = feats.filter(pl.col("fixture_id") == fx)
        X_stored = sub.select(FEATURE_NAMES).to_numpy()
        max_diff = float(np.max(np.abs(X_live - X_stored)))
        print(f"  {fx}: {X_live.shape[0]:,} s x {X_live.shape[1]} features (max diff vs features_60m.parquet = {max_diff:.1e})")

    # 2. Build train matrix over 40 real matches
    train_set = set(split["train"])
    test_set = set(split["test"])
    tr_X, tr_y = [], []
    for fx in split["train"]:
        sub = feats.filter(pl.col("fixture_id") == fx)
        ts_us = sub["ts_us"].to_numpy()
        X = sub.select(FEATURE_NAMES).to_numpy()
        y = paint_labels(ts_us, goals.filter(pl.col("fixture_id") == fx))
        keep = y >= 0
        tr_X.append(X[keep])
        tr_y.append(y[keep])

    X_tr = np.vstack(tr_X)
    y_tr = np.concatenate(tr_y).astype(np.float32)
    w_tr = np.where(y_tr == 1, 10.0, 1.0).astype(np.float32)
    n_tr_goals = goals.filter(pl.col("fixture_id").is_in(list(train_set))).height

    print(f"\n=== Step 2: Train LightGBM on {len(train_set)} matches ({n_tr_goals} goals, {X_tr.shape[0]:,} rows) ===")
    dtrain = lgb.Dataset(X_tr, label=y_tr, weight=w_tr, feature_name=FEATURE_NAMES)
    bst = lgb.train(
        {
            "objective": "binary",
            "learning_rate": 0.04,
            "num_leaves": 15,
            "max_depth": 4,
            "min_data_in_leaf": 50,
            "feature_fraction": 0.8,
            "bagging_fraction": 0.8,
            "bagging_freq": 1,
            "lambda_l2": 5.0,
            "seed": 42,
            "verbose": -1,
        },
        dtrain,
        num_boost_round=100,
    )

    imp = bst.feature_importance(importance_type="gain")
    top_idx = np.argsort(imp)[::-1][:5]
    top_str = ", ".join(f"{FEATURE_NAMES[i]}" for i in top_idx)
    print(f"  Top features by gain: {top_str}")

    # 3. Evaluate on 20 held-out test matches
    eval_data = []
    for fx in split["test"]:
        sub = feats.filter(pl.col("fixture_id") == fx)
        ts_us = sub["ts_us"].to_numpy()
        X = sub.select(FEATURE_NAMES).to_numpy()
        sc = bst.predict(X)
        gdf = goals.filter(pl.col("fixture_id") == fx)
        eval_data.append((fx, ts_us, sc, gdf, ts_us.size / 3600.0))

    total_h = sum(h for *_, h in eval_data)
    n_te_goals = sum(g.height for _, _, _, g, _ in eval_data)
    print(f"\n=== Step 3: Held-out test evaluation ({len(test_set)} matches, {n_te_goals} goals, {total_h:.1f} session h) ===")
    for target_fa in (0.5, 1.0, 2.0):
        r = evaluate_at_fa_rate(eval_data, target_fa)
        pct = 100.0 * r["caught"] / max(r["goals"], 1)
        mt0 = f"{r['med_t0_s']:+.1f} s" if r["med_t0_s"] is not None else "n/a"
        mvms = f"{r['med_vms_s']:+.1f} s" if r["med_vms_s"] is not None else "n/a"
        print(
            f"  target {target_fa:.1f} FA/h -> {r['fa_per_h']:.2f} FA/h ({r['fas']:2d} FAs) | "
            f"caught {r['caught']:2d}/{r['goals']} ({pct:4.1f}%) | "
            f"before VMS: {r['before_vms']:2d}/{r['goals']} | "
            f"median delay vs t0: {mt0}, vs VMS: {mvms}"
        )

    print(f"\nDone in {time.time() - t0:.1f}s.")


if __name__ == "__main__":
    main()
