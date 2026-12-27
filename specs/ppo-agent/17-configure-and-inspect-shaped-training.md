---
title: "PPO Agent 17: Configure and inspect shaped training"
date_created: 2026-12-27
tags: [design, ppo, training, rewards]
---

# Introduction

Make objective-control shaping configurable in Proximal Policy Optimization
(PPO) training and retain enough evidence to explain each reward.

## 1. Purpose & Scope

Extend the standalone `scenario_train` command, the reusable campaign
`experiments.ppo.cli train` command, and the seeded non-learning
`scenario_inspection` command. Use the configured scenario and learner seat;
use Crossroads for verification. Increment 18 owns the playing-strength
comparison and its choice of weights. Serving and checkpoint promotion are
outside this increment.

## 2. Definitions

- **Accepted order:** One validated learner action consumed by the live
  environment, including hold. Invalid actions, opponent orders, resets and
  optimizer updates do not count.
- **Base reward:** `+1` for a core win, `-1` for a core loss and `0` for a core
  draw, a continuing transition or an external cutoff, relative to the learner.
- **Potential (`Phi`):** The normalized live objective margin from increment 16:
  the scoring side gets credit for objectives it occupies and the other side
  gets the rest, including empty objectives. Subtract opponent credit from
  learner credit and divide by objective count; use zero when there are none.
- **Raw reward:** The reward returned by `MaskedScenarioEnv.step()` at the Gym
  adapter boundary, before the Stable-Baselines3 (SB3) vector wrapper casts
  it to `float32` and before SB3 adds any cutoff value bootstrap.

## 3. Requirements, Constraints & Guidelines

- **REQ-001 — Resolve one weight and one discount.** Accept a finite numeric
  `objective_control_weight` in `[0, 1]`. Reject booleans, strings in JSON or
  Python inputs, null, non-finite numbers and out-of-range values before learning
  or creating run output. Parse CLI numeric text before validation. Omission
  resolves to `0.0`. Resolve the trainer's effective `gamma` once, default
  `0.99` for both commands, and pass that same value to the learner and the
  reward calculation. The existing programmatic `fit` algorithm override may
  supply `gamma` in `[0, 1]`; do not add a second training discount setting.
- **REQ-002 — Scale increment 16 without changing its timing.** On each
  accepted order, compute `shaping_reward = weight * (gamma * phi_after -
  phi_before)` and `reward = base_reward + shaping_reward`. Initialize at the
  first learner decision after opening play and clear state between episodes.
  Use `phi_after = 0` at true core completion and the live post-advancement
  potential at a cutoff, including any arrivals. Core completion takes
  precedence over the cap. Weight zero bypasses potential calculation and
  returns the exact base reward; weight one reproduces increment 16. Keep the
  existing direct `MaskedScenarioEnv` API: passing only
  `objective_control_gamma` still selects unit weight; omitting it or passing
  `None` still disables shaping.
- **REQ-003 — Record actual rewards at the Gym adapter boundary.** Capture
  the components and the exact reward returned by the adapter for each accepted
  transition, before the vector wrapper casts the reward or auto-resets and
  before SB3 bootstraps. Attribute the last order to the episode that produced
  it. Do not add a reward row for a reset, including an eager final reset,
  or an invalid action. Reuse the adapter-level reward calculation in
  inspection. The inspector must continue to work without Gymnasium, Torch or
  trainer imports and must audit core outcomes using the original base reward.
- **REQ-004 — Bind training provenance.** Every new run records the resolved
  reward definition, weight and discount. Every new campaign plan declares
  its format explicitly, independently of the opponent schedule version and
  of the reward descriptor. Require the descriptor even at weight zero.
  Validate and replay historical unversioned plans through their existing
  path without rewriting their artifacts.
- **REQ-005 — Preflight loaded checkpoints before evaluation.** For a new
  campaign, check the plan, training evidence and every candidate manifest
  for agreement. Load every candidate and check its model's `gamma` against
  both the manifest and campaign reward provenance before the first validation
  game. A failure for any candidate rejects validation with zero games played.
  Apply the equivalent provenance and loaded-model check to the frozen
  selected checkpoint before any held-out or audit replay game. Keep existing
  artifact identity and reset checks.
- **CON-001 — Keep the game and evaluation contracts.** Do not change core,
  the structural environment's base rewards, observations, masks, opponent
  curriculum, seed streams, model architecture, match ranking or serving.
  Given the same seeds and accepted actions, shaping changes only the raw
  reward and its evidence, and does not affect game advancement or random
  draws. Keep existing SB3 cutoff bootstrapping on the final observation once;
  do not add it to the raw reward or trace. Evaluation still uses core
  outcomes and the existing fixed opponents, regardless of training weight.

## 4. Interfaces & Data Contracts

| Entry point | Setting |
| --- | --- |
| Standalone `battle_agent_rl.ppo.scenario_train` | `--objective-control-weight FLOAT`; Python `train` and `fit` accept `objective_control_weight` |
| Campaign `battle_agent_rl.experiments.ppo.cli train` | Top-level JSON `objective_control_weight` |
| Non-learning `battle_agent_rl.ppo.scenario_inspection` | `--objective-control-weight FLOAT`; explicitly passing even `0` requests reward evidence using the command trainers' discount |

Use this versioned JSON descriptor (example with positive weight):

```json
{"version": 1, "definition": "terminal_plus_objective_control_potential",
 "objective_control_weight": 0.5, "gamma": 0.99}
```

Persist it as `plan.json:training_reward`, `training.json:training_reward`
in both trainers, and `manifest.json:training.reward` in every new trainer
snapshot. Use all four fields even at weight zero. Require known version and
definition and valid numeric values for a present descriptor. Keep manifest
format `3` and its top-level `reward` as the base reward/interface record;
shaping is training provenance. When `training.reward` is present, its
`gamma` must equal `training.algorithm.gamma` and the loaded model's `gamma`.
For campaign preflight, all three must equal `plan.json:training_reward.gamma`.
Reading a manifest alone does not verify the model's discount.

Both trainers write `training.json:reward_steps` in accepted-order order.
The campaign adds these fields to its existing log and retains `actions`,
`episodes` and checkpoint records. The standalone log must include the
reward fields and `collected_steps` (actual orders, even if SB3 rounds the
requested budget up to a full rollout). Each row contains:

| Field | Contract |
| --- | --- |
| `accepted_order`, `action` | One-based cumulative order index and encoded action ID |
| `base_reward`, `shaping_reward`, `reward` | Finite numbers; `reward` is the raw sum returned by the Gym adapter before the vector wrapper's `float32` cast and any cutoff bootstrap |
| `phi_before`, `phi_after` | The potentials used in the calculation, in `[-1, 1]`; both `null` when disabled |
| `terminated`, `truncated` | Boolean core-completion and external-cutoff flags, mutually exclusive |

Require one row per collected order. Campaign readers verify row indices,
action alignment with `actions`, ending flags and base rewards against
episode decision counts and outcomes, and component arithmetic against the
descriptor. Use adapter-level values for component arithmetic and inspector
parity, with absolute tolerance `1e-12` for computed values. To check the
collector's reward before bootstrap, cast the recorded adapter reward to
`float32` and compare it with the collector value at that precision. Do not
compare the uncast reward to the collector value using the adapter tolerance.
An unfinished final episode can have accepted orders but no ending; a
zero-order eager reset has no rows.

The opt-in inspector includes `training_reward` in its configuration JSON
line and adds the reward row fields to each `transition` line. In those lines
`reward` is the adapter-level total, with no vector cast or cutoff bootstrap.
Reset and ending lines retain their structural `reward` field (the base
reward), and the ending line does not count as an
extra transition. A game that ends before the learner acts has no reward
rows. Invocations without the flag preserve the existing trace format.

New campaign plans write `"plan_format_version": 1` at the top level of
`plan.json`. Dispatch on that marker:

| Saved marker | Required reader behavior |
| --- | --- |
| Integer `1` | Require a valid `training_reward` in the plan, training log and corresponding `training.reward` in each checkpoint manifest, even at weight zero. Reject missing or inconsistent evidence. |
| Absent | Use the historical path and require the original unversioned plan shape, with no `training_reward` in the plan. |
| Any other value or type | Reject as an unsupported or invalid plan format; do not fall back to the historical path. |

The marker is independent of `opponent_schedule.version` and the descriptor's
own `version`. Historical plans use terminal-only rewards and the original
saved config/protocol comparison; config defaulting must not make an omitted
field differ from an old saved plan or experiment plan. Accept historical
manifests and logs without the new fields, and reject a positive requested
weight against a historical plan. Do not rewrite historical plans, manifests,
freezes or audits. Legacy standalone and serving artifacts remain loadable
without reward provenance.

## 5. Acceptance Criteria

- **AC-001 — Configuration:** Both trainers accept omitted, explicit zero,
  fractional and unit weights and reject invalid inputs before writing a run.
  Verify that a programmatic discount override reaches both PPO and the
  shaping calculation. The default and explicit-zero runs match the existing
  terminal-only behavior for a fixed seed and runtime.
- **AC-002 — Accounting:** For fixed seeds and actions, verify parity of legal
  masks, observations, core results and RNG state across weights. Check
  weighted reward rows for a hold, continuing play, true completion and
  cutoff with an arrival, including the final row through auto-reset. Verify
  that the recorded reward equals the adapter return and the opt-in inspector
  agrees with the adapter-level components on the same controlled trajectory.
  Include a reward that changes when cast to `float32`; verify the collector's
  pre-bootstrap reward against the explicitly cast value. Verify one SB3
  bootstrap at cutoff and none at completion, with no bootstrap in either
  trace. Verify that inspection still runs without trainer dependencies.
- **AC-003 — Reproducibility:** Repeat bounded CPU runs through each training
  command at zero and at a positive fractional weight. For each setting,
  the repeats match ordered actions, reward rows and reset records on the
  same runtime; each run produces changed, reloadable weights and legal
  deterministic predictions. Different weights may lead to different actions
  during learning.
- **AC-004 — Plan format and compatibility:** Open a genuine historical
  unversioned campaign plan through the original config/protocol checks and
  validate and replay using its original rules and artifacts. Load the
  committed serving checkpoint and reproduce all 36 retained 09c audit games
  without altering the evidence. Given a new-format zero-weight plan with
  its `training_reward` removed, reject it before any evaluation games;
  do not treat it as historical. Also reject unsupported plan formats,
  invalid descriptors and misaligned reward rows before games.
- **AC-005 — Loaded-model preflight:** Given a valid candidate 1 and a
  candidate 2 whose manifest and artifact identity pass the campaign checks
  but whose loaded model has a different `gamma` from the manifest and plan,
  validation rejects the run with zero games played. Likewise, a mismatched
  loaded `gamma` for the frozen selected checkpoint prevents any held-out
  or audit replay game. Validate, freeze and replay a valid new shaped run
  with the existing evaluation protocol.

## 6. Test Automation Strategy

Use focused pytest cases for settings, weighted transition arithmetic,
recording under auto-reset and artifact compatibility. Reuse increment 16's
controlled completion and cutoff fixtures and the pinned CPU trainer for
command smokes. Exercise campaign checks through the normal validation,
held-out and audit replay commands.

## 7. Rationale & Context

Zero weight provides a control for increment 18; a fractional weight tests
weaker feedback, and one recovers the verified unit scale. Keeping the raw
components separate from core outcomes and cutoff value estimates makes the
trace useful for comparing rewards without treating a higher training reward
as evidence of stronger play.

## 8. Dependencies & External Integrations

Reuse increment 16's objective-control shaping, increment 14's opponent
curriculum, the existing scenario inspector and campaign artifact readers,
and the pinned Gymnasium and SB3-Contrib `MaskablePPO` stack. No external
service or new package is required.

## 9. Examples & Edge Cases

With weight `0.5`, `gamma = 0.99` and `phi_before = 1`, a Crossroads cutoff
whose post-arrival `phi_after` is `1/3` records base `0`, shaping `-0.335`
and raw reward `-0.335`. A core win from `phi_before = 1` on that same cap
uses `phi_after = 0`, records base `1`, shaping `-0.5`, and raw reward `0.5`.
Only the cutoff can receive SB3's separate value bootstrap. With weight
zero, the same two raw rewards are `0` and `1`.

## 10. Validation Criteria

Pass AC-001–AC-005 and `./server-side-checks.sh`. Retain the commands,
resolved settings, reward trace comparisons and checkpoint reload results
as completion evidence. After verification, update the strength schedule,
`PPO.md` and `PPO-EXPLAINER.md` with the delivered commands and meanings of
the reward fields. No strength result is required.

## 11. Related Specifications / Further Reading

- [Schedule 3: Crossroads playing strength](crossroads-strength-schedule.md#17--configure-and-inspect-shaped-training)
- [16: Objective-control reward shaping](16-objective-control-reward-shaping.md)
- [14: Opponent curriculum and epsilon decay](14-ppo-opponent-curriculum-and-epsilon-decay.md)
- [09: Campaign training, validation and held-out evaluation](09-crossroads-training-setup.md)
- [09c: Historical benchmark and audit replay](evidence/09c-crossroads-benchmark.md)

## Open Questions

No questions.
