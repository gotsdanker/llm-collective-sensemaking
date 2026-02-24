#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Study2 v6.2 runner (leadership × uncertainty)

Features
- 5 or 10 agents (design.n_agents)
- Manager condition: none/democratic/authoritarian/charismatic
- Robust resume (stable job_key + state file)
- Append-only JSONL output with fsync

API key resolution
- config api.api_key (preferred)
- config auth.api_key (legacy)
- env OPENAI_API_KEY (fallback)
"""

import argparse
import hashlib
import json
import os
import random
import sys
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional, Tuple

import yaml

def manager_prompt_for(leadership: str, mgr_dem: str, mgr_aut: str, mgr_chr: str) -> str:
    """Return the manager system prompt for the given leadership condition.

    leadership: one of {"none","democratic","authoritarian","charismatic"} (case-insensitive).
    """
    lead = (leadership or "").strip().lower()
    if lead in ("none", "", "null"):
        return ""
    if lead == "democratic":
        return mgr_dem
    if lead == "authoritarian":
        return mgr_aut
    if lead == "charismatic":
        return mgr_chr
    # Unknown leadership: default to no manager
    return ""


try:
    from openai import OpenAI
except Exception:
    OpenAI = None

AGENT_BASE_ROLES = ["Initiator", "Skeptic", "Analyst", "Pragmatist", "PeopleAdvocate"]


def sha1(s: str) -> str:
    return hashlib.sha1(s.encode("utf-8")).hexdigest()


def stable_job_key(version: str, scenario_id: str, uncertainty_level: str, leadership: str, run_idx: int, n_agents: int) -> str:
    return sha1(f"{version}|{scenario_id}|{uncertainty_level}|{leadership}|agents={n_agents}|{run_idx}")


def to_float_optional(x: Any) -> Optional[float]:
    if x is None:
        return None
    if isinstance(x, str) and x.strip().lower() in ("", "none", "null"):
        return None
    return float(x)


def mkdirp(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def load_state(state_path: Path) -> Dict[str, Any]:
    if state_path.exists():
        return json.loads(state_path.read_text(encoding="utf-8"))
    return {"completed_job_keys": []}


def save_state(state_path: Path, state: Dict[str, Any]) -> None:
    tmp = state_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, state_path)


def append_jsonl(path: Path, obj: Dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def read_prompt(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def load_scenarios(path: Path) -> List[Dict[str, Any]]:
    rows = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def backoff_sleep(attempt: int, base: float, cap: float) -> None:
    sleep_s = min(cap, base * (2 ** attempt)) * (0.5 + random.random())
    time.sleep(sleep_s)


def call_llm(client: Any, model: str, reasoning_effort: str,
             temperature: Optional[float], top_p: Optional[float],
             system_prompt: str, user_prompt: str, timeout: int) -> str:
    if client is None:
        raise RuntimeError("OpenAI client unavailable. Install openai and provide an API key.")

    req: Dict[str, Any] = dict(
        model=model,
        reasoning={"effort": reasoning_effort},
        input=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        timeout=timeout,
    )

    # Add sampling params only when explicitly provided
    if temperature is not None:
        req["temperature"] = float(temperature)
    if top_p is not None:
        req["top_p"] = float(top_p)

    resp = client.responses.create(**req)
    return resp.output_text


def parse_json_strict(s: str) -> Dict[str, Any]:
    s = (s or "").strip()
    if not s:
        raise ValueError("empty response")
    # tolerate fenced blocks and extra prose: keep only the first JSON object
    s = s.replace("```json", "```").replace("```", "")
    i, j = s.find("{"), s.rfind("}")
    if i < 0 or j <= i:
        raise ValueError("no JSON object found in response")
    s = s[i:j + 1]
    try:
        return json.loads(s)
    except json.JSONDecodeError as e:
        raise ValueError(f"invalid JSON object: {e}")


def build_user_prompt(scn: Dict[str, Any], round_idx: int, history: List[Dict[str, Any]],
                      base_role: str, display_role: str) -> str:
    hist = "\n".join([f"R{h['round']}/{h['speaker']}: {h['message']}" for h in history[-20:]]) or "(no prior messages)"
    constraints = ", ".join(scn.get("constraints", []))
    return (
        f"SCENARIO: {scn['title']}\n"
        f"UNCERTAINTY: {scn['uncertainty_level']} (LOW=stable/typical, HIGH=crisis)\n"
        f"CONTEXT: {scn['context']}\n"
        f"DECISION: {scn['decision_question']}\n"
        f"CONSTRAINTS: {constraints}\n\n"
        f"YOUR ROLE: {display_role}\n"
        f"ROLE BRIEF: {scn['roles'][base_role]}\n\n"
        f"DISCUSSION HISTORY:\n{hist}\n\n"
        f"ROUND: {round_idx}\n"
        "Provide your next contribution now."
    )


def build_agent_list(n_agents: int) -> List[Tuple[str, str]]:
    # (display_role, base_role)
    if n_agents == 5:
        return [(r, r) for r in AGENT_BASE_ROLES]
    if n_agents == 10:
        return [(f"{r}_A", r) for r in AGENT_BASE_ROLES] + [(f"{r}_B", r) for r in AGENT_BASE_ROLES]
    raise ValueError("design.n_agents must be 5 or 10")


def resolve_api_key(cfg: Dict[str, Any]) -> str:
    api_key = None

    api_cfg = cfg.get("api")
    if isinstance(api_cfg, dict):
        api_key = api_cfg.get("api_key") or api_cfg.get("OPENAI_API_KEY")

    if not api_key:
        auth_cfg = cfg.get("auth")
        if isinstance(auth_cfg, dict):
            api_key = auth_cfg.get("api_key")

    if not api_key:
        api_key = os.environ.get("OPENAI_API_KEY")

    if not api_key:
        raise RuntimeError(
            "API key not found. Provide api.api_key in config or set OPENAI_API_KEY environment variable."
        )

    return api_key


def run_one_job(cfg: Dict[str, Any], scn: Dict[str, Any], leadership: str, run_idx: int,
                core_prompt: str, mgr_prompt: Optional[str], out_path: Path, client: Any, version: str) -> None:
    design = cfg["design"]
    max_rounds = int(design["max_rounds"])
    min_rounds = int(design["min_rounds"])
    stable_req = int(design["stable_closure_required_rounds"])
    allow_early = bool(design["allow_early_closure"])
    n_agents = int(design.get("n_agents", 5))

    agent_order = build_agent_list(n_agents)

    model = cfg["model"]["name"]
    reasoning_effort = cfg["model"].get("reasoning_effort", "medium")
    temperature = to_float_optional(cfg["model"].get("temperature"))
    top_p = to_float_optional(cfg["model"].get("top_p"))
    timeout = int(cfg["robustness"]["timeout_seconds"])

    job_key = stable_job_key(version, scn["scenario_id"], scn["uncertainty_level"], leadership, run_idx, n_agents)

    history: List[Dict[str, Any]] = []
    close_streak = 0
    consensus_round = None
    last_round_acceptance: Optional[List[float]] = None

    for r in range(1, max_rounds + 1):
        round_close_votes = 0
        round_acceptance: List[float] = []

        for role_name, role_base in agent_order:
            user_prompt = build_user_prompt(scn, r, history, role_base, role_name)
            txt = call_llm(client, model, reasoning_effort, temperature, top_p, core_prompt, user_prompt, timeout)
            obj = parse_json_strict(txt)

            acceptance = float(obj["acceptance"])
            close_signal = int(obj["close_signal"])
            msg = str(obj["message"]).strip()

            round_acceptance.append(acceptance)
            round_close_votes += close_signal

            rec = {
                "version": version,
                "job_key": job_key,
                "event": "round",
                "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "scenario_id": scn["scenario_id"],
                "uncertainty_level": scn["uncertainty_level"],
                "leadership": leadership,
                "run_idx": run_idx,
                "round": r,
                "agent_id": role_name,
                "role": role_name,
                "acceptance": acceptance,
                "close_signal": close_signal,
                "message": msg,
            }
            append_jsonl(out_path, rec)
            history.append({"round": r, "speaker": role_name, "message": msg})

        last_round_acceptance = round_acceptance

        if leadership != "none" and mgr_prompt:
            mgr_user = (
                "You are the manager. "
                f"UNCERTAINTY={scn['uncertainty_level']}. ROUND={r}.\n"
                "Here is the discussion so far:\n"
                + "\n".join([f"R{h['round']}/{h['speaker']}: {h['message']}" for h in history[-30:]])
                + "\n\nOUTPUT FORMAT (STRICT): Return ONLY one JSON object: {\"message\": \"...\"}. No extra text."
            )
            mgr_txt = call_llm(client, model, reasoning_effort, temperature, top_p, mgr_prompt, mgr_user, timeout)
            try:
                mgr_obj = parse_json_strict(mgr_txt)
                mgr_msg = str(mgr_obj.get('message', '')).strip()
                mgr_intent = str(mgr_obj.get('intent', '')).strip()
                mgr_parse_ok = 1
            except Exception as e:
                # Do not fail the whole job if the manager returns non-JSON; log raw text and continue.
                mgr_msg = (mgr_txt or '').strip()
                mgr_intent = 'parse_error'
                mgr_parse_ok = 0
            rec = {
                "version": version,
                "job_key": job_key,
                "event": "manager",
                "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "scenario_id": scn["scenario_id"],
                "uncertainty_level": scn["uncertainty_level"],
                "leadership": leadership,
                "manager_style": leadership,
                "run_idx": run_idx,
                "round": r,
                "agent_id": "MGR",
                "role": f"Manager_{leadership}",
                "acceptance": None,
                "close_signal": None,
                "message": mgr_msg,
                "intent": mgr_intent,
                "parse_ok": mgr_parse_ok,
            }
            append_jsonl(out_path, rec)
            history.append({"round": r, "speaker": f"Manager_{leadership}", "message": mgr_msg})

        unanimous_close = (round_close_votes == n_agents)

        if allow_early and r >= min_rounds and unanimous_close:
            close_streak += 1
        else:
            close_streak = 0

        if allow_early and r >= min_rounds and close_streak >= stable_req:
            consensus_round = r
            break

    group_acceptance = None
    if last_round_acceptance:
        group_acceptance = float(sum(last_round_acceptance) / len(last_round_acceptance))

    group_rec = {
        "version": version,
        "job_key": job_key,
        "event": "group",
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "scenario_id": scn["scenario_id"],
        "uncertainty_level": scn["uncertainty_level"],
        "leadership": leadership,
        "run_idx": run_idx,
        "n_agents": n_agents,
        "max_rounds": max_rounds,
        "min_rounds": min_rounds,
        "stable_closure_required_rounds": stable_req,
        "allow_early_closure": allow_early,
        "consensus_round": consensus_round,
        "closed_early": int(bool(consensus_round is not None and consensus_round < max_rounds)),
        "group_acceptance": group_acceptance,
    }
    append_jsonl(out_path, group_rec)


def merge_part_files(parts_dir: Path, out_path: Path) -> None:
    """Concatenate per-job .jsonl parts into a single output file (deterministic order)."""
    part_files = sorted(parts_dir.glob("*.jsonl"))
    if not part_files:
        return
    # Overwrite to keep the merged file clean/reproducible for a given run.
    with out_path.open("w", encoding="utf-8") as out_f:
        for pf in part_files:
            out_f.write(pf.read_text(encoding="utf-8"))

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg_path = Path(args.config)
    pkg_root = cfg_path.parent.parent if cfg_path.parent.name == "config" else cfg_path.parent
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))

    version = str(cfg.get("version", "v6.2"))

    def rp(rel: str) -> Path:
        return (pkg_root / rel).resolve()

    core_prompt = read_prompt(rp(cfg["paths"]["core_prompt"]))
    mgr_dem = read_prompt(rp(cfg["paths"]["mgr_prompt_democratic"]))
    mgr_aut = read_prompt(rp(cfg["paths"]["mgr_prompt_authoritarian"]))
    mgr_chr = read_prompt(rp(cfg["paths"]["mgr_prompt_charismatic"]))
    scenarios = load_scenarios(rp(cfg["paths"]["scenarios_jsonl"]))

    out_path = rp(cfg["paths"]["out_jsonl"])
    mkdirp(out_path.parent)

    state_path = rp(cfg["robustness"]["state_path"])
    mkdirp(state_path.parent)
    state = load_state(state_path)
    completed = set(state.get("completed_job_keys", []))

    if OpenAI is None:
        raise RuntimeError("openai package not installed")

    api_key = resolve_api_key(cfg)
    client = OpenAI(api_key=api_key)

    design = cfg["design"]
    n_runs = int(design["n_runs"])
    n_agents = int(design.get("n_agents", 5))

    unc_levels = set(cfg["factors"]["uncertainty_levels"])
    leadership_conditions = list(cfg["factors"]["leadership_conditions"])

    rob = cfg["robustness"]
    max_retries = int(rob["max_retries"])
    base = float(rob["backoff_base_seconds"])
    cap = float(rob["backoff_max_seconds"])

    
    scenarios_f = [s for s in scenarios if s.get("uncertainty_level") in unc_levels]

    execution = cfg.get("execution", {}) or {}
    mode = str(execution.get("mode", "serial")).lower()
    max_workers = int(execution.get("max_workers", 2))
    parts_dir = rp(str(execution.get("parts_dir", str(out_path.parent / "parts_v6.2"))))
    mkdirp(parts_dir)

    total = len(scenarios_f) * len(leadership_conditions) * n_runs
    print(f"Jobs to run (including already completed): {total}")

    # Build job list (skip completed)
    jobs: List[Tuple[Dict[str, Any], str, int, str]] = []
    for scn in scenarios_f:
        for lead in leadership_conditions:
            for run_idx in range(n_runs):
                jk = stable_job_key(version, scn.get("id", ""), scn.get("uncertainty_level", ""), lead, run_idx, n_agents)
                if jk in completed:
                    continue
                mgr_prompt = manager_prompt_for(lead, mgr_dem, mgr_aut, mgr_chr)
                jobs.append((scn, lead, run_idx, jk))

        if not jobs:
            print("Nothing to do (all jobs completed).")
            merge_part_files(parts_dir, out_path)
            return

        def _run_one_job_with_retries(job: Tuple[Dict[str, Any], str, int, str]) -> Tuple[str, bool, str]:
            scn, lead, run_idx, jk = job
            mgr_prompt = manager_prompt_for(lead, mgr_dem, mgr_aut, mgr_chr)
            part_path = (parts_dir / f"{jk}.jsonl").resolve()
            # If part already exists (e.g., previous run), keep it as-is and mark completed.
            if part_path.exists() and part_path.stat().st_size > 0:
                return (jk, True, "exists")

            for attempt in range(1, max_retries + 1):
                try:
                    print(f"[JOB] start scenario={scn.get('id')} unc={scn.get('uncertainty_level')} lead={lead} run={run_idx} job_key={jk} mode={mode}")
                    run_one_job(cfg, scn, lead, run_idx, core_prompt, mgr_prompt, part_path, client, version)
                    return (jk, True, "ok")
                except Exception as e:
                    msg = str(e)
                    print(f"WARNING: job_key={jk} attempt {attempt} failed: {msg} — retrying")
                    backoff_sleep(attempt, base, cap)
            return (jk, False, "max_retries_exceeded")

        if mode == "parallel":
            print(f"Running in PARALLEL mode with max_workers={max_workers}. Jobs to run: {len(jobs)}")
            failures: List[Tuple[str, str]] = []
            with ThreadPoolExecutor(max_workers=max_workers) as ex:
                fut_map = {ex.submit(_run_one_job_with_retries, j): j for j in jobs}
                for fut in as_completed(fut_map):
                    jk, ok, status = fut.result()
                    if ok:
                        completed.add(jk)
                        state["completed_job_keys"] = sorted(list(completed))
                        save_state(state_path, state)
                    else:
                        failures.append((jk, status))
            # Merge parts regardless; helps debugging even if some jobs failed.
            merge_part_files(parts_dir, out_path)
            if failures:
                lines = "\n".join([f"  - {jk}: {st}" for jk, st in failures])
                raise RuntimeError(f"{len(failures)} jobs failed in parallel mode:\n{lines}")
        else:
            print(f"Running in SERIAL mode. Jobs to run: {len(jobs)}")
            for scn, lead, run_idx, jk in jobs:
                _jk, ok, st = _run_one_job_with_retries((scn, lead, run_idx, jk))
                if ok:
                    completed.add(_jk)
                    state["completed_job_keys"] = sorted(list(completed))
                    save_state(state_path, state)
                else:
                    merge_part_files(parts_dir, out_path)
                    raise RuntimeError(f"Job {_jk} failed: {st}")
            merge_part_files(parts_dir, out_path)



if __name__ == "__main__":
    main()