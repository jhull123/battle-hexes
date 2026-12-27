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
- **Raw reward:** The reward returned to the collector before Stable-Baselines3
  (SB3) adds its cutoff value bootstrap. The reward traces describe raw rewards.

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
- **REQ-003 — Record actual rewards at the transition.** Capture components
  from the accepted transition before vectorized auto-reset can replace the
  final observation. Attribute the last order to the episode that produced
  it. Do not add a reward row for a reset, including an eager final reset,
  or an invalid action. Reuse the same reward calculation in training and
  inspection. The inspector must continue to work without Gymnasium, Torch or
  trainer imports and must audit core outcomes using the original base reward.
- **REQ-004 — Bind training provenance.** Every new run records the resolved
  reward definition, weight and discount. Require the manifest's discount
  to match `training.algorithm.gamma` and, when loading a new checkpoint,
  the loaded model's discount. For a new campaign, require the plan, training
  evidence and each candidate or frozen selected manifest to agree before
  validation games, held-out games or audit replay. Keep existing artifact
  identity and reset checks.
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
shaping is training provenance.

Both trainers write `training.json:reward_steps` in accepted-order order.
The campaign adds these fields to its existing log and retains `actions`,
`episodes` and checkpoint records. The standalone log must include the
reward fields and `collected_steps` (actual orders, even if SB3 rounds the
requested budget up to a full rollout). Each row contains:

| Field | Contract |
| --- | --- |
| `accepted_order`, `action` | One-based cumulative order index and encoded action ID |
| `base_reward`, `shaping_reward`, `reward` | Finite numbers; `reward` is the raw sum returned to SB3 |
| `phi_before`, `phi_after` | The potentials used in the calculation, in `[-1, 1]`; both `null` when disabled |
| `terminated`, `truncated` | Boolean core-completion and external-cutoff flags, mutually exclusive |

Require one row per collected order. Campaign readers verify row indices,
action alignment with `actions`, ending flags and base rewards against
episode decision counts and outcomes, and component arithmetic against the
descriptor. Use floating-point tolerance for computed values (for example,
absolute tolerance `1e-12` on the raw values). An unfinished final episode
can have accepted orders but no ending; a zero-order eager reset has no rows.

The opt-in inspector includes `training_reward` in its configuration JSON
line and adds the reward row fields to each `transition` line. In those lines
`reward` is the raw total. Reset and ending lines retain their structural
`reward` field (the base reward), and the ending line does not count as an
extra transition. A game that ends before the learner acts has no reward
rows. Invocations without the flag preserve the existing trace format.

Historical plans without `training_reward` use the original terminal-only
path and original saved config/protocol comparison; config defaulting must
not make an omitted field differ from an old saved plan or experiment plan.
Accept historical manifests and logs without the new fields in that path.
Reject a positive requested weight against a historical plan, and reject
missing or inconsistent reward evidence for a new plan, even at zero weight.
Use the saved plan format to distinguish these cases, independently of the
opponent schedule version. Do not rewrite existing plans, manifests, freezes
or audits. Legacy standalone and serving artifacts remain loadable without
reward provenance.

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
  one SB3 bootstrap at cutoff and none at completion. Compare the opt-in
  inspector's components with the training adapter on the same controlled
  trajectory, and verify that inspection still runs without trainer dependencies.
- **AC-003 — Reproducibility:** Repeat bounded CPU runs through each training
  command at zero and at a positive fractional weight. For each setting,
  the repeats match ordered actions, reward rows and reset records on the
  same runtime; each run produces changed, reloadable weights and legal
  deterministic predictions. Different weights may lead to different actions
  during learning.
- **AC-004 — Provenance and compatibility:** Reject invalid descriptors,
  missing new-run fields, misaligned rows and reward provenance mismatches
  before evaluation games. Validate, freeze and replay a new shaped run with
  the existing evaluation protocol. Load the committed serving checkpoint
  and reproduce all 36 retained 09c audit games without altering the evidence.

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

Pass AC-001–AC-004 and `./server-side-checks.sh`. Retain the commands,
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
