---
title: "PPO Notebooks 02: Extract reusable experiment analysis"
date_created: 2026-12-31
tags: [design, ppo, notebooks]
---

# Introduction

Extract the half-budget pilot's numerical analysis into reusable Python
functions. The existing notebook must regenerate the same statistics, tables
and plots from saved evidence and retain its scientific conclusions.

## 1. Purpose & Scope

Refactor Sections 6–11 of the
[objective-control pilot notebook](../../battle_agent_rl/notebooks/18-objective-control-reward-shaping.ipynb).
Keep the experiment definition, official benchmark presentation, plot styling,
table formatting and interpretation in the notebook. Preserve its pilot and
load-only workflows. Fixed-checkpoint evaluation, new instrumentation and the
next experiment notebook are outside this increment.

## 2. Definitions

- **PPO:** Proximal Policy Optimization.
- **Arm:** A named experiment setting, independent of how it is displayed.
- **Model seed:** The seed identifying a training replicate. A **game seed**
  identifies an evaluation matchup within a replicate.
- **Checkpoint step:** The recorded number of accepted learner orders at a
  checkpoint. A **freeze** records which checkpoint won validation.
- **Game-seed block:** All left-minus-right paired differences for one game
  seed across the matched model seeds in one contrast.

## 3. Requirements, Constraints & Guidelines

- **REQ-001 — Keep analysis read-only.** Place reusable functions under
  `battle_agent_rl.experiments.ppo`. Accept in-memory evidence from the
  Increment 01 readers and the archived benchmark. Return numeric records
  suitable for plotting and tabulation. Keep file access, artifact
  verification and stage execution at the existing boundaries; analysis must
  neither mutate its inputs nor require Jupyter or plotting libraries.
  Show diagnostics for each available, validated stage even when other
  configured runs or stages are pending.
- **REQ-002 — Summarize available training evidence.** Exclude unfinished
  episodes and cutoffs. Preserve per-run episode and win counts, means,
  optimizer updates and candidate steps. Compute rolling win rate and episode
  length over full windows of completed episodes, aligned to each window's
  last accepted order (20 episodes in the pilot). Where reward steps are
  recorded, sum `base_reward`, `shaping_reward` and `reward` separately over
  each completed episode's orders for undiscounted returns, and compute
  rolling raw return on the same windows. Use the existing version-aware
  readers; format 2's total shaping already includes control and security.
  For valid unversioned terminal-only records, report the available non-reward
  diagnostics and mark unrecorded returns as missing at episode, run and
  rolling-window levels. Do not reconstruct returns or require reward
  evidence absent from a supported historical format.
- **REQ-003 — Keep validation and held-out summaries distinct.** Read
  validation statistics and the selected identity from the verified freeze.
  Preserve the pilot display sort (descending scripted match points, descending
  total final margin, ascending checkpoint step, then run ID); it does not
  determine the winner. Return match points and game counts without inferring
  wins from match points in a draw-capable scenario. The pilot's wins column
  can retain its Crossroads-specific no-draw conversion. For held-out data,
  report scheduled, completed and cutoff counts, wins/losses/draws, completed
  game rates, mean final scores and mean final margin in evaluated-seat order.
  Reuse campaign metrics for outcome and score arithmetic.
- **REQ-004 — Separate cycle starts and actual endings.** Use recorded
  objective samples and the scenario's ordered objective coordinates and
  horizon. Reuse the existing objective sample checks and reject any ending
  turn or sample cycle outside `1` through the supplied horizon, inclusive.
  Report each cycle's contributing count, per-objective occupation rates and
  mean objective credit, conditional on reaching that cycle. A cycle with no
  samples has count zero and no mean. The terminal summary uses one sample per
  completed game at its actual ending; report the terminal sample count,
  early-ending count, mean ending turn and mean objectives by side. Do not
  carry samples forward or count cutoffs as terminal. Preserve the Crossroads
  convention: Wehrmacht credit is total objectives minus Airborne occupation.
- **REQ-005 — Require comparable pairs.** Match the two explicitly chosen
  sides by model seed and then by game seed. Within a contrast, require the
  same nonempty declared model and game seed sets on both sides, exactly one
  completed final game per expected matchup, and no extra rows. For each
  model seed on each side, require the same recorded checkpoint step and
  trained artifact identity across all game seeds. The step and identity may
  differ between sides and across model seeds. Check scenario ID and
  digest, evaluated seat and policy kind, opponent policy and evaluation
  settings (including scripted opening settings and epsilon), and effective
  cycle limit. Require the same realized first-seat opening for each game
  seed when the fixed opponent opens. Reject mismatches, duplicate records
  and incomplete or cutoff pairs with context identifying the contrast or
  matchup. The notebook must omit comparisons with unavailable evidence
  and explain what is missing, including weights without a benchmark
  counterpart. A submitted contrast must reject incomplete inputs.
- **REQ-006 — Preserve paired uncertainty.** Compute paired win-indicator
  and final-margin differences, left minus right; draws are not wins. Report
  win-rate effects in percentage points and margin effects in objective
  units. Return per-model-seed means, their equally weighted mean and their
  observed range. Resample whole blocks ordered by game seed with replacement,
  using as many blocks per draw as observed. Use 10,000 draws with a local
  `random.Random(0)` and sorted replicate indices `249` and `9749` for the
  95% interval. Reuse the campaign seed-block bootstrap arithmetic where
  possible; do not substitute its match-point metric or a helper that silently
  intersects available seeds for this contrast.
- **CON-001 — Preserve interpretation.** Training returns are diagnostics,
  not strength measurements. The pilot compares two training-and-selection
  workflows on reused published seeds; it cannot isolate training budget or
  serve as a fresh confirmation. Paired intervals measure game-seed variation
  conditional on the trained, selected policies. The across-model-seed range
  is descriptive and the intervals are unadjusted; crossing zero does not
  establish equivalence.

## 4. Interfaces & Data Contracts

Function names and concrete Python record types are implementation choices.
Use existing campaign record shapes at the input boundary.

| Operation | Inputs | Outputs |
| --- | --- | --- |
| Training diagnostics | Run ID, validated training record, positive episode window | Per-episode metrics and end orders, per-run summary and aligned rolling series; missing unrecorded returns, no points for an undersized window and no mean for zero completed episodes |
| Validation display | Run metadata and verified freeze with `validation_ranking` | Candidate identity and step, opponent statistics, mean margin and selected flag based on full checkpoint identity |
| Held-out and objective summaries | Explicit groups of game rows and scheduled counts; objective coordinates and horizon for objective summaries | Per-group outcome and objective statistics, including counts and absent means; enough numeric data for existing plots and tables |
| Paired comparison | Explicit left/right groups, declared seeds, recorded checkpoint steps and artifact identities, and comparable evaluation metadata from the saved plans and game rows | Per-seed pairs or effects, model and game-seed counts, per-model means, overall estimates, intervals and model-seed ranges |

Use run IDs or explicit metadata to retain arm, model seed and recorded
checkpoint step. Never parse them from display labels. Allow callers to request
per-run, per-arm or per-step groups without hard-coded weights, seed counts or
steps. Pool different validation-selected steps only when the caller requests
an arm-level summary of selected policies. Keep training, validation and
held-out inputs distinct; accepting a recorded step does not evaluate it.

## 5. Acceptance Criteria

- **AC-001:** Known format 1 and format 2 fixtures yield the expected reward
  sums, rolling x/y values and empty-window behavior. A valid unversioned
  terminal-only fixture without reward records yields the expected non-reward
  diagnostics and missing return metrics. Validation displays the frozen
  identity even in a tie; held-out summaries count draws and cutoffs
  separately from losses.
- **AC-002:** Early-ending game fixtures produce smaller later-cycle sample
  counts and separate terminal statistics. Malformed sample boundaries or
  occupation vectors, out-of-horizon ending turns and out-of-horizon sample
  cycles are rejected.
- **AC-003:** Known paired fixtures work with different arm names, model seeds
  and checkpoint identities, including different valid identities across
  sides and model seeds. Shuffling records leaves estimates and intervals
  unchanged. Empty, duplicate, incomplete or incompatible inputs, including
  mixed checkpoint steps or artifact identities within a single side's
  replicate, fail before an estimate is reported.
- **AC-004:** Fresh-kernel load-only runs before and after the refactor read the
  actual saved pilot: nine training runs, nine freezes, 432 validation games
  and 576 held-out games. Verify equivalent tables, plot data, labels and
  full-precision estimates, interval endpoints and model-seed ranges to
  floating-point roundoff. Verify eight pilot wins versus 32 benchmark wins
  in the matched records. Guard against campaign invocations, training and
  game play, and verify that neither the pilot nor the archive changes. An
  absent pilot still displays the benchmark and omits pilot results. In a
  partially completed experiment with valid saved stages and wholly absent
  pending stages across runs, load-only mode displays the available training,
  validation and held-out diagnostics, and explains which comparisons it
  omits for missing evidence. Existing incomplete or inconsistent stage
  records still fail the Increment 01 evidence checks.

## 6. Test Automation Strategy

Add and update Python unit tests with small fixtures for AC-001–AC-003 and
the partial-experiment behavior in AC-004. Cover legacy records without
rewards, mixed checkpoint steps and same-step mixed artifacts within a
replicate, and out-of-horizon ending turns and sample cycles. Test mismatched
scenario, seat, opponent, opening and cap independently, as well as missing or
extra seeds, cutoffs and a regrouping by checkpoint step. Verify the
partial-experiment notebook behavior in a fresh load-only kernel alongside
the full saved-pilot regression. Run `./server-side-checks.sh`. If shared
campaign metric code changes, verify affected retained reports and replay
contracts using the recorded revision and runtime for exact historical replay.
Do not rerun the full pilot for testing.

## 7. Rationale & Context

The saved pilot is the regression baseline. Extracting its calculations while
leaving presentation in the notebook lets later experiments reuse the same
metrics without inheriting its three arms, two budgets or benchmark labels.

## 8. Dependencies & External Integrations

Depends on Increment 01 evidence readers, existing campaign metrics and the
official Increment 18 archive. The notebook regression uses the pinned x86_64
PPO CPU and notebook environment documented in Section 14 of the notebook.
No new dependency group or service is required.

## 9. Examples & Edge Cases

- If one game ends in cycle 2 and another in cycle 3, cycle-start counts are
  `2, 2, 1`; the terminal summary has two samples and a mean ending turn of
  `2.5`. Neither game's terminal sample is included in a cycle-start mean.
- If two model seeds each have paired games on seeds `10` and `11`, there
  are two bootstrap blocks, not four independent pairs. If either model seed
  lacks seed `11` on either side, reject the comparison.

## 10. Validation Criteria

Record before/after regression evidence under `specs/ppo-notebooks/evidence/`,
including environment, inputs, numeric and presentation comparisons, and the
read-only checks. If the pilot is unavailable, report fixture results and leave
AC-004 open. After implementation and verification, mark 02 complete in the
notebook schedule and update `battle_agent_rl/PPO.md` and affected guides.

## 11. Related Specifications / Further Reading

- [Notebook schedule: Increment 02](implementation-schedule.md#02--extract-reusable-experiment-analysis)
- [Increment 01 specification](01-extract-notebook-infrastructure.md) and
  [saved-pilot regression evidence](evidence/01-notebook-infrastructure.md)
- [Official Increment 18 evidence](../ppo-agent/evidence/18-crossroads-objective-control-evaluation.md)
- [Increment 20 reward formats](../ppo-agent/20-objective-security-reward-shaping.md)

## Open Questions

No questions.
