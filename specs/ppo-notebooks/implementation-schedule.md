# PPO Notebook Experiment Implementation Schedule

## Purpose

Evolve the [existing PPO notebook](../../battle_agent_rl/notebooks/18-objective-control-reward-shaping.ipynb)
into a reusable research workbench through four independently reviewable
increments. Use the completed half-budget pilot as a regression baseline
before adding new evaluation capabilities and preparing the next experiment.

This is a dependency order, not a calendar or a set of implementation
specifications. Write a focused numbered specification for each increment
before implementation. Keep this schedule independent of the
[PPO playing-strength schedule](../ppo-agent/crossroads-strength-schedule.md).
After implementation and verification, mark the increment complete with
links to its specification and evidence; update
[PPO.md](../../battle_agent_rl/PPO.md) and affected guides as appropriate.

## Target notebook experience

Defining a related experiment should feel like changing one clearly labeled
configuration cell near the beginning of a notebook, for example:

```python
EXPERIMENT_ID = "objective-control-16384"

OBJECTIVE_CONTROL_WEIGHTS = [0.0, 0.5, 0.75, 1.0]
OBJECTIVE_SECURITY_WEIGHT = 0.0

MODEL_SEEDS = [9012, 9013, 9014]

TRAINING_ORDERS = 16_384
COMPARISON_CHECKPOINTS = [8_192, 16_384]
```

This illustrates the desired researcher-facing experience, not a prescribed
Python interface. Keep other settings, seed splits and resolved campaign
plans explicit and inspectable. Derive run matrices, artifact paths,
checkpoint comparisons and standard analysis from the configuration.
Changing these parameters should not require rewriting shared Python
implementation or standard orchestration and analysis cells.

The interesting work in the notebook should increasingly be the data science:
asking questions, designing experiments, visualizing results, investigating
behavior and drawing conclusions, rather than managing experiment plumbing.

## Principles

- Extract proven reusable responsibilities into focused Python modules.
  Keep questions, configuration, exploratory plots and interpretation in
  notebooks. Avoid building a speculative experiment management framework.
- Jupyter is another client of the existing PPO campaign infrastructure,
  not a second trainer, game evaluator or artifact format. Core remains
  authoritative for game rules and results; notebook dependencies remain
  separate from serving.
- Increments 01–02 preserve pilot behavior and results. Preserve historical
  evidence, serving artifacts, version-aware validation and replay guarantees.
- Maintain separate, non-serving experiment directories outside the checkout.
  Reuse valid matching records; reject incomplete or inconsistent records.
  Load-only mode must never initiate training or games.
- Add and update unit tests for every increment. Use small seeded smoke
  workloads, run `./server-side-checks.sh` for Python changes, and verify
  affected replay contracts. Do not run full strength experiments as part
  of implementation or routine tests.

## 01 — Extract notebook infrastructure

**Status:** Complete.

**Specification:** [01 — Extract notebook infrastructure](01-extract-notebook-infrastructure.md).

**Delivered:** Shared campaign invocation and evidence readers, a single pilot
configuration cell, and read-only validation of historical and current reward
formats. The notebook rejects orphaned stages before starting work.

**Evidence:** [Fresh-kernel regression and bounded smoke](evidence/01-notebook-infrastructure.md).
The notebook regenerated the saved analysis for nine runs, nine selections,
and 576 held-out games without playing any games or changing the evidence.

**Objective:** Reduce operational plumbing in the existing notebook without
changing its experiment or execution behavior.

**Bounded scope:**

- Extract reusable campaign invocation, configuration and run-path handling,
  run-or-load orchestration, and artifact loading/validation. Reuse the
  existing campaign contracts rather than duplicating them.
- Accommodate [Increment 20](../ppo-agent/20-objective-security-reward-shaping.md)'s
  reward schema while preserving valid historical pilot evidence.
- Refactor the current notebook to use configuration-driven helpers,
  retaining its full-pilot default, load-only mode, run IDs, evidence paths
  and completed analysis.
- Leave numerical analysis extraction and new evaluation capabilities to
  subsequent increments.

**Dependencies:** Existing notebook, campaign runner and Increment 20.

**Observable completion evidence:** The original notebook regenerates its
saved pilot analysis (nine runs, nine selections, 576 held-out games) from a
fresh kernel without playing games. A small seeded campaign demonstrates
run-or-load behavior and artifact reuse. Test historical/current evidence
compatibility and failure handling. If pilot artifacts are unavailable,
use fixtures and document the limitation; verify the actual saved pilot
before closing the regression gate.

## 02 — Extract reusable experiment analysis

**Status:** Complete.

**Specification:** [02 — Extract reusable experiment analysis](02-extract-reusable-experiment-analysis.md).

**Delivered:** Shared training, validation, held-out and objective-control
diagnostics, plus strict paired comparisons and game-seed bootstrap intervals.
The pilot notebook keeps its plots and interpretation and reports available
diagnostics when some stages are pending.

**Evidence:** [Before/after notebook regression and campaign checks](evidence/02-reusable-experiment-analysis.md).
Fresh load-only kernels reproduced all seven analysis cells for nine runs,
nine freezes and 576 held-out games. The partial-pilot check displayed
available results and explained omitted comparisons without running games.

**Objective:** Reuse the notebook's data analysis across experiments
without changing its numerical results or scientific claims.

**Bounded scope:**

- Extract reusable training and reward summaries, validation and held-out
  metrics, objective-control aggregation, paired comparisons and bootstrap
  uncertainty calculations. Reuse existing campaign metrics where possible.
- Generalize grouping and comparison inputs across experiment arms, model
  seeds and checkpoint steps. Preserve reward-format compatibility,
  comparability requirements and the existing statistical interpretation.
- Preserve the distinction between training diagnostics and playing
  strength, actual terminal outcomes and conditional cycle-start samples,
  and game-seed uncertainty and retraining variability.
- Adapt the original notebook while retaining its plots, presentation,
  experiment-specific analysis and conclusions. No new instrumentation
  or experimental behavior.

**Dependencies:** 01.

**Observable completion evidence:** Unit tests demonstrate correct results
on known datasets, including invalid comparisons and early-ending games.
Regenerate the saved pilot's statistics, uncertainty intervals, tables and
plots with equivalent values and interpretation, without playing games.
Record the before/after regression evidence.

## 03 — Evaluate explicitly chosen training checkpoints

**Status:** Complete.

**Specification:** [03 — Evaluate explicitly chosen training checkpoints](03-evaluate-fixed-checkpoints.md).

**Delivered:** The `fixed-checkpoints` campaign stage evaluates recorded
steps against fully scripted play on matched held-out seeds. A read-only
interface verifies and returns the separate results and evaluation provenance.

**Evidence:** [Seeded CPU campaign and replay checks](evidence/03-fixed-checkpoint-evaluation.md).
Both requested checkpoints completed both seeds. The winner's fixed and
ordinary held-out records matched exactly, and the retained audit replayed.

**Objective:** Measure the playing strength of specific recorded training
checkpoints independently of validation-selected checkpoint evaluation.

**Bounded scope:**

- Extend the existing scenario campaign evaluation infrastructure with a
  reusable fixed-checkpoint evaluation entry point. Identify checkpoints
  by their recorded accepted-order step and artifact identity.
- Reuse existing preflight checks, deterministic masked inference,
  scripted game evaluation and metrics. Retain verifiable per-game evidence
  and provenance, and reject invalid or incomplete results.
- Keep fixed-checkpoint results separate from ordinary validation-selected
  results. Do not manufacture or modify a validation selection to evaluate
  a checkpoint, or use held-out outcomes to select a new winner.
- Preserve existing campaign, freeze, replay and serving behavior.
  Keep the capability independent of Jupyter; the next notebook belongs
  in 04.

**Dependencies:** 01–02 and the existing campaign infrastructure.

**Observable completion evidence:** A small seeded CPU campaign evaluates
at least two recorded checkpoints against the same game seeds and also
completes the ordinary validation-selected evaluation. Tests demonstrate
artifact integrity, isolated results, failure handling and unchanged
existing selection/replay behavior.

## 04 — Prepare the next objective-control weight experiment

**Status:** Complete.

**Specification:** [04 — Objective-control weight experiment](04-objective-control-weight-experiment.md).

**Delivered:** The [weight-comparison notebook](../../battle_agent_rl/notebooks/objective-control-weight-comparison.ipynb)
derives its runs and paired contrasts from one configuration cell. It keeps
fixed and validation-selected held-out results separate. Run All follows
the pilot: it trains or reuses results by default, with a load-only option.
Source and runtime differences are reported alongside the results.

**Evidence:** [Full design inspection, bounded notebook smoke and load-only checks](evidence/04-objective-control-weight-experiment.md).
The smoke completed six runs and regenerated their results from saved evidence;
the full research workload was not launched.

**Objective:** Prepare an experiment to test whether objective-control
shaping improves on terminal-only training, whether weight 0.75 improves on
0.5 or 1.0, and whether these comparisons change with additional training.

**Bounded scope:**

- Create a new notebook in `battle_agent_rl/notebooks/` that realizes the
  [target notebook experience](#target-notebook-experience), using the
  configuration illustrated above and the shared infrastructure from 01–03.
  Preserve the original notebook and completed pilot.
- Train from scratch across four weights (including terminal-only) and
  three matched model seeds: twelve runs, each for 16,384 accepted orders.
  Disable objective-security shaping. Preserve the pinned Crossroads
  scenario and full horizon, PPO Wehrmacht role, training opponent (fixed
  epsilon 0.25),
  opening settings, architecture, checkpoint cadence and remaining
  Increment 18 training controls.
- Predeclare seed splits. Reuse model seeds and the historical 24-game
  validation split. Extend or redesign ordered training pools to accommodate
  the budget, matching them across weights within each model seed while
  keeping pools disjoint across model seeds. Use 64 fresh held-out game
  seeds, unused in earlier training, evaluation or tuning; keep all splits
  disjoint and share evaluation seeds across the experiment.
- Compare the 8,192- and 16,384-order checkpoints from each training run
  against fully scripted Airborne (epsilon zero), separately from performance
  of validation-selected policies. Select and freeze using validation only
  before any held-out play. Use paired weight contrasts at equal steps and
  within-run training-budget contrasts; historical results on different
  game seeds are descriptive references.
- Retain training/reward diagnostics, checkpoint validation, playing-strength
  and objective-control analysis, and uncertainty reporting. Support local
  JupyterLab and SageMaker Studio with configurable artifact storage and
  the same run-or-load and load-only workflow as the pilot. No managed
  training jobs, new reward shaping, broad hyperparameter search or checkpoint
  promotion.

**Dependencies:** 01–03.

**Observable completion evidence:** A fresh-kernel notebook smoke run
exercises training, selection, fixed and selected checkpoint evaluation,
and analysis; load-only execution regenerates results without playing
games. Demonstrate that a related bounded experiment can be configured
without changing shared code or standard orchestration/analysis cells.
Verify the full twelve-run configuration and document local/SageMaker
execution without launching the full workload. Completion means the
notebook is ready for the researcher to run, not that playing strength
has improved.

## References

- [Notebook design analysis](../ppo-notebook-training-and-analysis.md).
- [Increment 18 protocol](../ppo-agent/18-evaluate-objective-control-reward-shaping.md)
  and [official evidence](../ppo-agent/evidence/18-crossroads-objective-control-evaluation.md),
  the fixed historical benchmark.
- [Increment 20 reward shaping and compatibility](../ppo-agent/20-objective-security-reward-shaping.md).

## Open Questions

No questions.
