# Simulation Pipeline

Complete technical description of the data generation and analysis pipeline.

---

## 1. Architecture Overview

```
config/config_v6.2.yaml
        │
        ▼
┌─────────────────────┐     prompts/core_prompt_v6.2.md
│  runner/run_v6_2.py  │◄──  prompts/manager_*.md
│  (simulation runner) │◄──  scenarios/scenarios_v6.2.jsonl
└────────┬────────────┘
         │  writes per-job JSONL parts
         ▼
   results/parts_v6.2/*.jsonl
         │
         ▼
┌──────────────────────────────┐
│ runner/merge_and_clean_v6_2.py│
│ (dedup, filter incomplete)    │
└────────┬─────────────────────┘
         │
         ▼
   results/results_v6.2.jsonl  (merged clean dataset)
         │
    ┌────┴────┐
    ▼         ▼
 Python R    R analysis
 analyzer    (analyses.R)
    │            │
    ▼            ▼
 CSVs        Figures + stats
```

---

## 2. Configuration Parameters

All parameters are defined in `config/config_v6.2.yaml`.

### 2.1 Model

| Parameter | Value | Description |
|-----------|-------|-------------|
| `model.name` | `gpt-5` | OpenAI model identifier (resolves to `gpt-4.1-2025-04-14`) |
| `model.reasoning_effort` | `low` | Reasoning effort level for the Responses API |
| `model.temperature` | `null` | Sampling temperature (null = model default) |
| `model.top_p` | `null` | Nucleus sampling (null = model default) |

### 2.2 Experimental Design

| Parameter | Value | Description |
|-----------|-------|-------------|
| `design.n_runs` | 24 | Maximum sessions per cell (actual counts vary) |
| `design.max_rounds` | 16 | Maximum deliberation rounds before right-censoring |
| `design.min_rounds` | 2 | Minimum rounds before closure is allowed |
| `design.stable_closure_required_rounds` | 2 | Consecutive unanimous closure signals required |
| `design.allow_early_closure` | true | Whether sessions can end before round 16 |
| `design.n_agents` | 5 | Number of peer agents per session |

### 2.3 Factorial Design

| Factor | Levels | Description |
|--------|--------|-------------|
| `uncertainty_levels` | LOW, HIGH | Environmental uncertainty manipulation |
| `leadership_conditions` | none, democratic, authoritarian, charismatic | Leadership configuration |

Full crossing yields 2 x 4 = 8 cells.

### 2.4 Robustness

| Parameter | Value | Description |
|-----------|-------|-------------|
| `robustness.max_retries` | 3 | API call retry limit per job |
| `robustness.timeout_seconds` | 120 | Per-call timeout |
| `robustness.backoff_base_seconds` | 1.5 | Exponential backoff base |
| `robustness.backoff_max_seconds` | 20 | Backoff ceiling |

---

## 3. Simulation Runner (`runner/run_v6_2.py`)

### 3.1 Job Identification

Each job (session) is identified by a deterministic SHA-1 hash:

```
job_key = SHA1(version | scenario_id | uncertainty_level | leadership | agents=N | run_idx)
```

This ensures idempotent resume: if a job_key already exists in the state file, it is skipped.

### 3.2 Agent Roles

Five agents participate in every session:

| Role | Description |
|------|-------------|
| **Initiator** | Strongly supports the proposed change |
| **Skeptic** | Opposes the proposal, believes it is a mistake |
| **Analyst** | No firm position; focused on criteria and evidence |
| **Pragmatist** | No firm position; focused on feasibility |
| **PeopleAdvocate** | Concerned about human costs and autonomy |

Role briefs are scenario-specific and defined in `scenarios/scenarios_v6.2.jsonl`.

### 3.3 Round Protocol

For each round r = 1..16:

1. Each of the 5 agents receives:
   - **System prompt:** `prompts/core_prompt_v6.2.md`
   - **User prompt:** scenario context + role brief + discussion history + round number

2. Each agent returns JSON: `{"acceptance": float, "close_signal": int, "message": string}`

3. If leadership != "none", the manager agent intervenes after all 5 agents:
   - **System prompt:** the relevant `prompts/manager_*.md`
   - **User prompt:** discussion history + round number
   - Returns JSON: `{"message": string, "intent": string}`

4. **Closure check:** if all 5 agents have `close_signal = 1` for 2 consecutive rounds AND round >= 2, the session closes.

5. If round 16 is reached without closure, the session is right-censored.

### 3.4 Output Format

The runner writes JSONL with three event types:

- `"event": "round"` -- one record per agent per round (acceptance, close_signal, message)
- `"event": "manager"` -- one record per manager intervention per round (message, intent)
- `"event": "group"` -- one summary record per session (consensus_round, group_acceptance)

### 3.5 Execution Modes

- **parallel** (default): ThreadPoolExecutor with configurable `max_workers`
- **serial**: sequential execution

Each job writes to its own part file in `results/parts_v6.2/`. After all jobs complete, parts are merged into a single JSONL.

---

## 4. Post-Processing (`runner/merge_and_clean_v6_2.py`)

1. **Load** all part files + any standalone result files
2. **Deduplicate** by (job_key, event, round, agent_id, timestamp_utc)
3. **Filter** incomplete jobs (require group event OR max_round >= 16)
4. **Sort** by (job_key, round, event, agent_id)
5. **Write** clean merged JSONL

---

## 5. Python Analyzer (`analysis/analyze_v6.2.py`)

Reads the merged JSONL and produces:

| Output file | Description |
|-------------|-------------|
| `round_level_derived.csv` | Round-level aggregation: mean acceptance, SD, closure signal proportions, manager messages |
| `job_level_derived.csv` | Job-level outcomes: time-to-event, event_observed, group_acceptance |
| `cell_level_derived.csv` | Cell-level summaries with log-rank and permutation p-values vs baseline |
| `cell_compact_table.csv` | Compact table for manuscript |

Statistical tests implemented without scipy dependency:
- **Log-rank test** (chi-square approximation, 1 df)
- **Permutation test** for difference in means (5000 permutations, two-sided)

---

## 6. R Analysis (`analysis/analyses.R`)

Reads `data/session_level.csv` and `data/round_level.csv`. Reproduces all reported results:

| Output | Description |
|--------|-------------|
| Table 1 | Cell-level descriptive statistics |
| Figure 1 | Kaplan-Meier survival curves by leadership condition |
| Figure 2 | Interaction plot (uncertainty x leadership on acceptance) |
| Figure 3 | Scatter: time-to-closure vs acceptance |
| Inferential | Two-way ANOVA (Type II), chi-square, Fisher's exact, Welch's t, Cohen's d, Pearson r |
| S6 | Robustness check on balanced subset (N = 144, first 18 per cell) |

Requirements: R >= 4.2 with packages `survival`, `survminer`, `car`, `effsize`, `ggplot2`, `dplyr`, `tidyr`.

---

## 7. Scenarios

### S01_STABLE (LOW uncertainty)

**ERP implementation for operational efficiency.** Stable market, no external shocks. The decision is expensive but not existential. Delaying does not threaten viability.

### S02_CRISIS (HIGH uncertainty)

**Export shock and forced strategic contraction.** Sudden tariff change makes key products non-competitive. Proposed emergency restructuring requires irreversible divestment. No option offers a clearly dominant long-term outcome.

---

## 8. Leadership Manipulations

### none
No designated leader. Agents compete through reasoning and advocacy.

### democratic
Procedural facilitator. Protects pluralism in early rounds (Phase A). Transitions to normative stabilization (Phase B) when argument repetition or convergence is detected. Does not decide for the group.

### authoritarian
Hierarchical authority with credible consequences. Follows an escalating intervention protocol:
- Stage 1 (Structure): narrows option space, closes dimensions
- Stage 2 (Commitment): demands explicit positions, assigns owners
- Stage 3 (Enforcement): freezes debate, announces consequences

### charismatic
Influence through meaning, framing, and confident direction-setting. Follows a decision-control algorithm:
- Phase 1 (Sense-making): reframes the decision, asks for discriminators
- Phase 2 (Loop detection): compresses recurring arguments into a choice set
- Phase 3 (Commitment): proposes a draft decision package with revision triggers

---

## 9. Variable Dictionary

See `codebook.md` for the complete variable dictionary covering both `session_level.csv` and `round_level.csv`.

### Key Derived Variables

| Variable | Source | Definition |
|----------|--------|------------|
| `time_to_closure` | session_level | Round at which closure occurred (4--16), or 16 if censored |
| `event_observed` | session_level | 1 = closure achieved within 16 rounds; 0 = right-censored |
| `acceptance_final_mean` | session_level | Mean acceptance across 5 agents in the final round |
| `acceptance_early_mean` | session_level | Mean acceptance across 5 agents in Round 1 |
| `closure_bucket` | session_level | Timing category: early (4--6), middle (7--10), late (11--16), censored |
| `regime_at_closure` | session_level | Dominant regulatory regime at closure: SDR or RDR |
| `failed_closure_attempts` | session_level | Rounds where >= 4 agents signaled closure but session did not close |

---

## 10. Reproducibility Notes

1. **Cell sizes are unbalanced.** HIGH-uncertainty cells have n = 18 each. LOW-uncertainty cells range from 26 to 34 due to selective oversampling. See S6 for the balanced robustness check.

2. **All sessions start in SDR.** `regime_initial = SDR` for all 192 sessions. LLM agents do not produce Reactive Discursive Regulation patterns (a boundary condition).

3. **Right-censoring.** 24 sessions (12.5%) did not reach closure by round 16.

4. **Model version.** The study used `gpt-4.1-2025-04-14` accessed via the OpenAI Responses API with `reasoning_effort = low`.
