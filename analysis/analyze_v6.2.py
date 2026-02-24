#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Study2 v6.2 analyzer (robust, single-file).
Inputs: --input <jsonl> (merged log) OR --input <parts_dir> (directory with .jsonl parts)
Outputs (in --outdir):
  - round_level_derived.csv
  - job_level_derived.csv
  - cell_level_derived.csv   (includes p_logrank_vs_none, p_acceptance_vs_none)
  - cell_compact_table.csv   (cell -> n -> closure_rate -> mean_time -> mean_acceptance -> p_logrank -> p_acceptance)
"""
from __future__ import annotations
import argparse, json, os, sys, math
from pathlib import Path
from typing import Any, Dict, List, Iterable, Optional, Tuple

import numpy as np
import pandas as pd

stats = None  # optional; not required


ALLOWED_LEADERS = {"none", "democratic", "authoritarian", "charismatic"}
ALLOWED_UNC = {"LOW", "HIGH"}


def _safe_int(x):
    try:
        if x is None or (isinstance(x, float) and math.isnan(x)):
            return None
        return int(x)
    except Exception:
        try:
            return int(float(x))
        except Exception:
            return None


def _safe_float(x):
    try:
        if x is None:
            return None
        return float(x)
    except Exception:
        return None


def read_jsonl_file(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s:
                continue
            # guard: sometimes logs may include non-json text
            if not s.startswith("{"):
                continue
            try:
                rows.append(json.loads(s))
            except Exception:
                continue
    return rows


def read_jsonl_parts(dir_path: Path) -> List[Dict[str, Any]]:
    files = sorted([p for p in dir_path.glob("*.jsonl") if p.is_file()])
    if not files:
        raise FileNotFoundError(f"No .jsonl files found in: {dir_path}")
    all_rows: List[Dict[str, Any]] = []
    for fp in files:
        all_rows.extend(read_jsonl_file(fp))
    return all_rows


def logrank_p(t1: np.ndarray, e1: np.ndarray, t0: np.ndarray, e0: np.ndarray) -> float:
    """
    Two-sample log-rank test (approx, chi-square with 1 df).
    Returns p-value; np.nan if not computable.
    """
    try:
        t1 = np.asarray(t1, dtype=float); e1 = np.asarray(e1, dtype=int)
        t0 = np.asarray(t0, dtype=float); e0 = np.asarray(e0, dtype=int)
        if t1.size < 2 or t0.size < 2:
            return float("nan")
        # If no events in either group, undefined.
        if e1.sum() == 0 and e0.sum() == 0:
            return float("nan")

        times = np.unique(np.concatenate([t1[e1 == 1], t0[e0 == 1]]))
        if times.size == 0:
            return float("nan")

        O1 = 0.0
        E1 = 0.0
        V  = 0.0
        for t in times:
            n1 = np.sum(t1 >= t); n0 = np.sum(t0 >= t)
            d1 = np.sum((t1 == t) & (e1 == 1)); d0 = np.sum((t0 == t) & (e0 == 1))
            n = n1 + n0; d = d1 + d0
            if n <= 1 or d == 0:
                continue
            exp1 = d * (n1 / n)
            var  = (n1 * n0 * d * (n - d)) / (n**2 * (n - 1))
            O1 += d1
            E1 += exp1
            V  += var
        if V <= 0:
            return float("nan")
        z2 = (O1 - E1) ** 2 / V
        # chi-square 1 df
        return float(math.erfc(math.sqrt(z2/2.0)))  # chi2 sf, df=1
    except Exception:
        return float("nan")


def mannwhitney_p(x: np.ndarray, y: np.ndarray, n_perm: int = 5000, seed: int = 123) -> float:
    """Permutation p-value for difference in means (two-sided). No scipy dependency."""
    try:
        x = np.asarray(x, dtype=float); y = np.asarray(y, dtype=float)
        x = x[np.isfinite(x)]; y = y[np.isfinite(y)]
        if x.size < 2 or y.size < 2:
            return float("nan")
        rng = np.random.default_rng(seed)
        obs = float(np.mean(x) - np.mean(y))
        z = np.concatenate([x, y])
        n1 = x.size
        cnt = 0
        for _ in range(int(n_perm)):
            rng.shuffle(z)
            d = float(np.mean(z[:n1]) - np.mean(z[n1:]))
            if abs(d) >= abs(obs):
                cnt += 1
        return float((cnt + 1) / (n_perm + 1))
    except Exception:
        return float("nan")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="Path to merged .jsonl OR directory with parts .jsonl")
    ap.add_argument("--outdir", required=True, help="Output directory")
    args = ap.parse_args()

    in_path = Path(args.input)
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    if in_path.is_dir():
        raw = read_jsonl_parts(in_path)
    else:
        raw = read_jsonl_file(in_path)

    if not raw:
        raise RuntimeError("No parseable JSON objects found in input.")

    df = pd.DataFrame(raw)

    # Normalize key fields
    if "event" not in df.columns:
        raise RuntimeError("Input JSONL has no 'event' field.")
    df["event"] = df["event"].astype(str)

    # -----------------------
    # Round events (agents)
    # -----------------------
    round_df = df[df["event"] == "round"].copy()
    if not round_df.empty:
        round_df["round"] = round_df["round"].apply(_safe_int)
        round_df["acceptance"] = round_df["acceptance"].apply(_safe_float)
        round_df["close_signal"] = round_df.get("close_signal", 0).apply(_safe_int)
        # keep only minimal columns; tolerate missing
        keep_cols = ["version","job_key","scenario_id","uncertainty_level","leadership","run_idx","round",
                     "agent_id","role","acceptance","close_signal","message"]
        for c in keep_cols:
            if c not in round_df.columns:
                round_df[c] = None
        round_df = round_df[keep_cols]
    else:
        round_df = pd.DataFrame(columns=["version","job_key","scenario_id","uncertainty_level","leadership","run_idx","round",
                                         "agent_id","role","acceptance","close_signal","message"])

    # -----------------------
    # Manager events
    # -----------------------
    mgr_df = df[df["event"] == "manager"].copy()
    if not mgr_df.empty:
        mgr_df["round"] = mgr_df["round"].apply(_safe_int)
        keep_cols = ["version","job_key","scenario_id","uncertainty_level","leadership","run_idx","round","message","intent"]
        for c in keep_cols:
            if c not in mgr_df.columns:
                mgr_df[c] = None
        mgr_df = mgr_df[keep_cols].rename(columns={"message":"manager_message","intent":"manager_intent"})
    else:
        mgr_df = pd.DataFrame(columns=["version","job_key","scenario_id","uncertainty_level","leadership","run_idx","round","manager_message","manager_intent"])

    # -----------------------
    # Group events (job-level)
    # -----------------------
    group_df = df[df["event"] == "group"].copy()
    if group_df.empty:
        raise RuntimeError("No 'group' events found; cannot compute job-level outcomes.")

    # ensure columns exist
    needed = ["version","job_key","scenario_id","uncertainty_level","leadership","run_idx",
              "n_agents","max_rounds","consensus_round","censored","censor_reason",
              "closed_early","group_acceptance","plateau_mark_count","plateau_mark_rounds"]
    for c in needed:
        if c not in group_df.columns:
            group_df[c] = None

    group_df["n_agents"] = group_df["n_agents"].apply(_safe_int)
    group_df["max_rounds"] = group_df["max_rounds"].apply(_safe_int)
    group_df["consensus_round"] = group_df["consensus_round"].apply(_safe_int)
    group_df["censored"] = group_df["censored"].apply(_safe_int)
    group_df["closed_early"] = group_df["closed_early"].apply(_safe_int)
    group_df["group_acceptance"] = group_df["group_acceptance"].apply(_safe_float)

    job_df = group_df[needed].copy()

    # Derived survival columns
    job_df["time_to_event"] = job_df.apply(
        lambda r: r["consensus_round"] if pd.notna(r["consensus_round"]) else (r["max_rounds"] if pd.notna(r["max_rounds"]) else np.nan),
        axis=1
    )
    # event observed if consensus achieved (and not censored)
    job_df["event_observed"] = job_df.apply(
        lambda r: 1 if (pd.notna(r["consensus_round"]) and (0 if pd.isna(r["censored"]) else int(r["censored"])) == 0) else 0,
        axis=1
    )

    # Filter to valid cells (avoid NA leadership / unexpected labels)
    job_df["leadership"] = job_df["leadership"].astype(str)
    job_df["uncertainty_level"] = job_df["uncertainty_level"].astype(str)
    mask = job_df["leadership"].isin(ALLOWED_LEADERS) & job_df["uncertainty_level"].isin(ALLOWED_UNC)
    job_df_valid = job_df[mask].copy()

    # -----------------------
    # Round-level aggregation
    # -----------------------
    if not round_df.empty:
        ragg = (round_df
                .dropna(subset=["round"])
                .groupby(["job_key","scenario_id","uncertainty_level","leadership","run_idx","round"], dropna=False)
                .agg(
                    n_agents=("agent_id","count"),
                    mean_acceptance=("acceptance","mean"),
                    sd_acceptance=("acceptance","std"),
                    mean_close_signal=("close_signal","mean"),
                    any_close_signal=("close_signal", lambda x: int(np.any(np.array(list(x), dtype=float) == 1.0)))
                )
                .reset_index())
    else:
        ragg = pd.DataFrame(columns=["job_key","scenario_id","uncertainty_level","leadership","run_idx","round",
                                     "n_agents","mean_acceptance","sd_acceptance","mean_close_signal","any_close_signal"])

    # join job + manager info
    ragg = ragg.merge(job_df_valid[["job_key","scenario_id","uncertainty_level","leadership","run_idx","max_rounds","consensus_round","censored","censor_reason","closed_early","group_acceptance","plateau_mark_count","plateau_mark_rounds"]],
                      on=["job_key","scenario_id","uncertainty_level","leadership","run_idx"], how="left")
    ragg = ragg.merge(mgr_df, on=["job_key","scenario_id","uncertainty_level","leadership","run_idx","round"], how="left")

    # -----------------------
    # Cell-level summary + p-values
    # -----------------------
    cell = (job_df_valid
            .groupby(["uncertainty_level","leadership"], dropna=False)
            .agg(
                n=("job_key","count"),
                closure_rate=("event_observed","mean"),
                mean_time_to_event=("time_to_event","mean"),
                sd_time_to_event=("time_to_event","std"),
                mean_final_acceptance=("group_acceptance","mean"),
                sd_final_acceptance=("group_acceptance","std")
            )
            .reset_index())

    # p-values vs none baseline within each uncertainty level
    p_rows = []
    for unc, sub in job_df_valid.groupby("uncertainty_level", dropna=False):
        base = sub[sub["leadership"] == "none"]
        if base.empty:
            continue
        t0 = base["time_to_event"].to_numpy()
        e0 = base["event_observed"].to_numpy()
        a0 = base["group_acceptance"].to_numpy()
        for lead in sorted(ALLOWED_LEADERS - {"none"}):
            tgt = sub[sub["leadership"] == lead]
            if tgt.empty:
                continue
            p_lr = logrank_p(tgt["time_to_event"].to_numpy(), tgt["event_observed"].to_numpy(), t0, e0)
            p_acc = mannwhitney_p(tgt["group_acceptance"].to_numpy(), a0)
            p_rows.append({"uncertainty_level": unc, "leadership": lead,
                           "p_logrank_vs_none": p_lr, "p_acceptance_vs_none": p_acc})
        # baseline row
        p_rows.append({"uncertainty_level": unc, "leadership": "none",
                       "p_logrank_vs_none": np.nan, "p_acceptance_vs_none": np.nan})

    p_df = pd.DataFrame(p_rows) if p_rows else pd.DataFrame(columns=["uncertainty_level","leadership","p_logrank_vs_none","p_acceptance_vs_none"])
    cell = cell.merge(p_df, on=["uncertainty_level","leadership"], how="left")

    # Compact table for paper
    compact = cell[["uncertainty_level","leadership","n","closure_rate","mean_time_to_event","mean_final_acceptance","p_logrank_vs_none","p_acceptance_vs_none"]].copy()
    compact = compact.rename(columns={
        "mean_time_to_event": "mean_time",
        "mean_final_acceptance": "mean_acceptance",
        "p_logrank_vs_none": "p_logrank",
        "p_acceptance_vs_none": "p_acceptance",
    })

    # -----------------------
    # Save
    # -----------------------
    ragg.to_csv(outdir / "round_level_derived.csv", index=False)
    job_df_valid.to_csv(outdir / "job_level_derived.csv", index=False)
    cell.to_csv(outdir / "cell_level_derived.csv", index=False)
    compact.to_csv(outdir / "cell_compact_table.csv", index=False)

    print(f"[OK] Wrote: {outdir/'round_level_derived.csv'}")
    print(f"[OK] Wrote: {outdir/'job_level_derived.csv'}")
    print(f"[OK] Wrote: {outdir/'cell_level_derived.csv'}")
    print(f"[OK] Wrote: {outdir/'cell_compact_table.csv'}")


if __name__ == "__main__":
    main()
