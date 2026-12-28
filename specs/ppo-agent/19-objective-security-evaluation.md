---
title: "PPO Agent 19: Objective-security evaluation"
date_created: 2026-12-28
tags: [design, ppo, crossroads, evaluation]
---

# Introduction

Two Crossroads positions can grant Wehrmacht the same three objective points
while leaving it very different chances of keeping two. Define a deterministic
board diagnostic that distinguishes those positions before the score changes.

## 1. Purpose & Scope

Implement a read-only objective-security evaluator for Proximal Policy
Optimization (PPO). Estimate the learner's ability to retain or recover
objective credit through the remaining scenario horizon. Use Crossroads as the
reference scenario and derive roles, objectives and horizon from the binding.
This increment adds no reward, observation, action, policy, scenario or game-rule
changes. Increment 20 owns reward integration; increment 21 measures strength.

## 2. Definitions

- **Credit:** The configured scoring side receives a point when it occupies
  the objective; the other side receives the point otherwise, including on
  empty hexes. In Crossroads these roles are Airborne and Wehrmacht, respectively.
- **Garrison:** Units physically on an objective. An undeployed unit is never
  a garrison, even when its entry hex is an objective.
- **Contact:** A neighboring hex from which a unit can contribute to combat
  against a hostile garrison. Contact is not entry or a predicted combat win.
- **Round:** A core turn number shared by both seats. A seat whose phase has
  passed gets its next movement phase in the following round.

## 3. Requirements, Constraints & Guidelines

### REQ-001 — Project reach with round-specific occupancy

- Use live occupancy and the core seat order. Enumerate each side's remaining
  movement phases through the inclusive scenario turn limit. Use the active
  side's remaining movement points only for units with an unspent order;
  a spent unit can stay in place and contribute to combat but cannot move
  again that phase. All later phases use the unit's normal allowance.
- For each unit, start at its live hex, or at its projected entry hex in its
  first eligible round (REQ-002). Build reachable hexes one phase at a time.
  From every reachable origin, allow holding and expand using core's movement
  costs, neighbors, entry and stacking checks, and stop on enemy adjacency
  (including at the origin). Carry the set of reachable endpoints to the next
  phase. An expensive step must fit within one phase's budget; total movement
  points across phases do not make it legal.
- Keep all other on-board units in their current places for each projection.
  From the start of their projected arrival round, keep eligible reserves at
  their entry hexes in every movement projection. Count them for stacking,
  hostile occupancy and enemy adjacency. Exclude the unit being projected from
  its original or entry hex's occupancy so it is counted only at the position
  being tested. Discard a carried endpoint if new arrivals make holding it
  illegal due to hostility or stacking. Projected occupancy does not change
  live credit or garrison strength.
- Do not roll defensive fire, move blockers or simulate combat. A unit already
  garrisoning an objective remains committed there for this evaluation and
  supplies no mobile support to another objective.

### REQ-002 — Estimate arrivals and local support

- For an unentered group, project its earliest attempt at
  `max(arrival_turn, current_round + 1)`. Exclude it if the attempt is beyond
  the turn limit or if the whole group cannot fit at entry under core's
  deployment checks (bounds, hostility and group stacking) against live
  occupants and groups already accepted for projected entry. Check groups in
  attempt-round order and core deployment order within a round. Do not
  speculate about clearing an entry. An entered group contributes only
  surviving on-board units via REQ-001.
- For each non-garrison unit and objective, compute its best support across
  feasible phases and endpoints:

  | Objective from the unit's side | Eligible endpoint | Strength |
  | --- | --- | --- |
  | No hostile garrison; scoring side | Objective hex | Unit defense |
  | No hostile garrison; other side | Objective hex or contact | Unit defense |
  | Hostile garrison | Contact only | Unit attack |

  When the scoring side approaches a hostile garrison, use the earliest later
  own movement phase in which it can legally step from contact into the
  objective as the effective phase. The unit must be able to hold the contact
  hex until that phase under REQ-001. Check the step using that round's
  projected occupancy and the unit's normal allowance, removing only the
  target's live hostile garrison for this check. Core requires adjacency,
  no remaining enemy adjacent to the contact hex, legal entry under hostility
  and stacking checks, and sufficient movement points. If no later phase
  qualifies, the contact contributes zero. Apply this hypothetical clearance
  only to the follow-up check. The other side can recover credit by dislodging
  the garrison without entering the hex, so its contact phase is also its
  effective phase.
- At each qualifying endpoint, let `d` be the effective round minus the current
  round, and `c` the minimum movement cost **in the phase reaching that
  endpoint** (zero for holding). Discount strength by
  `1 / (1 + d + c / max(1, normal_move))`. Use the minimum cost over all
  eligible origins in that phase. Multiply an unentered unit's contribution
  by `0.5` to represent its conditional arrival. Use zero if no candidate
  qualifies. Future combat, departures and arrivals do not change live credit.

### REQ-003 — Score each objective and allocate support for a majority

- Let `C` be live learner credit (`0` or `1`). For each side, start local
  strength with the sum of garrison defense multiplied by `1 + max(0, -shift)`,
  where `shift` is the objective terrain's core combat odds shift (zero if
  absent). Add at most one non-garrison support contribution per side.
  Given learner strength `F` and opponent strength `E`, use
  `security = (C + F) / (1 + F + E)`. All strengths use nonnegative unit
  factors. The independent per-objective score uses each side's best local
  supporter, or zero when there is none. These scores lie in `[0, 1]` and
  are heuristic values, not calibrated win probabilities.
- For `N > 0` objective entries, choose exactly `K = floor(N / 2) + 1`
  entries and the learner support allocation that maximize their mean
  security. Calculate each score again with its assigned learner supporter
  or zero, using the same garrison strength and local opponent threat.
  Each distinct selected hex gets at most one learner supporter; each learner
  unit can support at most one hex. An objective may be selected without
  support. Duplicate entries at one coordinate represent the same physical
  defense and share its allocation and score; each entry still counts
  toward core's majority.
- The aggregate is the maximizing mean. Break equal totals by ascending
  selected objective indices, then by lexicographic supporter IDs in
  coordinate order (no supporter sorts first). Use core scenario objective
  order from the binding. Local opponent threat is intentionally conservative:
  the same attacker may threaten alternative objectives, so do not interpret
  those local threats as one simultaneous opponent plan.

### CON-001 — Keep evaluation suitable for rollout use

Build reachability once per unit and phase across all objectives; retain only
the minimum cost per endpoint for that phase. Precompute support values before
allocation. For a fixed selected set, solve the support allocation as a
maximum-weight assignment with an optional no-support choice at each hex;
weight a hex by its number of selected entries. Enumerating majority sets is
acceptable for Crossroads (three sets). Do not clone the game, search game
trajectories, consume random numbers or cache mutable state across evaluations.

## 4. Interfaces & Data Contracts

Provide `evaluate_objective_security(binding, pending_ids)` in
`battle_agent_rl.ppo.objective_security`. Accept a `DecisionBinding` at a live
movement boundary and a read-only collection of unit IDs whose order is
unspent for the **current** seat. This includes an empty set for a movement
phase with no available orders. A caller inspecting a post-wrap cutoff supplies
the pending set for the fresh current seat, even if it is the opponent. The
evaluator uses the scenario horizon rather than the cutoff.

Return an immutable result with `aggregate` and ordered `objectives`:
each row contains `coords`, `credited`, `security` (independent local score),
`selected`, `assigned_support_id` and `allocated_security`. Allocation fields
are `None` on unselected rows; selected rows without a
supporter have `assigned_support_id=None` and a computed `allocated_security`.
The aggregate is the mean of the selected `allocated_security` values.
Return an empty tuple and `0.0` for no objectives. On an already completed core
game, use existing final occupancy credit as each score with no projected
support and apply the same majority selection; the result describes objectives,
even if core ended by elimination. Increment 20 will own terminal-potential
handling. Reject a live non-movement phase or objective binding without an
unambiguous scoring side.

## 5. Acceptance Criteria

- **AC-001:** Same-credit Crossroads positions distinguish safe empty hexes
  from threatened ones, and threatened garrisons gain security from stronger
  defensive terrain or reachable friendly support.
- **AC-002:** Enemy-held objectives can have positive recovery security.
  A last-phase contact can help the non-scoring side recover credit, while
  a scoring-side attacker with no follow-up phase cannot get that credit.
  With a later phase available and an otherwise legal, affordable step,
  removing the target garrison permits follow-up entry. Add a second hostile
  stack adjacent to the only reachable contact hex: removing the target
  garrison now leaves the attacker pinned and its recovery contribution is zero.
  Demonstrate cutoff, last-round seat order, spent movement and zero movement.
- **AC-003:** An eligible reserve contributes discounted support at or after
  its projected arrival. Blocked, over-capacity and too-late groups contribute
  zero; eliminated units from previously entered groups are not reintroduced.
  When a friendly reserve fills a currently empty objective entry hex before
  an on-board unit can reach it, projected stacking blocks that unit's entry
  from the arrival round onward; live objective credit is unchanged. Check
  that an enemy arrival also blocks entry to its hex and stops movement out
  of an adjacent hex starting in its arrival round.
- **AC-004:** For competing objectives, independent scores may feature the
  same supporter, but the majority allocation never commits it to two hexes.
  Changing which pair is best changes the selected pair. Check duplicate
  entries, ties, no objectives, completed games and both learner seats.
- **AC-005:** Repeated calls give identical, finite, bounded output. Board
  occupancy, movement resources, fire readiness, scores, status, pending IDs,
  reinforcement state, event logs and random generator states are unchanged.

## 6. Test Automation Strategy

Use focused Python tests against real core boards and bound scenario tasks.
Check expensive steps, enemy adjacency, occupied and full hexes, terrain
defense, arrivals and the end of the horizon. Verify assignment on a small
fixture by comparing against all valid allocations. Use seeded Crossroads
movement states for integration and mutation checks; run
`./server-side-checks.sh`. No model training or browser tests are required.

## 7. Rationale & Context

Increment 18 found better final objective margins for shaped arms without
establishing better match outcomes. The new measure gives an empty but
unthreatened objective full credit for security and discounts threats or
support that arrive later. Fixed unit positions, scheduled additions for
eligible reserves and one mobile supporter per side keep the diagnostic bounded
and inspectable. The estimate omits coordinated attacks, moving blockers,
retreat outcomes and combat odds; it is neither a substitute for core scoring
nor evidence of playing strength.

## 8. Dependencies & External Integrations

Reuse `DecisionBinding`, core live objective occupancy, movement queries,
terrain, reinforcement metadata and existing phase/status accessors. Share
core's read-only deployment eligibility predicate if it needs extraction.
No trainer dependency, service or new package is needed by the evaluator.

## 9. Examples & Edge Cases

- An empty Wehrmacht-credited objective with `F=0, E=0` scores `1.0`.
  An otherwise identical hex with `E=2` scores `1/3`; feasible support worth
  `F=2` raises it to `3/5`, without changing live credit.
- An Airborne-held objective has Wehrmacht credit `C=0`. With `F=2, E=2`
  it scores `2/5` from Wehrmacht's perspective; without a feasible
  counterattack its score is zero.
- If two threatened objectives score `1/3` unsupported and `3/5` with
  the same sole reserve, their allocated mean is `(1/3 + 3/5) / 2`,
  even though both independent scores are `3/5`. A third weaker objective
  need not be selected.

## 10. Validation Criteria

Publish reproducible Crossroads position inputs and per-objective results
under `evidence/19-crossroads-objective-security.md`. Include equal-credit
pairs, assigned supporter IDs, both early and late positions, test results,
and evaluator timings on a seeded set of at least 100 reachable movement
states spanning opening through late game. Warm up before timing and exclude
state creation and output formatting. Report median and 95th percentile wall
time and CPU/runtime; the 95th percentile must be at most 20 ms per call
using the [pinned x86_64 CPU runtime](evidence/18-crossroads-objective-control-evaluation.md#verification-and-reproduction).
Record the sample selection and timing method so the budget can be checked
again. Update the schedule and PPO guides after implementation and verification.

## 11. Related Specifications / Further Reading

- [Schedule 3: Objective-security evaluation](crossroads-strength-schedule.md#19--objective-security-evaluation)
- [08: Scenario environment and policy contract](08-crossroads-environment-policy-contract.md)
- [18: Crossroads objective-control evaluation results](evidence/18-crossroads-objective-control-evaluation.md)

## Open Questions

No questions.
