---
title: "PPO Notebooks 04: Compare objective-control weights and training budgets"
date_created: 2026-12-31
tags: [design, ppo, notebooks, evaluation]
---

# Introduction

Prepare a Proximal Policy Optimization (PPO) experiment on Crossroads to test
whether objective-control shaping improves on terminal-only training, whether
weight `0.75` improves on `0.5` or `1.0`, and how those comparisons look after
additional training.

## 1. Purpose & Scope

Create `battle_agent_rl/notebooks/objective-control-weight-comparison.ipynb`.
Name research notebooks by purpose rather than implementation increment.
Preserve `battle_agent_rl/notebooks/18-objective-control-reward-shaping.ipynb`,
its completed half-budget pilot, and the official Increment 18 evidence.
This increment prepares the experiment for a researcher to run. It does not
add reward shaping, managed training jobs, hyperparameter search, or checkpoint
promotion.

## 2. Definitions

- **Arm:** One objective-control weight. Both shaping weights are zero in the
  terminal-only arm.
- **Run:** One arm trained from scratch with one model seed. A checkpoint step
  counts accepted learner orders, including holds.
- **Freeze:** The saved validation winner and its selected artifact.
- **Game-seed block:** All matched model-seed pairs for one held-out game seed
  in a contrast. Final objective margin is Wehrmacht's core score minus Airborne's.

## 3. Requirements, Constraints & Guidelines

- **REQ-001 — Keep a scientific record.** Put one clearly labeled configuration
  cell near the start. Specify the experiment ID, weights, model seeds, ordered
  game-seed splits, training budget, checkpoint cadence, comparison steps
  and contrast settings, storage location and execution mode. Derive run IDs,
  paths, matrices and standard analysis groups from it. Show the resolved
  protocol and retain it with the campaign evidence before running; reopening
  the same record must verify that it matches. Keep research questions, plots,
  behavioral investigation and interpretation in the notebook, and link its conclusions
  to the retained results and provenance. Preserve completed protocols and
  results; give materially different questions or protocols a new
  purpose-named notebook, experiment ID and evidence location.
- **REQ-002 — Enforce seed isolation and training controls.** Use the default
  protocol in Section 4. Match initialization and ordered training pools
  across weights within each model seed; verify matched initial policy
  digests. Arms may consume different prefixes of the pool. Check disjointness
  across model seeds' training pools and between every training pool,
  validation and held-out seeds before starting work. Document how the 64
  held-out seeds were checked against earlier training, evaluation and tuning
  records. Declare all splits and fixed steps up front and do not revise them
  in response to results.
- **REQ-003 — Freeze before either held-out stage.** Complete scripted-only
  validation on every candidate; freeze one winner per run by match points,
  then total final margin, earliest step, and candidate path, using the existing
  ranking. Verify all runs' freezes before starting any selected-policy or
  fixed-checkpoint held-out play. Evaluate all predeclared fixed steps
  regardless of the validation winner. Keep the two result sets separate,
  even when they contain the same checkpoint. Require one core-completed
  game per declared matchup and matching realized Airborne openings on each
  held-out seed across runs, steps and evaluation variants. Held-out results
  cannot change selection.
- **REQ-004 — Reuse and verify evidence.** Use the shared campaign
  orchestration, config and readers, extending notebook-side stage support to
  include Increment 03's fixed-checkpoint command and reader. Before starting
  missing work, check all configured runs for conflicting or orphaned evidence,
  including fixed results without all required freezes for this experiment.
  Run-or-load reuses complete matching records and runs only wholly absent
  eligible stages; both modes reject partial, corrupt or mismatched records
  with run/stage context. Load-only never invokes a campaign command, trains,
  plays or replays games, or writes experiment evidence. Show available
  diagnostics when stages are pending and explain any omitted contrasts.
  Keep evidence outside the checkout and serving paths, under existing path,
  artifact, version and replay checks.
- **REQ-005 — Derive and report matched contrasts.** At every configured
  fixed step, compare each non-reference arm against the configured reference
  arm. For each arm, derive within-run budget contrasts for every pair of
  configured steps, later minus earlier. Allow additional ordered arm pairs
  in the configuration cell, evaluated at every configured fixed step unless
  a subset is specified. Reject references to unknown arms or unrequested
  steps before starting work. Changing arms or steps requires no edits to
  standard orchestration or analysis cells. Present the validation-selected
  policies separately, with their selected steps visible. Use the Increment 02
  paired analysis for win-rate differences in percentage points and mean
  final-margin differences in objective units. Require complete declared model- and
  game-seed pairs, consistent checkpoint identity within each replicate,
  and comparable evaluation conditions. Report per-model effects, their
  equally weighted mean and observed range, and the unadjusted 95% interval
  from 10,000 whole-game-seed bootstrap draws (seed `0`). Intervals are
  conditional on the trained policies; the range describes observed retraining
  variation. Compare weight effects across budgets without inferring an
  interaction from separate intervals. Historical results on other game
  seeds are descriptive references, and an interval crossing zero does not
  establish equivalence.
- **REQ-006 — Make the results investigable.** Reuse Increment 02 diagnostics
  for training curves and reward components, validation rankings, held-out
  counts and rates, scores and margins, and per-objective occupation and
  credit. Training rewards are diagnostics for learning; use held-out
  outcomes for playing-strength claims. Plot cycle-start summaries
  conditional on reaching each cycle, with contributing counts. Show actual
  terminal samples separately, including early endings.
- **REQ-007 — Bind source and runtime for the whole experiment.** Before
  training, save a binding to the full clean source commit and effective
  campaign runtime: CPU architecture, Python and campaign dependency versions,
  Torch build, deterministic operations, thread counts and hash/thread
  environment settings. Reuse existing campaign runtime records and the
  Increment 18 binding approach; command arguments and executable paths do
  not determine compatibility. Before starting or resuming any stage that
  plays games, check the effective campaign environment and all retained
  stage provenance against the binding. Verify new stage records before reuse
  or analysis. Reject missing or incompatible bindings or evidence without
  starting more games, combining results or rewriting the binding. Load-only
  checks retained provenance against the saved binding, without requiring the
  current analysis checkout to match the experiment revision. Preserve
  historical pilot and archive analysis under their existing read-only
  contracts and artifact checks.

## 4. Interfaces & Data Contracts

| Area | Default research protocol |
| --- | --- |
| Identity and arms | `objective-control-16384`; control weights `0`, `0.5`, `0.75`, `1.0`; security weight `0`; model seeds `9012`, `9013`, `9014` in every arm. |
| Training | Twelve runs of 16,384 accepted orders. Use the pinned Increment 18 Crossroads v1 scenario and digest, PPO Wehrmacht (seat `1`), and full eight-cycle horizon without an external cap. Preserve the archived Increment 18 settings: scripted Airborne with fixed epsilon `0.25`, randomized scripted openings with balanced probability `0.5`, one deterministic CPU environment, rollout/batch `128`/`64`, and the same optimizer, discount and policy architecture. |
| Training pools | Predeclare a distinct ordered pool of at least 16,385 seeds per model seed, sufficient for all possible resets under `CampaignConfig`. Extend or redesign the historical pools; do not overlap the shared evaluation splits. |
| Validation | Reuse `330000`–`330023` for all runs. Checkpoint cadence stays at 16 rollouts (2,048 orders), giving eight candidates per run. Evaluate all candidates for 2,304 scheduled validation games. |
| Held-out | Share 64 fresh game seeds across the experiment. Evaluate steps `8192` and `16384` (1,536 scheduled games) and the validation-selected policies separately (768 scheduled games). Both evaluation splits use deterministic masked inference without learning against live scripted Airborne at epsilon `0`, with the pinned opening settings and full horizon. |
| Contrasts | At each fixed step, compare `0.5`, `0.75` and `1.0` against the reference arm `0`. Declare `0.75` minus `0.5` and `0.75` minus `1.0` as additional arm contrasts. Within each arm, compare `16384` minus `8192`. |

Use `CampaignConfig`, `NotebookCampaigns` and the existing evidence layout
(`configs/`, `runs/`, `held-out/`, `fixed-checkpoints/`); keep the pilot's
existing configuration and mode behavior compatible. Use `fixed-checkpoints`
with repeated `--step` arguments and `read_fixed_checkpoints` for verified
settings, provenance and rows. Group results by explicit arm, model seed,
evaluation variant and recorded checkpoint identity; feed one policy per
replicate to the existing paired analysis.

## 5. Acceptance Criteria

- **AC-001 — Inspect the full design without running it.** From a fresh
  kernel, resolve the full configuration and verify the pinned controls,
  declared splits, unique run IDs, candidate steps, planned game counts and
  all default contrasts in Section 4.
- **AC-002 — Exercise the notebook end to end.** Use the configuration cell
  alone to set up a bounded seeded CPU experiment in a separate root:
  at least two weights, two model seeds, two recorded steps, a small validation
  split and at least two held-out seeds. Use weights and steps different from
  the defaults and declare an explicit arm contrast. A fresh-kernel run
  binds the source and runtime before training, freezes all winners before
  either held-out stage, completes both evaluation matrices and renders
  training, validation, strength, paired and objective analyses with the
  configured contrasts.
  A second run-or-load pass reuses the same evidence without launching stages.
- **AC-003 — Regenerate results read-only.** A fresh load-only kernel reading
  the smoke evidence reproduces the tables, plot data and paired estimates
  without commands, game play or evidence changes. A wholly absent stage is
  reported as pending; a partial or mismatched stage stops execution. A
  compatible analysis environment at a different source revision can read
  consistently bound evidence.
- **AC-004 — Reject incompatible continuation and analysis.** With work
  pending, a dirty checkout, changed commit or incompatible campaign runtime
  blocks continuation before stage invocation. If one run or evaluation
  stage records incompatible provenance, both modes reject the evidence
  before combining results. The original binding remains unchanged.

## 6. Test Automation Strategy

Add and update Python unit tests around the shared notebook entry points:
matrix derivation, overlapping seed pools, invalid fixed steps, freeze
ordering across runs, fixed vs. selected evidence isolation, pending vs.
invalid evidence, and zero invocations and writes in load-only mode. Cover
binding creation before training, matching resume, rejection of missing or
mismatched source/runtime records from training, validation and either held-out
stage, and read-only loading from a different revision. Test default and
changed arm and step sets (including more than two steps), explicit contrasts
and invalid references. Use small saved-game fixtures to verify equal-step
and within-run grouping and rejection of missing pairs or mismatched openings.
Preserve existing pilot tests. Run `./server-side-checks.sh` for Python changes
and affected replay checks if campaign code changes.

## 7. Rationale & Context

Fixed steps isolate training-budget comparisons from checkpoint selection;
the selected-policy results describe the full training-and-selection
procedure. Matching game seeds controls the starting conditions and opening;
subsequent play and random events can diverge as the policies take different
actions.

## 8. Dependencies & External Integrations

Use the same notebook in local JupyterLab and SageMaker Studio JupyterLab.
Document how to select the compatible pinned x86_64 Python 3.12 PPO CPU
kernel with the [PPO requirements](../../requirements-ppo-x86-serving.txt),
[notebook requirements](../../requirements-notebooks.txt) and `pydantic>=2.12`,
locate the checkout and choose a persistent filesystem artifact root outside
it. Load-only also needs the compatible PPO runtime for verification. Use
the existing source/runtime provenance and keep notebook dependencies out of
serving. Studio runs on the notebook instance, with no managed job or new
storage backend.

## 9. Examples & Edge Cases

- If step `8192` wins validation, show it in both result sets under their
  respective labels. Do not pool or count the two evaluations as additional
  independent evidence.
- If one model seed lacks the later-step result, show verified earlier-step
  diagnostics but omit the affected budget contrast, identifying the gap.

## 10. Validation Criteria

Record the full configuration check, bounded smoke, load-only results and
test evidence under `specs/ppo-notebooks/evidence/`. If shared orchestration
or readers change, verify the original pilot with retained evidence
load-only and record the result. After verification, update the notebook
schedule, `battle_agent_rl/PPO.md` and affected guides. Implementation
acceptance does not require the full research workload or a strength gain.

## 11. Related Specifications / Further Reading

- [Notebook implementation schedule](implementation-schedule.md#04--prepare-the-next-objective-control-weight-experiment)
- [01: Notebook infrastructure](01-extract-notebook-infrastructure.md),
  [02: Reusable analysis](02-extract-reusable-experiment-analysis.md), and
  [03: Fixed checkpoint evaluation](03-evaluate-fixed-checkpoints.md)
- [Official Increment 18 protocol](../ppo-agent/18-evaluate-objective-control-reward-shaping.md)
  and [historical results](../ppo-agent/evidence/18-crossroads-objective-control-evaluation.md)

## Open Questions

No questions.
