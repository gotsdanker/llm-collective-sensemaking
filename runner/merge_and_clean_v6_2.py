#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Merge and deduplicate JSONL part files into a single clean dataset.

Usage:
    python3 runner/merge_and_clean_v6_2.py \
        --parts-dir results/parts_v6.2 \
        --output results/results_v6.2_merged_clean.jsonl

    Optionally pass extra result files:
        --extra results/results_v6.2.jsonl
"""
import argparse
import json
import glob
from collections import defaultdict
from pathlib import Path


MAX_ROUND_REQUIRED = 16


def load_jsonl(path):
    out = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def dedup_key(r):
    return (
        r.get("job_key"),
        r.get("event"),
        r.get("round"),
        r.get("agent_id"),
        r.get("timestamp_utc"),
    )


def main():
    ap = argparse.ArgumentParser(description="Merge and deduplicate JSONL parts")
    ap.add_argument("--parts-dir", default="results/parts_v6.2",
                     help="Directory with per-job .jsonl part files")
    ap.add_argument("--extra", nargs="*", default=[],
                     help="Additional .jsonl result files to include")
    ap.add_argument("--output", default="results/results_v6.2_merged_clean.jsonl",
                     help="Output path for the merged clean dataset")
    args = ap.parse_args()

    rows = []

    # Load parts
    for p in sorted(glob.glob(f"{args.parts_dir}/*.jsonl")):
        rows.extend(load_jsonl(p))

    # Load extra result files
    for rf in args.extra:
        if Path(rf).exists():
            rows.extend(load_jsonl(rf))

    print(f"Loaded raw rows: {len(rows)}")

    # Deduplication
    seen = set()
    deduped = []
    for r in rows:
        k = dedup_key(r)
        if k in seen:
            continue
        seen.add(k)
        deduped.append(r)

    print(f"After deduplication: {len(deduped)}")

    # Group by job
    by_job = defaultdict(list)
    for r in deduped:
        if "job_key" in r:
            by_job[r["job_key"]].append(r)

    # Filter incomplete jobs
    kept = []
    dropped_jobs = 0

    for job_key, events in by_job.items():
        has_group = any(e.get("event") == "group" for e in events)
        max_round = max(
            [e.get("round", 0) for e in events if isinstance(e.get("round"), int)],
            default=0
        )
        if has_group or max_round >= MAX_ROUND_REQUIRED:
            kept.extend(events)
        else:
            dropped_jobs += 1

    print(f"Dropped incomplete jobs: {dropped_jobs}")
    print(f"Final rows kept: {len(kept)}")

    # Sort and write
    kept.sort(
        key=lambda r: (
            r.get("job_key", ""),
            r.get("round", -1),
            r.get("event", ""),
            r.get("agent_id", ""),
        )
    )

    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        for r in kept:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"Written clean dataset to: {args.output}")


if __name__ == "__main__":
    main()
