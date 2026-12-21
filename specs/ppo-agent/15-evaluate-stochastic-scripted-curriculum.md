---
title: "PPO Agent 15: Evaluate the Stochastic Scripted Curriculum"
date_created: 2026-12-21
tags: [process, ppo, crossroads, evaluation]
---

# Introduction

Test whether decaying the probability of random scripted movement during
training produces stronger Crossroads play than holding that probability
constant. Evaluate both training arms and the existing serving checkpoint
against the same fully scripted Airborne opponent on fresh games.

## 1. Purpose & Scope

Run one predeclared, bounded experiment using the increment 14 trainer and
the existing masked evaluator. Deliver the comparison workflow, tests, and
replayable results, including negative or inconclusive results. Keep core
rules, scenario data, observation and action contracts, terminal rewards,
model architecture, and the serving bundle unchanged. Promotion and the
design of the next strength increment are separate decisions.

## 2. Definitions

- **PPO:** Proximal Policy Optimization. PPO plays Wehrmacht (core seat `1`);
  Airborne (core seat `0`) opens every game.
- **Epsilon (ε):** Probability that a live scripted player's eligible order
  samples a legal destination instead of taking the scripted choice. At
  `0`, seeded opening variation still applies.
- **Match points:** `1` for a core win, `0.5` for a core draw, `0` for a core
  loss, from Wehrmacht's perspective. **Objective margin:** Wehrmacht's
  final core objective score minus Airborne's final core objective score.
- **Model-seed pair:** One decay run and one fixed run initialized with the
  same model seed and given the same ordered training seed pool. An
  **evaluation seed block** contains all policies played on one game seed.

## 3. Requirements, Constraints & Guidelines

### REQ-001 — Predeclare the training comparison

Pin `d_day_crossroads` version `"1"` to raw scenario SHA-256
`325d4c799884b1b15251b2ea167a32868e82d5d2627dd7d08fb5793b0b5bfe68`
and scenario revision `ff04321c81956ad420ca158f17748fbe400ab399`.
Use the full eight-turn horizon without an external cycle cap, including in
training. Save the experiment plan before any training game. The plan binds
the six resolved campaign configurations and the evaluation protocol below.

| Setting | Predeclared value |
| --- | --- |
| Runs | Both arms at each model seed `9009`, `9010`, `9011`; initialize from scratch |
| Budget per run | `8192` accepted learner orders, rollout `128`, batch `64`, `10` epochs per rollout; one CPU environment |
| Eligible snapshots | Post-update steps `2048`, `4096`, `6144`, `8192` (`checkpoint_interval: 16` rollouts) |
| Decay arm | `epsilon_start: 1.0`, `epsilon_end: 0.0`, `epsilon_decay_steps: 4096` |
| Fixed arm | `epsilon_start: 0.25`, `epsilon_end: 0.25`, `epsilon_decay_steps: 4096` |
| Version 2 opponent schedule | `scripted-live` Airborne with `scripted_opening: {"mode": "randomized", "balanced_probability": 0.5}` in both arms |
| Training game seeds by model seed | `9009`: `210000:218193`; `9010`: `220000:228193`; `9011`: `230000:238193` |
| Shared validation game seeds | `240000:240024` |
| Shared held-out game seeds | `250000:250064`, distinct from all training, validation, and historical 09c games |

Ranges are start-inclusive and stop-exclusive. Use the existing 09/14
algorithm settings, including the `MultiInputPolicy` with separate `[64,64]`
Tanh policy/value networks, and the pinned deterministic x86 CPU runtime
with one Torch intra-op and one inter-op thread. Require matching initial
policy tensor digests within a model-seed pair. Apply increment 14's reset
progress, sequential game seeds, and independent movement RNG protocol.
Different episode lengths can change which resets are reached in a pair.
No warm start, sweep, early stopping, seed replacement, or budget extension.

### REQ-002 — Select on validation and freeze all six selections

Reload all four candidates in each run through the existing campaign
artifact loader and verify reset provenance. Play each candidate on all 24
validation seeds against `scripted-live` Airborne at ε = `0`, using the
declared opening settings and deterministic live-mask inference. Rank
within each run by descending match points, descending objective margin,
ascending snapshot step, then lexicographic relative candidate path.
Use exact totals; no diagnostic matchup enters the ranking. Require all
576 validation games to complete. Each run selects exactly one checkpoint;
there is no selection across model seeds.

Write the per-run freezes and one experiment freeze before the first
held-out reset. Bind the experiment plan, the six per-run freeze identities,
and the 09c serving bundle identity (freeze, manifest, archive and policy
digests). Load the latter read-only from
`battle_agent_rl/campaigns/ppo/09-crossroads/` and require the digests
published in the [09c benchmark](evidence/09c-crossroads-benchmark.md).
Reject missing or inconsistent bindings before play. Once written, freezes
and selected artifacts cannot be replaced by reselection.

### REQ-003 — Run a complete paired held-out matrix

For each of the 64 held-out seeds, play the six frozen selections, the 09c
frozen PPO policy, and `scripted-live` Wehrmacht at ε = `0` against
`scripted-live` Airborne at ε = `0`: **512 games**. Use the same declared
opening settings on the scripted seats and fresh game and controller state
for every cell. Reload PPO artifacts for deterministic masked evaluation
without learning. Within each block, verify Airborne's turn-one assignments,
orders and events through its first handoff or core ending match across all
eight cells. The shared seed does not force later rolls to match after play
diverges. Reject missing, duplicate or unexpected cells, illegal orders,
external cutoffs, opening mismatches and artifact or policy mutations.
Preserve failure evidence and issue no strength verdict for an invalid run.
Optional random/hold diagnostics are outside the official matrix and verdict.

### REQ-004 — Report results and uncertainty

- For each selected policy and each comparator, report games scheduled and
  completed, Wehrmacht win/loss/draw counts and rates, final objective
  score distribution, and mean final margin. Use core outcomes even when
  the final margin alone would imply a different result.
- Report objective control over time from the held-out games. Sample
  each objective's Airborne occupation bit at the start of each cycle
  (Airborne movement, after any arrivals and before its first order or an
  empty-turn advance). Also record a separate terminal sample at the actual
  core ending. Use the existing occupation encoding; an unoccupied-by-Airborne
  objective is credited to Wehrmacht, including when empty. Show each
  objective's Airborne control rate and mean objectives credited to each side
  by cycle, with the number of games reaching the sample. Do not carry
  terminal values forward to unreached cycles or insert the terminal sample
  into a start-of-cycle average.
- Report training outcomes separately by arm, model seed and realized
  reset ε: `0`, `(0, 0.25]`, `(0.25, 0.5]`, `(0.5, 0.75]`, `(0.75, 1]`.
  Include completed win/loss/draw counts and learner-order exposure in each
  bucket. Include partial-episode orders in exposure but exclude those
  episodes and eager resets from outcome denominators. Keep exact per-episode
  ε and reset progress in the training logs. Training win rates describe
  changing opposition and do not establish playing strength.
- **Primary contrast:** Decay minus fixed in held-out match points. Within
  each evaluation seed, compute the difference for each matched model seed,
  then average the three differences with equal weight. Take the mean
  across all 64 seed blocks. Report the three model-seed effects individually
  so variation or conflicting directions are visible. Also report paired
  final-margin differences and compare both arms separately to 09c PPO and
  scripted Wehrmacht on the same seeds. For arm-to-baseline effects, average
  the three policies' paired differences within each block. Baseline and
  margin contrasts are descriptive.
- For each aggregate contrast, report a two-sided 95% percentile interval
  from 10,000 bootstrap replicates. Start a fresh `random.Random(0)` for
  each contrast and call `rng.choices(ascending_seeds, k=64)` once per
  replicate. Keep all model-seed pairs together within each draw. Sum
  integer differences within blocks and across draws, using half-point
  units for match points and whole objective points for margins. Sort the
  replicate sums and take zero-based indices `249` and `9749`. These
  intervals are conditional on the three trained pairs; they do not
  estimate uncertainty over new training runs. For a valid run, compare
  the primary endpoint sums to zero before scaling or rounding: strictly
  above zero supports decay, strictly below zero favors fixed, and touching
  or crossing zero is inconclusive. Scale the primary estimate and
  endpoints by dividing by `2 × 3 × 64` for reporting. Report comparisons
  with the serving and tactical baselines separately from that verdict.

## 4. Interfaces & Data Contracts

Keep the comparison in `battle_agent_rl.experiments.ppo`. Reuse existing
campaign training, plan storage, checkpoint/manifest validation, selection
freeze, live game evaluation and paired statistics where applicable. Expose
documented commands for `train`, `validate`, `held-out`, and held-out
`--replay-audit` with a supplied non-serving experiment directory. Keep
the comparison protocol separate from the existing campaign CLI defaults and
historical v1/v2 plan and audit formats. Capture the start-of-cycle sample
inside the shared turn-advance path, once when Airborne reaches movement
after arrivals and before an order or empty-turn advance. Do not reconstruct
it from the learner states returned by reset or step, which can already
include Airborne's entire turn. Capture the terminal sample separately when
core finalizes the game. Sampling is read-only and must not change orders,
observations, rewards, RNG consumption, scores or endings.

| Evidence | Required contents |
| --- | --- |
| Experiment plan and freeze | Protocol version, run IDs `(arm, model_seed)`, resolved config and run-plan digests, scenario and split identities, ranking and statistic definitions; freeze binds selected step, per-run freeze and artifact identities, and the 09c reference |
| Training and validation | Per-run plans, reset/action/outcome logs, initial and candidate policy digests, candidate manifests, per-game validation rows, rankings, selected manifest and ZIP |
| Held-out games | One row per `(seed, policy_id)` with seat mapping, arm/model seed/step and artifact identity where applicable, opening record, core outcome/reason, ending turn, learner-order count, both final scores, and ordered control samples (`cycle`, `boundary`, `airborne_control` in scenario objective order) |
| Held-out report and audit | Machine-readable and readable results, protocol validity, per-seed contrast inputs, aggregates, verdict, and complete legal masks, orders, events, scores, endings and control series for the first three seed blocks (24 games) |

## 5. Acceptance Criteria

- **AC-001:** Six runs each collect 8,192 legal orders and yield four
  changed, reloadable post-update candidates with verified reset histories.
  The 576 validation games determine six immutable selections before any
  held-out game starts.
- **AC-002:** All 512 official held-out games complete with matching
  Airborne openings within each seed block. A fresh process reloads the
  frozen policies and exactly reproduces the 24 audit games, without
  needing unselected ZIPs or changing weights or artifact bytes.
- **AC-003:** Reports reproduce from retained records and include the
  training ε summaries, objective-control series, paired effects and
  uncertainty, and the predeclared verdict even if negative or inconclusive.
  The serving bundle's digests match before and after the experiment.

## 6. Test Automation Strategy

Add focused Python tests for protocol and split validation, comparison
ranking and ties, the all-runs freeze gate, corrupt bindings, missing or
duplicate cells, unexpected cutoffs, and opening mismatch rejection. Use
synthetic rows to verify epsilon bucket boundaries, partial/reset accounting,
per-block averaging, interval arithmetic and verdict thresholds, including
an exact zero endpoint formed by canceling nonzero block effects. Verify
cycle samples across arrivals, empty phases and early completion, and compare
same-seed gameplay with and without sampling. Exercise the normal commands
with a small fixture; keep the full experiment out of routine unit tests.
Run `./server-side-checks.sh` and retain compatibility with the 09c audit replay.

## 7. Rationale & Context

The 09c PPO checkpoint lost all 64 games against scripted Airborne.
Comparing two fresh training arms isolates the declared schedule change;
the 09c checkpoint and scripted Wehrmacht anchor the result to existing play.
Fixed ε `0.25` matches the nominal order-indexed mean of a linear `1 → 0`
decay through half the budget followed by zero. Reset timing and episode
length can make realized exposure differ, so the result compares these
two schedules and does not isolate the effect of exposure ordering alone.

## 8. Dependencies & External Integrations

Depends on the delivered increment 14 curriculum and reset evidence,
the 09 campaign evaluator and committed 09c serving artifact, and the
existing pinned Python CPU training and inference dependencies. No external
service is required.

## 9. Examples & Edge Cases

- If the three paired match-point differences on one held-out seed are
  `+1`, `0`, and `−0.5`, that seed contributes `+1/6` to the primary estimate.
- If a game reaches cycle 4 and ends during Airborne's movement, retain its
  start-of-cycle-4 sample and its separate terminal sample. It contributes
  nothing to cycle 5 or later.

## 10. Validation Criteria

Publish the realized experiment and comparison at
`evidence/15-crossroads-curriculum-evaluation.md`, with paths to the retained
evidence and reloadable selected artifacts. Record the executed commands,
code revision, scenario bytes and normalized provenance, exact CPU/runtime
and dependency versions, and determinism settings. Include fresh-process
audit verification and instructions to regenerate the report from retained
rows. Review the findings before specifying the next strength change. Update
the schedule and PPO guides after the implementation and evidence are verified.

## 11. Related Specifications / Further Reading

- [Schedule 3: Crossroads playing strength](crossroads-strength-schedule.md)
- [14: PPO opponent curriculum and epsilon decay](14-ppo-opponent-curriculum-and-epsilon-decay.md)
- [09: Crossroads training and held-out evaluation](09-crossroads-training-setup.md)
- [09c: Retained serving checkpoint and benchmark](evidence/09c-crossroads-benchmark.md)

## Open Questions

No questions.
