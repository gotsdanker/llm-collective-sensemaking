# Codebook

## 1. Session-Level Data (`data/session_level.csv`)

192 rows. One row per simulation session.

### Identifiers

| Variable | Type | Description |
|----------|------|-------------|
| `job_key` | string | Unique session identifier (hash-based) |
| `scenario_id` | string | Scenario variant. `S01_STABLE` = LOW uncertainty; `S02_CRISIS` = HIGH uncertainty |
| `run_idx` | integer | Run index within the experimental batch (0–19). Used for robustness subsetting: first 18 runs per cell constitute the balanced design (N = 144) |

### Experimental Conditions

| Variable | Type | Levels | Description |
|----------|------|--------|-------------|
| `uncertainty_level` | string | `LOW`, `HIGH` | Manipulated environmental uncertainty. LOW: routine organizational scenario with clear parameters. HIGH: crisis scenario with ambiguous, rapidly changing information |
| `leadership` | string | `none`, `democratic`, `authoritarian`, `charismatic` | Leadership configuration applied to the group. `none`: no designated leader; `democratic`: leader structures open deliberation with procedural norms; `authoritarian`: leader imposes procedural constraints, references sanctions; `charismatic`: leader provides interpretive framing and meaning |

### Design Parameters (Constant)

| Variable | Type | Value | Description |
|----------|------|-------|-------------|
| `n_agents` | integer | 5 | Number of agents per session |
| `max_rounds` | integer | 16 | Maximum deliberation rounds before right-censoring |
| `stable_closure_required_rounds` | integer | 2 | Number of consecutive rounds with unanimous `ready_to_close` required for closure |

### Closure Outcomes

| Variable | Type | Description |
|----------|------|-------------|
| `event_observed` | integer (0/1) | 1 = closure achieved within 16 rounds; 0 = right-censored |
| `censored` | integer (0/1) | Complement of `event_observed` |
| `time_to_closure` | integer (4–16) | Round at which closure occurred, or 16 if censored. Used as the time variable in survival analysis |
| `consensus_round` | float | Round of closure event. `NaN` if censored (n = 24) |
| `closure_bucket` | string | Timing category: `early` (rounds 4–6), `middle` (7–10), `late` (11–16), `censored` |
| `attempted_close_reopened` | integer (0/1) | 1 = at least one closure attempt was followed by reopening |
| `failed_closure_attempts` | integer (0–3) | Number of rounds where ≥4 agents signaled closure but the session did not close |

### Acceptance Outcomes

| Variable | Type | Description |
|----------|------|-------------|
| `acceptance_early_mean` | float (0–1) | Mean acceptance across all 5 agents in Round 1. Baseline before deliberation |
| `acceptance_final_mean` | float (0–1) | Mean acceptance across all 5 agents in the final round (closure round or round 16). Primary dependent variable for acceptance analyses |

### Regime Classification

| Variable | Type | Description |
|----------|------|-------------|
| `regime_initial` | string | Dominant regulatory regime in the first half of the session. Based on the proportion of speech acts classified as SDR vs. RDR. All sessions: `SDR` |
| `regime_initial_norm_share` | float (0–1) | Proportion of normative/directive speech acts in the first half |
| `regime_at_closure` | string | Dominant regulatory regime at closure (or end of session). `SDR` or `RDR` |
| `regime_at_closure_norm_share` | float (0–1) | Proportion of normative/directive speech acts at closure |

---

## 2. Round-Level Data (`data/round_level.csv`)

1,634 rows. One row per round per session. 16 columns.

### Identifiers

| Variable | Type | Description |
|----------|------|-------------|
| `job_key` | string | Session identifier. Links to `session_level.csv` |
| `scenario_id` | string | Scenario variant (same as session level) |
| `uncertainty_level` | string | Experimental condition (same as session level) |
| `leadership` | string | Leadership condition (same as session level). 2 rows have `NaN` due to a logging artifact |
| `run_idx` | integer | Run index (same as session level) |
| `round` | integer (1–16) | Deliberation round number |

### Round-Level Measures

| Variable | Type | Description |
|----------|------|-------------|
| `n_agents` | integer | Number of agents who contributed in this round. Typically 5; may vary if an agent's response was truncated |
| `mean_acceptance` | float (0–1) | Mean acceptance rating across all responding agents in this round |
| `sd_acceptance` | float | Standard deviation of acceptance ratings across agents in this round. Measures within-group disagreement. `NaN` for 2 rows |
| `mean_close_signal` | float (0–1) | Proportion of agents signaling `ready_to_close` in this round |
| `any_close_signal` | integer (0/1) | 1 = at least one agent signaled readiness to close |

### Session-Level Fields (Repeated per Round)

| Variable | Type | Description |
|----------|------|-------------|
| `max_rounds` | float | Maximum rounds allowed (16 for all sessions). `NaN` for 18 rows due to logging |
| `consensus_round` | float | Round of closure. `NaN` for censored sessions (repeated from session level for convenience) |
| `group_acceptance` | float | Final acceptance (repeated from session level). `NaN` for 18 rows |

### Leadership Messages

| Variable | Type | Description |
|----------|------|-------------|
| `manager_message` | string | Full text of the leadership agent's message in this round. `NaN` for `none` condition and for rounds where no manager message was generated. These messages constitute the operational leadership manipulation and are included for full transparency |
| `manager_intent` | string | Classified intent of the manager's message: `clarify-disagreement`, `closure-test`, `stabilize-decision`, `narrow-options`, `force-commitment`, or `NaN` |

---

## Notes

1. **Cell sizes are unbalanced.** HIGH-uncertainty cells have n = 18 each. LOW-uncertainty cells range from n = 26 to n = 34 due to selective oversampling. See Supplementary S6 in the manuscript for a robustness check on the balanced subset (first 18 per cell, N = 144).

2. **Regime classification.** `regime_initial` is `SDR` for all 192 sessions, reflecting the boundary condition discussed in the manuscript: LLM agents do not produce Reactive Discursive Regulation (RDR) patterns.

3. **Acceptance scale.** Agents rated their acceptance of the emerging group position on a 0–1 continuous scale at each round, where 0 = complete rejection and 1 = full endorsement.

4. **Closure mechanism.** Closure occurs when all 5 agents independently signal `ready_to_close = true` for 2 consecutive rounds. This operationalizes closure as a collective, sustained event rather than a momentary vote.

5. **Right-censoring.** Sessions that did not reach closure by round 16 are right-censored at `time_to_closure = 16`, `event_observed = 0`. These sessions contribute to survival analysis but are excluded from closure-conditional analyses (e.g., time-to-closure ANOVA on closed sessions only).
