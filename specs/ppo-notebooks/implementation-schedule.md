# PPO Notebook Experiment Implementation Schedule

## Purpose

Evolve the existing PPO notebook into a reusable research workbench through
four small, independently reviewable increments. The completed half-budget
pilot is the regression baseline for the first two increments; the third
adds a campaign evaluation capability; the fourth uses those capabilities to
prepare the next experiment.

This is a dependency-ordered schedule, not a calendar or a set of
implementation specifications. Write a focused numbered specification for
each increment before implementing it. Keep these increments separate from
the PPO playing-strength increments in
[Schedule 3](../ppo-agent/crossroads-strength-schedule.md). Each should be
implemented, verified, and reviewed independently before starting the next.
Mark an increment complete here only after its completion evidence is
verified; link its specification and evidence, and update
[PPO.md](../../battle_agent_rl/PPO.md) and other affected guides as appropriate.

## Target notebook experience

The goal of the refactoring is a configuration-first research workbench.
Defining a related experiment should feel like changing one clearly labeled
configuration cell near the beginning of a notebook, for example:

```python
EXPERIMENT_ID = "objective-control-16384"

OBJECTIVE_CONTROL_WEIGHTS = [0.5, 0.75, 1.0]
OBJECTIVE_SECURITY_WEIGHT = 0.0

MODEL_SEEDS = [9012, 9013, 9014]

TRAINING_ORDERS = 16_384
COMPARISON_CHECKPOINTS = [8_192, 16_384]
```

This is an illustrative researcher-facing configuration, not a prescribed
Python interface or a final decision on the experiment arms. Keep shared
settings, seed splits and resolved campaign plans explicit and inspectable.
Build the run matrix, checkpoint comparisons, artifact paths and standard
analysis from the configuration rather than duplicating experiment-specific
constants in later cells. Changing these settings for a related experiment
should not require changing the shared Python implementation or rewriting
the standard orchestration and analysis cells.

The interesting work in the notebook should increasingly be the data science:
asking questions, designing experiments, visualizing results, investigating
behavior and drawing conclusions, rather than managing experiment plumbing.
Leave novel analysis and hypotheses in the notebook; do not build a generic
experiment framework in anticipation of unsupported research questions.

## Starting point

- [Notebook design analysis](../ppo-notebook-training-and-analysis.md)
  explains the research-workbench approach and responsibilities.
- [Increment 18 notebook](../../battle_agent_rl/notebooks/18-objective-control-reward-shaping.ipynb)
  already runs or loads a nine-run, 4,096-order pilot, validates and freezes
  one checkpoint per run, and analyzes its 576 held-out games. It contains
  reusable artifact handling, orchestration, metrics and paired statistical
  calculations alongside experiment-specific plots and narrative.
- [Increment 18 protocol](../ppo-agent/18-evaluate-objective-control-reward-shaping.md)
  and [official evidence](../ppo-agent/evidence/18-crossroads-objective-control-evaluation.md)
  are the immutable historical benchmark, not the notebook pilot.
- [Increment 20](../ppo-agent/20-objective-security-reward-shaping.md) added
  the independent security weight and version 2 campaign/reward evidence.
  Readers must preserve compatibility with older evidence.

## Principles

- Extract proven reusable responsibilities, not a speculative experiment
  management framework. Keep configuration, questions, visualization, and
  scientific interpretation visible in notebooks; put reusable workflow,
  evidence handling and nontrivial calculations in focused Python modules.
- Jupyter is a client of the existing `battle_agent_rl.experiments.ppo`
  infrastructure, not a second trainer, game evaluator or artifact format.
  Core remains authoritative for rules, scores and game endings. Keep
  notebook dependencies out of the serving/runtime requirements.
- Increments 01 and 02 are behavior-preserving refactorings: no changes to
  the pilot's scenario, arms, seeds, reward, selection rules, numerical
  analysis, or running/loading semantics. Compatibility fixes must not
  alter historical evidence or loosen validation to make old files load.
- Distinguish historical evidence reading from exact historical replay.
  Preserve existing campaign identity, provenance, validation, freeze and
  audit-replay guarantees; do not modify official archives, previous run
  artifacts or serving checkpoints.
- Store new generated artifacts outside the checkout, in distinct,
  configurable non-serving directories. Reuse matching complete records;
  reject incompatible or incomplete ones rather than silently overwriting
  or retraining. Load-only mode must never initiate training or games.
- Add and update unit tests for each increment; use deterministic small
  fixtures and bounded seeded smoke campaigns/notebook executions. Run
  `./server-side-checks.sh` for Python changes, and verify affected historical
  replay contracts when shared evaluation code changes. Never make the
  full strength experiment part of routine tests or implementation work.

## 01 — Extract notebook infrastructure

**Status:** Planned.

**Objective:** Reduce the existing notebook's operational plumbing while
retaining its completed pilot and both execution modes.

**Bounded scope:**

- Review Sections 2, 4–5, 7–8 and the existing campaign entry points. Extract
  reusable repository/evidence location, archived JSON loading, campaign
  invocation, and run/config/path handling into cohesive Python modules
  in the RL project. Reuse existing campaign helpers and validators where
  appropriate; keep the CLI and currently supported workflow intact.
- Extract the run-or-load orchestration and training, validation/selection
  and held-out artifact readers. Preserve checks of plans, configuration,
  checkpoint identities and digests, scheduled vs completed games, seed
  and opening identity, valid core endings, and the all-runs-frozen gate
  before held-out play. Keep actionable errors for missing, mismatched,
  corrupt or partial evidence.
- Respect the historical configuration shape and Increment 20's
  `objective_security_weight` default. Reconcile inputs using the existing
  version-aware campaign contract, not blanket equality relaxation or
  rewriting stored files. New pilot runs use the current schema with
  security disabled; existing format 1 pilot results remain readable.
- Refactor the existing notebook to call the extracted functions, retaining
  its experiment definition, analysis, completed-results narrative and
  default full-pilot / explicit load-only behavior. Keep the run IDs and
  evidence paths compatible. Make the extracted workflow accept the
  notebook's experiment configuration rather than embedding pilot constants.
  Leave numerical analysis extraction to 02.
- Do not add new checkpoint evaluation modes, alter game or training
  behavior, or undertake broad package restructuring.

**Dependencies:** Existing notebook, reusable campaign runner, Increment 20
evidence compatibility.

**Observable completion evidence:** Focused tests cover matching and
mismatched configs (including historical and current formats), complete
and partial artifacts, digest/identity failures, missing-stage execution
and no execution in load-only mode. Run the notebook from a fresh kernel
in load-only mode against the saved pilot: its nine runs, nine selections,
576 games and existing reports regenerate unchanged; the archived
Increment 18 benchmark also remains available without pilot artifacts.
Exercise the run-or-load path on a tiny seeded campaign, including reuse on
a second invocation. Record the checks and comparison against the original
notebook. If the original local pilot artifacts are unavailable in the
implementation environment, record that limitation, run fixture-based
regression checks, and verify the real saved pilot before closing the
regression gate.

## 02 — Extract reusable experiment analysis

**Status:** Planned.

**Objective:** Make the notebook's existing data analysis reusable across
experiments without changing its calculated results or scientific claims.

**Bounded scope:**

- Review Sections 6 and 8–11. Extract pure calculations for completed
  episodes, rolling training summaries, reward decomposition, candidate
  and held-out summaries, and per-objective/cycle/terminal aggregation
  where they are reusable. Prefer existing campaign metrics over another
  implementation of the same arithmetic.
- Extract paired game indexing, effect estimates and whole-game-seed-block
  bootstrap calculations. Retain matching by model seed and game seed,
  comparability checks, equal weighting of model seeds, the existing
  resampling protocol and the range of individual model-seed effects.
  Separate game-seed uncertainty conditional on trained policies from
  uncertainty about retraining. Never calculate a paired effect for
  incompatible conditions or incomplete/mismatched seed blocks.
- Generalize grouping and comparison inputs sufficiently to support
  different shaping weights, model seeds and checkpoint/budget labels;
  avoid hard-coded pilot labels in reusable calculations. Interpret
  historical reward rows according to their format; expose the current
  separate reward components when present without misrepresenting older
  control-only evidence or changing its totals.
- Keep plots, table presentation, experiment-specific comparisons,
  hypotheses and conclusions in the notebook. Retain the distinction
  between raw training return and playing strength, authoritative final
  scores and cycle-start samples conditional on reaching that cycle;
  include actual sample counts and do not invent late-cycle observations.
- Adapt the original notebook to use the shared analysis. Do not introduce
  new experiment settings, new significance criteria, new instrumentation,
  or fixed-checkpoint evaluation in this increment.

**Dependencies:** 01.

**Observable completion evidence:** Add unit tests with small known data
sets for summaries, reward/episode boundaries, paired differences, bootstrap
intervals and seed/model grouping, including malformed or missing pairs
and early-ending games. Regenerate the existing notebook's tables and
plots from the saved pilot without playing games; preserve the numerical
results (including estimates/intervals) and their interpretation, subject
only to normal display formatting. Record before/after comparisons.
Use bounded fixtures when full saved evidence is not available, and
complete the saved-pilot regression gate before marking done.

## 03 — Evaluate explicitly chosen training checkpoints

**Status:** Planned.

**Objective:** Enable a campaign client to measure the playing strength of
a specified recorded checkpoint at a known number of accepted orders,
independently of validation-selected checkpoint evaluation.

**Bounded scope:**

- The existing scripted-only held-out stage in
  `battle_agent_rl.experiments.ppo.scripted_evaluation` evaluates the
  policy in the campaign's immutable `freeze.json` / `selected/` bundle.
  Add a reusable fixed-checkpoint evaluation entry point to the campaign
  infrastructure; define its programmatic interface and whether a thin
  CLI entry point is useful in the numbered specification. Reuse the
  existing scripted game runner, deterministic masked inference and
  evaluation/metric logic.
- Identify candidates by their exact accepted-order checkpoint step and
  recorded artifact identity, not an arbitrary model ZIP. Preflight
  campaign config, scenario, versioned training/reward/reset evidence and
  candidate manifests/digests with existing validation. Reject missing
  or inconsistent candidates before playing. Preserve the full core
  horizon and configured opening variation, with fully scripted opponent
  epsilon zero and no learning.
- Fixed-checkpoint evaluation must not require manufacturing a validation
  selection or change the existing validation ranking, freeze, selected
  bundle, or selected-policy held-out evidence. Support more than one
  explicitly predeclared candidate from a campaign; keep fixed-step
  evidence isolated in write-once, unambiguous locations, separate from
  the existing selected-policy results.
- Retain sufficient plan, candidate/step, scenario, evaluated-seat,
  opponent, seed and runtime provenance to reload/verify results.
  Persist complete per-game records (including final scores and objective
  samples), scheduled/completed counts, validity and summary metrics;
  detect cutoffs, missing/duplicate games and evidence mismatches rather
  than reporting them as wins or usable complete results. Verify that
  evaluated policy/checkpoint data are unchanged.
- Keep fixed-step and validation-selected analyses explicitly labeled.
  Fixed-checkpoint evaluation is for predeclared comparisons, not for
  choosing a new winner or changing a freeze using the held-out set.
  Preserve all existing selected-checkpoint and official replay interfaces.
- Do not introduce the next experiment notebook or change training,
  rewards, selection criteria, or serving behavior in this increment.

**Dependencies:** 01–02 and the existing scenario campaign and artifact
contracts. The evaluation capability belongs in reusable campaign code,
independent of Jupyter.

**Observable completion evidence:** Add focused unit and integration tests
for checkpoint identity, preflight failures with zero games, matching
seed sets, deterministic legal play, output isolation and no replacement
of existing records or mutation of policy artifacts. On a small seeded
CPU campaign, evaluate at least two recorded checkpoints on the same
evaluation seeds and also run ordinary validation/frozen held-out
evaluation. Demonstrate that both evaluation paths can coexist and that
fixed-step results do not alter the selected artifacts or ranking;
verify existing replay behavior where affected.

## 04 — Prepare the next objective-control weight experiment

**Status:** Planned.

**Objective:** Deliver an executable research notebook for the question
already recorded in Section 12 of the existing notebook: does weight
0.75 improve on 0.5 or 1.0, and does the comparison change with additional
training?

**Bounded scope:**

- Create a new descriptively named notebook in
  `battle_agent_rl/notebooks/`. Preserve the original notebook as the
  reproducible half-budget experiment; reuse the infrastructure and
  analysis from 01–03. Centralize experiment ID, arms, seed sets,
  training budget, comparison checkpoints and run location in a clear
  configuration section backed by the existing campaign config, realizing
  the [target notebook experience](#target-notebook-experience). Derive
  the run matrix, output paths and standard comparison groups from that
  configuration.
- Start from this proposed design; finalize exact seed lists and the
  predeclared comparisons in the numbered specification:

  | Setting | Planned value |
  | --- | --- |
  | Scenario and sides | Same pinned Crossroads scenario and full horizon as Increment 18; PPO Wehrmacht, scripted Airborne |
  | Objective-control weights | `0.5`, `0.75`, `1.0` |
  | Objective-security weight | `0.0` (disabled in every arm) |
  | Model seeds | `9012`, `9013`, `9014`; fresh models, matched across arms |
  | Training budget | `16,384` accepted orders in each of nine runs (147,456 total) |
  | Checkpoint cadence | Every 2,048 orders, eight candidates per run |
  | Fixed comparisons | `8,192` and `16,384` orders, from the same training run |
  | Training settings | Increment 18's fixed epsilon 0.25, scripted openings, CPU policy architecture and remaining PPO/training settings |
  | Evaluation | Fully scripted Airborne, epsilon zero, deterministic masked PPO; matched game seeds |

- Predeclare training, validation and fresh held-out seeds before
  execution. Use ordered training pools matched across weights for each
  model seed and disjoint across different model seeds. Each pool needs
  at least 16,385 seeds under the current config contract; blindly
  extending the existing 10,000-spaced ranges would create overlap.
  Keep all training pools disjoint from validation and held-out seeds,
  and the fresh held-out set distinct from historical evaluation seeds.
  Ensure fresh held-out seeds have not been used for earlier training or
  tuning, using the recorded historical splits. Retain the existing
  24-validation/64-held-out game counts per candidate
  or policy unless an explicitly justified design decision changes them.
- Record the resolved configuration, planned comparison identities,
  evidence paths and actual source/runtime provenance. Verify matched
  initial policy digests within each model seed across weights. Retain all
  checkpoint candidates; select the ordinary policy using validation
  only, and freeze every selection before held-out play. Use 03 to evaluate
  the two predeclared fixed checkpoints from each run on the same fresh
  held-out seeds, with separately identified selected-policy results.
- Keep the useful analyses from the original notebook: training progress
  and reward decomposition, validation progression, per-model-seed and
  aggregate wins/losses/win rates, final objective counts/margins,
  per-objective and cycle/terminal behavior, and paired effect estimates
  and uncertainty for both equal-step weight contrasts and within-run
  budget contrasts. Distinguish the fixed-step and selection questions;
  historical pilot/Increment 18 results on different game seeds are
  descriptive references, not paired controls.
- Keep the notebook executable from a fresh kernel in local JupyterLab and
  AWS SageMaker Studio, using the existing CPU environment and configurable
  run storage. Preserve run-or-load and load-only behavior; document the
  expected workload and an explicit bounded smoke configuration separate
  from the real experiment. Leave generated artifacts outside the repo
  and record findings only after actual execution. No managed SageMaker
  jobs, new reward shaping, broader hyperparameter search or promotion.
- The planned three-arm comparison does not establish that shaping beats
  terminal-only training at 16,384 orders. A fourth `0.0` arm would address
  that question at the cost of three additional runs; treat it as a
  deliberate experiment-design decision before execution, not an implicit
  requirement or a post-results addition.

**Dependencies:** 01–03.

**Observable completion evidence:** Add/update tests for experiment matrix
construction, seed separation, comparison identities and run/load validation.
Execute the notebook end to end from a fresh kernel with a small seeded
smoke workload, including both fixed-checkpoint and validation-selected
analysis and a second load-only execution that does not launch games.
Demonstrate config-only adaptability by changing the ID, weights, seeds,
training budget and comparison checkpoints in a bounded smoke configuration;
no changes to shared implementation or standard orchestration/analysis cells
should be needed. Verify the real configuration without executing the full
workload (nine training runs; with 24/64 seeds, 1,728 validation games, 1,152 fixed-step
held-out matchups and 576 selected-policy held-out matchups; some selected
checkpoints may coincide with fixed steps). Confirm the original notebook
still runs in load-only mode. Document how to run the full experiment in
local JupyterLab and SageMaker Studio. Report whether hosted execution was
actually verified; do not claim AWS verification from a local smoke.
Completion means the notebook is ready for the researcher to run, not
that the experiment has been executed or that playing strength improved.

## Open Questions

Resolve these in the 04 specification before launching the real experiment:

- Include the additional terminal-only arm, or keep the nine-run weight
  exploration already proposed in the existing notebook?
- Reuse the historical validation split as an established selection control,
  or predeclare a new shared validation split? Either choice must preserve
  separation from training and fresh held-out seeds.
