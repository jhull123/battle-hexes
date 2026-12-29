---
title: "PPO Agent 20: Objective-security reward shaping"
date_created: 2026-12-29
tags: [design, ppo, crossroads, rewards]
---

# Introduction

Give Proximal Policy Optimization (PPO) training feedback when an objective
becomes safer or more threatened, even if neither side gains or loses credit.
Use the existing evaluator's mean security as a second, independently weighted
potential.

## 1. Purpose & Scope

Extend the shared reward shaper, both trainers and the non-learning inspector.
Support either learner seat, using Crossroads for verification. Core remains
authoritative for scoring and outcomes. The structural environment's rewards,
observations, actions, masks, opponent curriculum, and frozen inference stay
unchanged. Increment 21 owns the playing-strength comparison and choice of
experiment weights.

## 2. Definitions

- **Base reward:** `+1` for a core win, `-1` for a core loss, and `0` for a core
  draw, continuing play or an external cutoff, from the learner's perspective.
- **Control potential:** The existing normalized learner-relative margin in
  `[-1, 1]`, based on live objective credit rather than cached scores.
- **Security potential:** Increment 19's `aggregate`, the arithmetic mean of
  independent objective-security scores for the learner, in `[0, 1]`. Use it
  directly, without recentering, rescaling or subtracting the opponent's mean.
  Use `0.0` for an objective-free game.
- **Accepted order:** One validated learner action, including hold. PPO's
  discount `gamma` applies once per accepted order, even when the order
  advances through several phases or turns.

## 3. Requirements, Constraints & Guidelines

- **REQ-001 — Add independent shaping.** For each component with positive
  weight, compute `weight * (gamma * phi_after - phi_before)`. Use the same
  effective `gamma` for both components and `MaskablePPO`. Add the two
  contributions to get `shaping_reward`; add that to the base reward for
  the raw Gym reward. At zero weight a component contributes exactly `0.0`,
  records null potentials, and does not evaluate its potential. Zero security
  weight preserves the previous reward values for any control weight; two
  zero weights return the base reward exactly. Keep the existing control
  formula and discount configuration (`0.99` in both CLIs and the campaign;
  standalone `fit` can still override it).
- **REQ-002 — Sample at the existing decision boundaries.** Reset clears both
  cached potentials and initializes enabled components at the first actual
  learner decision after opening play and any automatic empty turns. Reset
  emits no reward row. After an accepted order and all automatic advancement,
  sample the returned state and reuse its values as the next step's
  `phi_before`. Invalid actions do not consume an order, evaluate a potential,
  or alter cached values. Use the existing read-only PPO security adapter
  with the learner binding and the current seat's unspent order IDs; on
  continuing learner turns use the live pending IDs, including after a hold
  has spent its order. Sample security at most once at each boundary for an
  enabled episode.
- **REQ-003 — Distinguish core completion and external cutoff.** At true
  completion set each enabled `phi_after` to `0.0` without evaluating security,
  regardless of final credit. Core completion takes precedence on the cap.
  At cutoff sample the actual post-wrap board, including arrivals and the
  scenario's remaining horizon. The cutoff clears the environment's learner
  pending set and masks; for security, derive fresh available IDs using
  `pending_at_movement_start` with the *current* seat's binding, which can be
  the opponent's. Still use the learner's binding as the scoring perspective.
  Do not advance or mutate the game to derive availability. Keep the existing
  Stable-Baselines3 (SB3) bootstrap once from the final cutoff observation,
  with no bootstrap at core completion. Do not include a value bootstrap in
  the raw reward or sample the auto-reset board for the preceding order.
- **REQ-004 — Record and preflight the actual settings and rewards.** Record
  one raw reward row per accepted order in both trainers and use the same shaper
  in inspection without importing Gymnasium or trainer libraries. Preserve
  core outcome auditing and Gym's existing error if reset ends before a learner
  decision. Within a single campaign, preflight format, weights, reward
  arithmetic and checkpoint provenance for all candidates before that
  campaign plays its first validation game. Preflight the frozen selection
  before any held-out or audit replay games. Increment 21 owns preflight
  across comparison arms.

## 4. Interfaces & Data Contracts

| Entry point | New setting |
| --- | --- |
| `battle_agent_rl.ppo.scenario_train` | `--objective-security-weight FLOAT`; Python `train` and `fit` accept `objective_security_weight` |
| `battle_agent_rl.experiments.ppo.cli train` | Top-level campaign JSON `objective_security_weight` |
| `battle_agent_rl.ppo.scenario_inspection` | `--objective-security-weight FLOAT`; either weight flag, even explicitly `0`, enables reward evidence |
| `MaskedScenarioEnv` | Use `training_reward=TrainingReward(..., objective_security_weight=...)`; retain the legacy `objective_control_gamma` shortcut as control-only and mutually exclusive with explicit `training_reward` |

Default the new weight to `0.0`. Validate each weight independently as a finite
number in `[0, 1]`; reject booleans, null, strings in JSON/Python, and invalid
numeric values before learning or creating run output. Parse CLI numeric text
before validation. Preserve `TrainingReward(control_weight, gamma)` positional
semantics.

New runs write this descriptor, including both weights even at zero:

```json
{"version": 2, "definition": "terminal_plus_objective_control_and_security_potentials",
 "objective_control_weight": 0.25, "objective_security_weight": 0.5, "gamma": 0.99}
```

Use the existing locations: `plan.json:training_reward` (campaign),
`training.json:training_reward` (both trainers), checkpoint
`manifest.json:training.reward`, and the opt-in inspector's configuration
line. Keep manifest format `3` and its top-level base reward contract.

Extend the existing `reward_steps` rows and opt-in inspector `transition`
lines as follows. Keep the existing order index, encoded action, ending
flags and base reward fields.

| Field | Meaning |
| --- | --- |
| `phi_before`, `phi_after` | Control potentials, or null when control is disabled |
| `security_phi_before`, `security_phi_after` | Security potentials, or null when security is disabled |
| `objective_control_shaping_reward`, `objective_security_shaping_reward` | The individual weighted contributions |
| `shaping_reward`, `reward` | Sum of contributions, and base plus that sum, respectively; before the vector wrapper's `float32` cast and any SB3 bootstrap |

Inspector reset and ending lines continue to show the base reward; with neither
flag, preserve the original trace. Eager auto-reset does not create a row or
overwrite the last row from the previous episode.

| Campaign plan format | Reader behavior |
| --- | --- |
| `2` (all new plans) | Require version 2 descriptors in the plan, log and manifests, and require the new row fields. |
| `1` | Require the original version 1 descriptors and validate the original control-only rows. Omit the new weight from saved-config comparison; reject a positive requested security weight. |
| Absent | Use the original unversioned compatibility path with both weights zero and both weight fields omitted from saved-config comparison. |

Reject unknown or mistyped format markers or descriptors; do not fall back to
an older path if required fields are missing. The new readers must read and
validate format 1 and unversioned evidence using their original format rules,
without rewriting logs, plans, experiment bindings, manifests, freezes or
audits. Standalone and serving artifacts without reward provenance remain
loadable. Keep the existing exact-replay guards, including checks for a
recorded source commit and runtime where the evidence binds them. Reader
compatibility does not require running an exact historical replay on the new
checkout.

For versioned campaigns, require agreement between resolved config, plan, log and
checkpoint descriptors, and between the descriptor discount, manifest algorithm
discount and each loaded model's discount. Keep the existing identity/reset
checks during preflight. For format 2, check field presence, finiteness,
potential bounds and within-episode continuity, disabled
and terminal conventions, and both component and total arithmetic at the
existing absolute tolerance `1e-12`. Keep order, action, base reward and ending
alignment checks. Full-horizon campaigns still reject truncated training rows.

## 5. Acceptance Criteria

- **AC-001:** Cover omitted, zero, fractional and unit weights and invalid
  inputs at the normal entry points. Verify terminal-only, control-only,
  security-only and combined rewards for a fixed trajectory. Check an
  equal-credit position change with different security, an unchanged nonzero
  potential on hold, and zero potential in an objective-free game.
- **AC-002:** Verify both learner seats, opening/reset isolation, spent
  orders, invalid retry, true completion on the cap, and a cutoff where core
  wraps to the opponent and deploys a reinforcement. Check the cutoff value
  against a direct adapter call with that seat's fresh IDs. Demonstrate that
  SB3 bootstraps exactly once at cutoff, never on termination, and uses the
  same final observation after vectorized auto-reset.
- **AC-003:** For each enabled component, check that the discounted shaping
  sum over `T` orders equals `weight * (gamma**T * phi_final - phi_initial)`
  on completed and truncated trajectories. Check inspector/Gym row parity and
  unchanged seeded game, RNG, observations, masks and outcomes at fixed actions.
- **AC-004 — Single-campaign preflight:** Reject malformed or mixed-format
  evidence, tampered component rows and loaded-model discount mismatches.
  With an earlier valid candidate and a later malformed candidate in the same
  campaign, verify zero validation games and no freeze. A malformed frozen
  selection must prevent held-out and audit replay games. Validate, freeze and
  audit-replay a valid new security-shaped campaign.
- **AC-005 — Historical reader compatibility:** With the new implementation,
  read and validate genuine format 1 control-only evidence and genuine
  unversioned evidence, including the frozen 09c serving checkpoint, without
  rewriting the evidence or bypassing format, provenance or identity checks.
  Verify that existing replay guards still reject a mismatched bound source
  commit or runtime before play.
- **AC-006 — Exact historical replay:** Use the original artifacts and replay
  guards. For the source-bound format 1 comparison, use the recorded source
  commit and runtime and follow the [increment 18 replay
  procedure](evidence/18-crossroads-objective-control-evaluation.md#verification-and-reproduction)
  to reproduce the retained audit. For 09c, use a compatible checkout
  containing the campaign code and retained evidence, run with the
  [documented pinned runtime](evidence/09c-crossroads-benchmark.md#reproduce-and-inspect),
  and match all 36 retained audit games exactly. The 09c plan's `git_commit`
  records training from a dirty checkout and does not identify the exact
  replay source. Report replay results separately from the new-reader check
  in AC-005.
- **AC-007 — Zero-security backward parity:** Run the same seeded trajectory
  before and after increment 20, with the same runtime, nonzero control
  weight, discount, and accepted orders. Set security weight to `0` in the
  new implementation. Compare the values of all pre-existing reward row
  fields, including `base_reward`, `shaping_reward`, `reward`, `phi_before`
  and `phi_after`, and require matching action and episode reset traces.
  Compare parsed field values; the schema versions need not produce
  byte-identical JSON.

## 6. Test Automation Strategy

Use focused Python tests and controlled core fixtures for arithmetic and
boundary cases; reuse the existing vectorized SB3 cutoff and campaign
preflight tests. Assert that disabled security never calls its evaluator and
that enabled security samples no extra boundaries. Use seeded CPU command
smokes for both trainers and non-learning inspection.

## 7. Rationale & Context

Security adds feedback while live credit is unchanged. The discounted
differences telescope, so at core completion they shift the discounted return
only by a constant for a given starting state. At cutoff the live residual
remains; SB3's learned value estimates the continuation separately.

## 8. Dependencies & External Integrations

Reuse increment 17's shared reward shaper and artifact readers, increment 19's
PPO adapter to the core evaluator, and the pinned Gymnasium/SB3-Contrib
training stack. No new packages or services are needed.

## 9. Examples & Edge Cases

With `gamma = 0.99`, unchanged control potential `0.5` at weight `0.25`
contributes `-0.00125`. An increase in security from `0.4` to `0.6` at
weight `0.5` contributes `0.097`. The combined raw reward for that continuing
step is `0.09575`, with base reward `0`.

## 10. Validation Criteria

Pass AC-001–AC-007 and `./server-side-checks.sh`. As a separate same-version
reproducibility check, use the new implementation and the pinned CPU runtime
to repeat bounded seeded Crossroads runs through both trainers with security
zero and with a positive security weight. For matching settings and seeds,
verify identical action, reward and reset traces, legal orders, changed
weights and reloadable checkpoints. Retain the commands and results as
completion evidence; then update Schedule 3, `PPO.md` and `PPO-EXPLAINER.md`.

## 11. Related Specifications / Further Reading

- [Schedule 3: Increment 20](crossroads-strength-schedule.md#20--objective-security-reward-shaping)
- [16: Objective-control reward shaping](16-objective-control-reward-shaping.md)
- [17: Configure and inspect shaped training](17-configure-and-inspect-shaped-training.md)
- [19: Objective-security evaluation](19-objective-security-evaluation.md)

## Open Questions

No questions.
