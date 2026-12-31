---
title: "PPO Notebooks 03: Evaluate explicitly chosen training checkpoints"
date_created: 2026-12-31
tags: [design, ppo, evaluation]
---

# Introduction

Add a scenario campaign stage that measures how specific saved policies play
against the same scripted opponent on the same game seeds. Increment 04 will use
it to compare reward weights at equal training budgets and compare earlier and
later checkpoints within each run.

## 1. Purpose & Scope

Evaluate one or more explicitly requested checkpoints from one completed
campaign, and expose verified saved results to analysis without playing again.
Keep the stage callable without Jupyter. The next notebook, cross-run
orchestration and experimental comparisons belong to Increment 04. Existing
training, validation, selected-policy evaluation, replay, and serving contracts
remain unchanged.

## 2. Definitions

- **PPO:** Proximal Policy Optimization.
- **Checkpoint step:** The recorded number of accepted learner orders at a
  saved post-update snapshot.
- **Artifact identity:** The full candidate record in `training.json`, including
  its step, relative path, and manifest, archive and policy digests.
- **Freeze:** The existing `freeze.json` and `selected/` record of the
  validation winner.
- **Held-out seeds:** The campaign plan's evaluation game seeds, disjoint
  from its declared training and validation seeds.

## 3. Requirements, Constraints & Guidelines

- **REQ-001 — Preflight the request.** Open the existing campaign against its
  saved plan and scenario. Validate the completed training record using the
  existing version-aware checks. Require a nonempty list of distinct positive
  integer steps. Resolve each step to exactly one recorded candidate; never
  infer eligibility from a path, fall back to `selected/`, or substitute the
  nearest step. Before the first game, verify all requested candidates with
  the same artifact, loaded model and reset-history checks as validation.
  Unrequested candidate archives are not needed for this stage.
- **REQ-002 — Use the campaign evaluation protocol.** Run one fresh game per
  requested checkpoint and held-out seed, using the saved learner seat,
  scenario, full horizon and scripted opening settings. Use deterministic PPO
  inference with live legal-action masks against `scripted-live` with zero
  probability of random moves (epsilon `0`), regardless of training epsilon.
  Reuse the scripted campaign game path and objective sampling. Core owns
  endings and scores. Verify that policy parameters and evaluated artifacts
  did not change during evaluation.
- **REQ-003 — Isolate results from selection.** Store all fixed-checkpoint
  output in `fixed-checkpoints/` under the non-serving run directory. This
  stage must not require or consult a freeze to choose or load policies.
  It must not create or alter `validation/`, `freeze.json`, `selected/`,
  `held-out/`, training evidence or candidate artifacts. Existing commands
  must neither consume these new results nor treat them as selection or
  replay inputs. For a combined experiment, the caller must predeclare the
  fixed steps and complete all validation freezes before playing any held-out
  games; Increment 04 owns that ordering. Never use fixed-checkpoint results
  to choose a validation winner.
- **REQ-004 — Publish only complete results.** Record the request and
  provenance before playing. Require exactly one core-completed game per
  requested step and seed, with the expected artifact and evaluation
  settings. Reject missing, extra, duplicate or cutoff games and invalid
   scores or objective samples. When publishing and reading evidence, reuse
   Increment 02's objective-sample validation, including its requirement that
   the ending turn and every sample cycle be integers from `1` through the
   scenario horizon, inclusive. On both paths, when the scripted opponent opens,
   require a present, valid campaign first-seat opening record for every game,
   even for a single checkpoint. These records must match across checkpoints
   for each seed.
  Use existing campaign metrics for per-checkpoint summaries. Publish a
  successful report only after these checks pass. A failed or interrupted
  stage must never be usable as complete evidence.
- **REQ-005 — Verify retained evidence without playing.** Expose a read-only
  Python entry point that validates saved results against the current run,
  exact requested checkpoint set and plan. Check record bindings, artifact
  integrity, the full game matrix and the summaries recomputed from retained
   rows. Return verified evaluation settings and provenance alongside those
   rows and summaries so Increment 04 can assess comparability across runs.
   Increment 04 owns cross-run compatibility checks. The evaluation source
   revision and runtime are recorded separately from training and need not
   match them. Return a pending result only if the whole stage is absent. Reject
  partial, mismatched or corrupt output with run and stage context. A matching
  completed stage can be reused via this reader without launching evaluation.

## 4. Interfaces & Data Contracts

Add `fixed-checkpoints --config <campaign.json> --run-dir <directory>
--step <accepted-orders>` to `battle_agent_rl.experiments.ppo.cli`, with
repeatable `--step`. This stage always uses the scripted-only matchup; existing
`--scripted-only` and `--replay-audit` flags do not apply. Back the command with
campaign Python code accessible without notebook imports. The reader accepts
the opened campaign and expected steps, and returns the verified evaluation
metadata and provenance from `started.json` alongside game rows and summaries,
or a distinct pending result. Concrete Python names are an implementation
choice.

| Record in `fixed-checkpoints/` | Required contents |
| --- | --- |
| `started.json` | Evidence format version; plan and training-record digests; scenario identity/digest, evaluated seat and policy, effective horizon, opponent policy, epsilon and opening settings; ordered held-out seeds from the plan; full identities of requested candidates in ascending step order; evaluation runtime and source revision as captured by the campaign runtime recorder. |
| `games.json` | One existing scripted evaluation row per step and seed, including `step`, `artifact`, `model_seed`, game seed, policy/seat and opening records, core ending and final scores, and cycle-start and terminal objective samples. The ending turn and sample cycles are integers in `1..horizon`. `opening.first_seat` must contain a valid campaign opening record when the scripted opponent opens. Preserve the row shape used by Increment 02 analysis. |
| `report.json` | On success, bindings to `started.json` and `games.json` by digest, plus per-checkpoint scheduled and completed counts, outcome counts and rates, and final score and margin summaries computed by campaign metrics. This is the completion record. |

The execution entry point must claim a new destination exclusively and reject
an existing one, even if incomplete. Publish the completion record atomically
and last. A failed attempt must identify the failing step and seed when
applicable; any diagnostic files left behind do not count as successful
evidence. Do not change the existing campaign plan, training, or freeze formats.

## 5. Acceptance Criteria

- **AC-001:** A bounded seeded CPU campaign trains at least two checkpoints,
  validates and freezes a winner, then completes both the fixed-checkpoint
  stage and ordinary selected-policy held-out evaluation. Both requested
  checkpoints have exactly the same planned seeds. For the winning checkpoint,
  objective samples and game outcomes agree with the corresponding
  scripted-only held-out rows when run under the same settings.
- **AC-002:** The fixed stage also works with no freeze or selected files.
  Running it never creates or modifies selection files. With an existing
  selection, its bytes and those of existing held-out evidence are unchanged.
  The ordinary held-out replay still works without unselected archives.
- **AC-003:** Unknown or duplicate steps, incomplete training, or a missing,
  corrupt or mismatched requested artifact fail before any evaluation game,
  including when the bad artifact is for the second requested step.
- **AC-004:** The reader returns verified evaluation metadata and provenance,
  game rows and summaries without game play, including when the training
  revision and runtime differ from evaluation's. A missing stage returns
  pending. Interrupted output, altered metadata, incorrect summaries, wrong
  or mixed identities, missing or extra seeds, duplicates and cutoffs are rejected.
  A retry cannot overwrite existing output or expose a partial result as valid.
- **AC-005:** Publishing and reading reject non-integer or out-of-horizon
  ending turns and objective-sample cycles. Both reject missing or malformed
  first-seat opening records when the scripted opponent opens, even with one
  requested checkpoint, and mismatched openings across checkpoints for the
  same seed.

## 6. Test Automation Strategy

Add campaign unit tests with small fixtures for preflight, stage isolation and
reader failures. Test both publication and reading with non-integer and
out-of-horizon ending turns and sample cycles, missing or malformed openings
for a single checkpoint, and mismatched openings across checkpoints. Test that
the reader returns verified evaluation metadata and provenance without playing
games when training used a different revision and runtime. Include supported
historical reward formats where relevant to the reused checks.
Use the pinned central processing unit (CPU) environment
for the seeded smoke and existing replay coverage. Run
`./server-side-checks.sh`; do not run the full Increment 04 experiment.

## 7. Rationale & Context

Validation-selected results describe a training-and-selection procedure. Fixed
steps let the researcher compare budgets without conflating training progress
with validation selection. Matched seeds control starting randomness and
scripted openings; they do not guarantee the same later combat rolls once
policies take different actions.

## 8. Dependencies & External Integrations

Depends on Increments 01–02 and the existing scenario campaign store,
training evidence, `ScenarioPolicy`, scripted evaluator and summary metrics.
Reuse campaign evidence validation and the existing policy/game path for
both evaluation variants. No new service, package or storage backend.

## 9. Examples & Edge Cases

- For recorded steps `8192` and `16384`, pass `--step 8192 --step 16384`.
  Each step produces one row per planned held-out seed, even if validation
  picked one of the same steps.
- A game that core ends early is complete. Later cycle-start samples are
  absent; the terminal sample still describes the actual ending.

## 10. Validation Criteria

Retain the bounded campaign commands, identities, seed counts, reader checks,
and test and replay results under `specs/ppo-notebooks/evidence/`. Once verified,
mark 03 complete in the schedule and update `battle_agent_rl/PPO.md` and any
affected guide. No minimum win rate is required.

## 11. Related Specifications / Further Reading

- [Notebook schedule: Increment 03](implementation-schedule.md#03--evaluate-explicitly-chosen-training-checkpoints)
- [Increment 01: Notebook infrastructure](01-extract-notebook-infrastructure.md)
- [Increment 02: Reusable experiment analysis](02-extract-reusable-experiment-analysis.md)
- [Scenario campaign and selected-policy replay](../ppo-agent/09-crossroads-training-setup.md)

## Open Questions

No questions.
