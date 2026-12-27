---
title: "PPO Agent 16: Objective-control reward shaping"
date_created: 2026-12-27
tags: [design, ppo, crossroads, rewards]
---

# Introduction

Give Proximal Policy Optimization (PPO) feedback about changes in objective
control between its orders while preserving the reward for the core game result.

## 1. Purpose & Scope

Implement opt-in shaping at the Gymnasium training boundary for the existing
scenario environment. Crossroads is the main verification scenario; use
scenario objective data and support either learner seat. Increment 17 adds
trainer settings, provenance and reward traces; increment 18 measures playing
strength. Objective security, combat power and checkpoint promotion are out
of scope.

## 2. Definitions

- **Scoring side:** The player selected by core's `objective_control` rule.
  This role is independent of the learner seat.
- **Decision boundary:** The first learner state returned by reset or the
  state returned after an accepted learner order and all automatic advancement.
- **Base reward:** `+1` for a core win, `-1` for a core loss, and `0` for a core
  draw or any nonterminal transition, from the learner's perspective.
- **`gamma`:** The PPO discount factor per accepted learner order.

## 3. Requirements, Constraints & Guidelines

- **REQ-001 — Compute live objective margin.** Use the existing
  `objective_control` occupation bits and the bound scoring player. Let `N`
  be the number of objectives and `C` the number occupied by that player.
  The scoring side gets credit for `C`, the other side for `N - C`, including
  empty objectives. Count each objective once, even when several units occupy
  its hex. Separate objectives on the same hex count separately; declared
  point values do not weight the count. For `N > 0`, define `Phi` as
  `(learner_credit - opponent_credit) / N`, in `[-1, 1]`. For `N = 0`,
  `Phi = 0` without requiring a scoring side. Do not read cached `scores` for
  shaping or invoke scoring or victory evaluation to refresh them.
- **REQ-002 — Shape once per accepted order.** At reset, clear any prior
  potential and initialize it from the first actual learner decision after
  opening play and empty-turn advancement. Reset emits no shaped reward.
  Let `phi_before` be that cached potential (or the previous step's potential).
  After the order and all resulting movement, fire, combat, opponent play and
  arrivals have resolved as applicable, compute `phi_after` from the returned
  state. Return `base_reward + gamma * phi_after - phi_before` at unit scale,
  and cache `phi_after` for the next decision. Use one factor of `gamma` for
  the entire step, including holds and steps that span multiple turns. Invalid
  orders do not change the cached potential or any game state. Preserve Gym's
  existing reset error when there is no learner decision.
- **REQ-003 — Distinguish termination from truncation.** On true core
  completion, use `phi_after = 0` regardless of final occupation and retain
  the core-derived base reward. Completion takes precedence if it coincides
  with the cycle cap. At external truncation, keep the live potential of the
  actual cutoff observation, including any normal wrap and arrivals, without
  advancing to find another learner decision. The base reward is zero there.
  Preserve the ending flags and final observation so the existing
  Stable-Baselines3 (SB3) collector bootstraps once from that observation on
  truncation and does not bootstrap on termination. The environment does not
  add a value estimate. An automatic reset must not substitute its opening
  observation or potential for the cutoff state.
- **CON-001 — Keep shaping local to training.** With shaping disabled,
  preserve existing reward values, flags, observations, masks, info, seeded
  trajectories and random-number consumption. Enabling shaping changes
  only the Gym step reward for a fixed seed and order sequence. Keep the
  structural environment terminal-only, with no changes to core, inference,
  serving, evaluation, inspection or persisted artifacts in this increment.

## 4. Interfaces & Data Contracts

Add a keyword-only `objective_control_gamma: float | None = None` option to
`MaskedScenarioEnv`. `None` disables shaping; a finite numeric value in
`[0, 1]` enables it, including `0`. Reject booleans, strings, non-finite values
and out-of-range values at construction. An enabled caller must pass the same
`gamma` to SB3-Contrib `MaskablePPO`; do not introduce a separate discount
default. Keep the existing Gym reset and step tuples and float reward type.
The shaping weight is fixed at 1 when enabled. The `gamma` option is the PPO
discount, not a tuning knob for shaping strength. Increment 17 adds a tunable
weight, with zero selecting the terminal-only baseline. There is no new CLI
flag, campaign setting, checkpoint field or `info` field in this increment.

## 5. Acceptance Criteria

- **AC-001:** Both learner seats produce opposite potentials for the same
  board. Cover empty and occupied objectives, stacked units, zero-point and
  colocated objectives, and an objective-free task. Show that live occupation
  determines potential when the score tracker still reflects an earlier phase.
- **AC-002:** A controlled rollout verifies gains, losses and unchanged
  control on a hold, plus a last-order step whose resolved combat and opponent
  play affect the returned potential. Opening play contributes no reward.
  An invalid order followed by a valid retry matches a run with no invalid
  attempt, and an explicit or automatic reset starts with its own potential.
- **AC-003:** True win/loss/draw transitions use `-phi_before` for shaping and
  keep their respective base reward. A completion on the cap is terminal.
  For a genuine cutoff, use a second-seat learner and a reinforcement arrival
  during the final wrap that changes objective control. Verify that shaping
  uses the nonzero post-arrival potential and that SB3 bootstraps from that
  same cutoff observation through vectorized auto-reset, not the pre-wrap
  board, a later learner decision, or the reset observation.
- **AC-004:** For `T` accepted orders, the discounted sum of shaping terms
  equals `-Phi(s_0) + gamma**T * Phi(s_T)` within floating-point tolerance,
  using zero for `Phi(s_T)` only at true termination. Verify this for both a
  completed and a truncated episode. Validate the opt-in inputs and compare
  omitted and explicitly disabled shaping against the terminal-only baseline.

## 6. Test Automation Strategy

Use focused pytest cases with controlled core scenarios for arithmetic and
phase timing, plus seeded `MaskedScenarioEnv` rollouts for reward-only parity.
Use the pinned SB3 stack to verify that vectorized truncation retains the final
observation even when the reset observation differs, and that `MaskablePPO`
adds `gamma * V(final_observation)` once at cutoff and never at core completion.

## 7. Rationale & Context

The discounted differences telescope at true completion to a constant given
the starting state. This provides intermediate feedback without adding a
second objective to the discounted episode return. At an external cutoff the
remainder is retained. Bootstrapping cancels it exactly if the value used is
the corresponding shaped continuation value `V(s) - Phi(s)`. The actual
cutoff observation can precede the next learner decision, so exact
cancellation is not guaranteed by the learned critic's estimate. Keep the
existing cutoff bootstrap without advancing the game or adding an environment
correction. With `gamma < 1`, unchanged control gives `(gamma - 1) * Phi`;
a hold is not a special case.

## 8. Dependencies & External Integrations

Reuse the scenario decision binding, live occupation observation and native
Gymnasium/SB3-Contrib masking path. Increment 15 supplies the prior strength
evidence. No new dependency or external service is required.

## 9. Examples & Edge Cases

Crossroads has three objectives. Wehrmacht's potential is `1` when Airborne
occupies none and `1/3` when Airborne occupies one. For Wehrmacht at
`gamma = 0.99`:

| Transition | `phi_before` | `phi_after` | Shaping term |
| --- | ---: | ---: | ---: |
| Airborne gains its first objective | `1` | `1/3` | `-0.67` |
| Airborne loses its only objective | `1/3` | `1` | `0.656666…` |
| Hold with no change in control | `1/3` | `1/3` | `-0.003333…` |
| Core ends with a Wehrmacht win | `1/3` | `0` | `-1/3` (plus base `+1`) |
| External cap with no change in control | `1/3` | `1/3` | `-0.003333…` (base `0`, bootstrap separately) |

## 10. Validation Criteria

Pass AC-001–AC-004 and `./server-side-checks.sh`. Retain the test commands
and results as completion evidence, then update Schedule 3, `PPO.md` and
`PPO-EXPLAINER.md`. Reward correctness is the completion gate; playing
strength is evaluated in increment 18.

## 11. Related Specifications / Further Reading

- [Schedule 3: Crossroads playing strength](crossroads-strength-schedule.md#16--objective-control-reward-shaping)
- [08: Scenario environment, policy and terminal-only baseline](08-crossroads-environment-policy-contract.md)
- [15: Stochastic scripted curriculum evaluation](15-evaluate-stochastic-scripted-curriculum.md)
- [Core objective scorer](../../battle_hexes_core/src/battle_hexes_core/scoring/objective_scorer.py)

## Open Questions

No questions.
