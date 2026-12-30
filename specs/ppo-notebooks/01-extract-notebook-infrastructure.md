---
title: "PPO Notebooks 01: Extract notebook infrastructure"
date_created: 2026-12-30
tags: [design, ppo, notebooks]
---

# Introduction

Move reusable experiment setup, campaign execution and evidence loading out of
the objective-control notebook. The refactored notebook must reproduce the
completed half-budget pilot analysis from saved evidence in a fresh kernel.

## 1. Purpose & Scope

Refactor [`18-objective-control-reward-shaping.ipynb`](../../battle_agent_rl/notebooks/18-objective-control-reward-shaping.ipynb)
and add focused Python helpers under `battle_agent_rl.experiments.ppo`. Keep
the research question, experiment definition, numerical analysis, plots and
interpretation in the notebook. Analysis extraction, fixed-checkpoint
evaluation, new instrumentation and a new experiment notebook belong to later
increments.

## 2. Definitions

- **PPO:** Proximal Policy Optimization.
- **Run:** One campaign for one arm (reward setting) and model seed.
- **Freeze:** The campaign's validation-only checkpoint selection and its
  selected artifact, saved before held-out play.
- **Evidence:** Existing campaign configuration, scenario, plan, training log,
  checkpoint artifacts, validation results and held-out records.

## 3. Requirements, Constraints & Guidelines

- **REQ-001 — Derive the pilot from explicit configuration.** Put researcher
  inputs in one labeled cell before orchestration. Derive the run matrix,
  output paths and displayed checkpoint steps from those inputs and the
  archived Increment 18 campaign configs. Expose the resulting configs and
  ordered seed splits for inspection. Use `CampaignConfig` validation and
  checkpoint calculation rather than a separate notebook schema or formula.
  Preserve the pilot protocol in Section 4.
- **REQ-002 — Reuse campaign execution.** Extract invocation and stage
  orchestration, keeping the notebook's separate training, selection and
  held-out sections. Reuse the existing campaign CLI with the kernel's Python,
  repository working directory and source import paths, `PYTHONHASHSEED=0`,
  `OMP_NUM_THREADS=1` and `MKL_NUM_THREADS=1`. Use `--scripted-only` for
  validation and held-out. Surface failures with the run ID, stage and relevant
  file or CLI error. Re-read and validate outputs after each successful command.
- **REQ-003 — Reuse complete evidence; distinguish absence from failure.** For
  each stage, inspect existing records for all applicable runs before starting
  any missing work in that stage. Before invoking any campaign stage or
  writing evidence, check all configured runs for downstream evidence whose
  prerequisites are missing or incomplete. In particular, an existing
  `held-out/` requires complete validation and a valid freeze; fail before
  invoking validation to create them. Reuse complete, matching records. Treat
  a wholly absent stage with valid prerequisites as pending and allow it to
  run in pilot mode. An already-saved matching input config without a run
  directory may be reused to start training. An existing run
  directory missing training evidence, any partial validation or held-out
  stage, malformed records, mismatched configs, or downstream evidence
  without its prerequisites must raise an error. Never repair, overwrite or
  silently rerun inconsistent evidence. Before any new held-out game, require
  a verified freeze for every configured run.
- **REQ-004 — Validate saved evidence without executing games.** Use
  `CampaignRun.open`, `read_training`, checkpoint artifact and reset checks, and
  the existing campaign ranking, game-matrix and summary functions where
  applicable. Share pure checks where needed; don't invoke evaluation to read
  records. Verify candidate identities and artifacts; check validation games
  against the configured seeds and candidates and verify report ranking and
  freeze agreement, including the selected artifact. Historical scripted-only
  freezes do not contain `validation_evidence`; validate their retained records
  without requiring or adding that binding. If a binding is present, verify it.
  Verify the held-out report against the plan, freeze, checkpoint and retained
  game rows: one completed PPO-versus-scripted game per configured seed, no
  cutoffs, matching policy and checkpoint identity, and consistent totals.
  Preserve the shared Airborne opening check across pilot runs.
- **REQ-005 — Honor campaign reward versions.** Accept original format 1
  control-only evidence and current format 2 control-plus-security evidence
  through Increment 20's readers and comparison rules. In particular, a
  format 1 config lacking the security weight matches an otherwise identical
  request with that weight set to zero. Use the existing compatibility path
  for valid unversioned terminal-only evidence; reject unknown versions,
  missing version-required fields and mixed reward records. Keep the recorded
  reward fields intact, including the total shaping and raw reward used by the
  existing notebook analysis. New runs use the current campaign writer.
- **CON-001 — Preserve boundaries.** Resolve experiment output paths outside
  the checkout and reject paths targeting serving artifacts, including via
  symlinks. Read the official archive in place without extracting or rewriting
  it. Keep notebook dependencies separate from serving and shared campaign
  code independent of Jupyter. Loading saved records is not exact replay;
  leave existing source, runtime, artifact and replay guards in force.

## 4. Interfaces & Data Contracts

| Interface | Contract |
| --- | --- |
| `BATTLE_HEXES_NOTEBOOK_MODE` | Unset or `pilot`: run missing stages and reuse valid evidence. `load-only`: read valid evidence, report pending work, and never run a campaign command, train, play or replay games, or write evidence. Reject any other value before executing stages. |
| Pilot identity | `half-budget-4096`; run IDs `half-budget-4096-<arm>-<model-seed>`; arms `terminal-only`, `half-weight`, `unit-weight` at control weights `0`, `0.5`, `1.0`; model seeds `9012`, `9013`, `9014`; security weight `0`. |
| Pilot protocol | Crossroads, PPO Wehrmacht, full horizon; preserve archived scenario, ordered training pools, randomized openings and PPO settings. Train 4,096 accepted orders per run with fixed opponent epsilon `0.25`; keep candidates at 2,048 and 4,096 orders. Use the shared 24 validation seeds (`330000`–`330023`) and separate 64 held-out seeds (`340000`–`340063`) against scripted Airborne at epsilon `0`. |
| Benchmark input | `battle_agent_rl/campaigns/ppo/18-crossroads-objective-control/records.tar.gz`; read the exact members `./plan.json` and `./held-out/report.json`. |
| Pilot storage | Default `~/.local/share/battle-hexes/notebook-runs/half-budget-4096/`; configurable root, with `configs/<run-id>.json` and `runs/<run-id>/`. Keep the existing campaign filenames and directory layout. |
| Data passed to analysis | Maps keyed by run ID for configs, training records, freezes and lists of held-out game rows. Return validated campaign records in their existing shapes so analysis can use the same fields and values. |

## 5. Acceptance Criteria

- **AC-001 — Pilot parity:** From a fresh kernel in load-only mode, the actual
  saved pilot yields 9 training runs, 9 freezes, 432 retained validation games
  and 576 held-out games. Follow the documented setup in Section 8 and run
  all cells with zero campaign invocations or games. The notebook reproduces
  the pre-refactor tables, plot data and paired intervals, including 8 pilot
  wins and the per-arm results, without rewriting evidence.
- **AC-002 — Bounded run or load:** A small seeded CPU configuration exercises
  train, scripted validation/freeze and scripted held-out through the helpers.
  A second pass reuses the evidence without invoking stages; a load-only pass
  also reads it without writes. Verify that an entirely absent later stage
  starts only in pilot mode and that a missing freeze blocks new held-out play.
- **AC-003 — Reward compatibility:** Read genuine format 1 pilot records and
  format 2 records with security enabled. Test the version rules in REQ-005,
  including zero-security config equivalence and rejection of a positive
  security request against a format 1 run.
- **AC-004 — Failure behavior:** Reject incomplete stages, mismatched configs,
  changed checkpoint artifacts, invalid validation rankings, and missing or
  duplicate held-out seeds. Verify that invalid evidence does not trigger
  replacement work and that a forbidden output path leaves evidence untouched.
  In pilot mode, give a run valid training and an existing `held-out/`
  directory, with no `validation/`, `selected/` or `freeze.json`. Require
  failure with zero campaign invocations and no evidence writes. In a
  separate case with the same valid training and no downstream artifacts,
  verify that pilot mode can start validation.

## 6. Test Automation Strategy

Add focused Python unit tests using temporary directories, retained-record
fixtures and a stubbed campaign invoker. Exercise the real campaign CLI with
the bounded CPU smoke. Run `./server-side-checks.sh` and the affected campaign
replay checks; use the recorded source and runtime for exact historical replay.
Routine tests must not train or evaluate the full pilot.

## 7. Rationale & Context

The saved pilot makes it possible to check that moving operational code leaves
the research results unchanged. Keeping readers separate from stage invocation
lets researchers reopen old evidence without spending compute or changing it.

## 8. Dependencies & External Integrations

**Supported fresh-kernel setup for the saved pilot:** Use an x86_64 Python 3.12
virtual environment with
[`requirements-ppo-x86-serving.txt`](../../requirements-ppo-x86-serving.txt),
[`requirements-notebooks.txt`](../../requirements-notebooks.txt) and
`pydantic>=2.12`. From the repository root, add the checkout's
`battle_agent_rl/src` and `battle_hexes_core/src` directories to `PYTHONPATH`,
launch `BATTLE_HEXES_NOTEBOOK_MODE=load-only jupyter lab` in that environment
and select its Python kernel. The notebook must document this setup and
how to point it at the saved pilot directory if it is outside the default
location in Section 4. The official archive is read from the checkout.

Load-only requires the pinned campaign environment; installing only the
notebook requirements is insufficient. The module defining `CampaignRun`
imports the checkpoint artifact module, which imports Torch and SB3-Contrib, and
artifact validation checks the installed Torch, Gymnasium, NumPy,
Stable-Baselines3 and SB3-Contrib versions against the manifest. Keep the
existing artifact integrity checks and model-loading and replay guards.
Load-only may load checkpoints for verification without training or playing
games. No new services or dependency groups are required.

## 9. Examples & Edge Cases

- An empty pilot root in load-only mode still displays the archived benchmark,
  reports missing pilot runs and omits pilot plots.
- A valid trained run with no validation or held-out artifacts is pending
  validation. A `validation/` directory without a matching `freeze.json` is
  an error in both modes, even if another run is ready to validate.

## 10. Validation Criteria

Record the bounded smoke and before/after results from the actual saved pilot.
If the pilot is unavailable, record fixture results and the limitation; leave
the regression gate open until AC-001 passes on the saved evidence. Once
implemented and verified, link the spec and evidence from the notebook schedule
and update `battle_agent_rl/PPO.md` and any affected guides.

## 11. Related Specifications / Further Reading

- [Notebook schedule: Increment 01](implementation-schedule.md#01--extract-notebook-infrastructure)
- [Official Increment 18 protocol](../ppo-agent/18-evaluate-objective-control-reward-shaping.md)
  and [evidence](../ppo-agent/evidence/18-crossroads-objective-control-evaluation.md)
- [Increment 20 reward formats and replay compatibility](../ppo-agent/20-objective-security-reward-shaping.md)

## Open Questions

No questions.
