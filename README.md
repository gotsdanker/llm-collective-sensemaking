# Regulating Collective Sensemaking Under Uncertainty

**Leadership as a Regime-Dependent Modifier of Discursive Dynamics**

A. S. Gotsdanker | Institute of Psychology, Russian Academy of Sciences

---

## Overview

This repository contains the simulation code, prompts, data, and analysis scripts for a study examining how leadership configurations interact with uncertainty to shape collective discursive regulation.

Five LLM agents (OpenAI `gpt-4.1-2025-04-14`, ChatGPT 5.2) engage in multi-round deliberation on an ambiguous organizational decision. The study uses a **2 (uncertainty: LOW vs HIGH) x 4 (leadership: none, democratic, authoritarian, charismatic)** between-groups factorial design with N = 192 group sessions.

Closure (unanimous sustained readiness to close) and acceptance (endorsement of the emerging group position) are measured independently at each round.

## Repository Structure

```
.
├── README.md                       # This file
├── pipeline.md                     # Full pipeline description with variable dictionary
├── codebook.md                     # Variable descriptions for all data files
├── config/
│   └── config_v6.2.yaml           # Experiment configuration (factors, model, design)
├── prompts/
│   ├── core_prompt_v6.2.md        # System prompt for all 5 agents
│   ├── manager_democratic_v6.2.md # Democratic leader system prompt
│   ├── manager_authoritarian_v6.2.md # Authoritarian leader system prompt
│   └── manager_charismatic_v6.2.md   # Charismatic leader system prompt
├── scenarios/
│   └── scenarios_v6.2.jsonl       # Two scenario vignettes (LOW / HIGH uncertainty)
├── runner/
│   ├── run_v6_2.py                # Main simulation runner
│   └── merge_and_clean_v6_2.py    # Post-hoc deduplication and merge script
├── analysis/
│   ├── analyze_v6.2.py            # Python analyzer (round/job/cell-level CSVs)
│   └── analyses.R                 # R script reproducing all reported results
├── data/
│   ├── session_level.csv          # Session-level outcomes (N = 192)
│   └── round_level.csv            # Round-level trajectories (1,634 rounds)
└── .gitignore
```

## Quick Start

### 1. Install dependencies

```bash
pip install -U openai pyyaml pandas numpy
```

For R analyses:
```r
install.packages(c("survival", "survminer", "car", "effsize", "ggplot2", "dplyr", "tidyr"))
```

### 2. Set API key

```bash
export OPENAI_API_KEY="sk-..."
```

Or edit `config/config_v6.2.yaml` and set `api.api_key`.

### 3. Run the simulation

```bash
python3 runner/run_v6_2.py --config config/config_v6.2.yaml
```

### 4. Merge and clean raw output

```bash
python3 runner/merge_and_clean_v6_2.py
```

### 5. Analyze (Python)

```bash
python3 analysis/analyze_v6.2.py --input results/results_v6.2.jsonl --outdir results/analysis_v6.2
```

### 6. Reproduce reported statistics (R)

```r
source("analysis/analyses.R")
```

All figures are saved to `analysis/figures/`. All statistical output is printed to the console.

## Data

Pre-generated data from the reported experiment is in `data/`:

- **`session_level.csv`** (192 rows x 21 columns) -- one row per simulation session with conditions, closure outcomes, acceptance scores, and regime classifications.
- **`round_level.csv`** (1,634 rows x 16 columns) -- one row per round per session with acceptance trajectories, closure signals, and manager messages.

See `codebook.md` for complete variable descriptions.

## Simulation Design

| Parameter | Value |
|-----------|-------|
| Model | OpenAI ChatGPT 5.2 (`gpt-4.1-2025-04-14`) |
| Reasoning effort | low |
| Agents per session | 5 (Initiator, Skeptic, Analyst, Pragmatist, PeopleAdvocate) |
| Maximum rounds | 16 |
| Closure criterion | All 5 agents signal `ready_to_close = true` for 2 consecutive rounds |
| Uncertainty levels | LOW (stable ERP decision), HIGH (export crisis restructuring) |
| Leadership conditions | none, democratic, authoritarian, charismatic |
| Sessions per cell | 18--34 (N = 192 total; balanced subset N = 144) |

## Reported Analyses

The R script `analysis/analyses.R` reproduces all results reported in the manuscript:

- **Table 1:** Cell-level descriptive statistics
- **Figure 1:** Kaplan-Meier survival curves by leadership condition
- **Figure 2:** Interaction plot (uncertainty x leadership on acceptance)
- **Figure 3:** Scatter plot (time-to-closure vs acceptance)
- **Inferential statistics:** Two-way ANOVA (Type II), chi-square and Fisher's exact tests, Welch's t-tests with Cohen's d, Pearson correlations
- **S6 Robustness check:** All analyses repeated on balanced subset (N = 144)

## Ethical Statement

All data were generated through AI agent interactions. No human participants were involved. No ethics approval was required.

## License

Code: MIT
Data and prompts: CC-BY 4.0
