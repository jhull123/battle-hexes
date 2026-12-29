---
title: "PPO Agent 19: Objective-security evaluation"
date_created: 2026-12-28
tags: [design, ppo, crossroads, evaluation]
---

# Introduction

In Crossroads, Wehrmacht gets credit for an objective even when it is empty,
as long as Airborne does not occupy it. An empty objective far from Airborne
and one Airborne can reach next turn give Wehrmacht the same point, but they
are not equally secure. The evaluator scores each objective separately.
Initially, aggregate security is the arithmetic mean of those scores.
Keep scoring and aggregation logically separate so future experiments can
change how scores are combined without changing how each objective is scored.
The game's existing rules and terminal rewards give PPO the incentive to
decide which objectives to defend.

## 1. Purpose & Scope

Provide a read-only game metric in `battle_hexes_core.analysis`. Estimate a
player's ability to retain or recover objective credit through the remaining
scenario horizon. Derive roles, objectives, scoring semantics and horizon
from core game state without branching on scenario names, factions, objective
counts or victory thresholds. Support two-seat games with the existing
objective-control rule. Use Crossroads as an example and verification scenario.
Proximal Policy Optimization (PPO) uses the same metric through an adapter.
Other callers can use the scores for logging, replay analysis, or as input to
a prediction model; the scores are not win probabilities. This increment
does not add logging or a prediction model, or change rewards, observations,
actions, policies, scenario rules or victory logic. Increment 20 owns reward
integration; increment 21 measures strength.

## 2. Definitions

- **Credit:** Whether the scenario's objective-control rule credits an
  objective to the perspective player on the live board. Under the supported
  rule, the configured scoring side earns credit by occupation; the other
  side earns credit by denial whenever the scoring side does not occupy the
  objective, including on empty hexes. In Crossroads these roles are Airborne
  and Wehrmacht, respectively.
- **Garrison:** Units physically on an objective. An undeployed unit is never
  a garrison, even when its entry hex is an objective.
- **Contact:** A neighboring hex from which a unit can contribute to combat
  against a hostile garrison. Contact is not entry or a predicted combat win.
- **Round:** A core turn number shared by both seats. A seat whose phase has
  passed gets its next movement phase in the following round.

## 3. Requirements, Constraints & Guidelines

### REQ-001 — Project reach with round-specific occupancy

- Use live occupancy and the core seat order. Enumerate each side's remaining
  movement phases through the inclusive scenario turn limit. Use the current
  seat's remaining movement points only for units the caller marks as
  available to move. Other units on that seat can stay in place and
  contribute to combat but cannot move again that phase. All later phases
  use the unit's normal allowance.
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
- Do not roll defensive fire, move blockers or simulate combat. A unit's
  occupation of one objective does not prevent evaluating its reach to a
  different objective.

### REQ-002 — Estimate arrivals and local support

- For an unentered group, project its earliest attempt at
  `max(arrival_turn, current_round + 1)`. Exclude it if the attempt is beyond
  the turn limit or if the whole group cannot fit at entry under core's
  deployment checks (bounds, hostility and group stacking) against live
  occupants and groups already accepted for projected entry. Check groups in
  attempt-round order and core deployment order within a round. Do not
  speculate about clearing an entry. An entered group contributes only
  surviving on-board units via REQ-001.
- For each objective, compute the best support from each unit not in that
  objective's garrison across feasible phases and endpoints. Use the
  scenario's scoring role to distinguish occupation from denial:

  | Objective from the unit's side | Eligible endpoint | Strength |
  | --- | --- | --- |
  | No hostile garrison; scoring side | Objective hex | Unit defense |
  | No hostile garrison; other side | Objective hex or adjacent hex | Unit defense |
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

### REQ-003 — Score objectives independently, then aggregate

- Let `C` be live credit for the perspective player (`0` or `1`). For each
  side, start local strength with the sum of garrison defense multiplied by
  `1 + max(0, -shift)`, where `shift` is the objective terrain's core combat
  odds shift (zero if absent). Add at most one non-garrison support
  contribution per side.
  Given the perspective player's strength `F` and opponent strength `E`, use
  `security = (C + F) / (1 + F + E)`. All strengths use nonnegative unit
  factors. Each score uses each side's best local supporter, or zero when
  there is none. These scores lie in `[0, 1]` and are heuristic values, not
  calibrated win probabilities.
- Score each objective without allocating units across objectives. The same
  unit can contribute to multiple independent scores for either side; that
  reflects alternative tactical options and does not imply that the unit can
  act in multiple places at once.
- Calculate `aggregate` from the completed per-objective scores. For this
  increment, use the arithmetic mean, with each entry weighted equally.
  Use the scenario's declaration order when it matches the live objective
  entries, otherwise use core board order. Duplicate entries at one
  coordinate have the same score and each counts once in the mean. With no
  objectives, `aggregate` is `0.0`.
- Keep the aggregation calculation separate from per-objective scoring.
  The aggregator takes the individual scores as input and does not change
  them. Implement only the arithmetic mean; do not add configuration or a
  collection of aggregation strategies.

### CON-001 — Keep evaluation suitable for rollout use

Build reachability once per unit and phase across all objectives; retain only
the minimum cost per endpoint for that phase. Reuse those reachability results
when computing local support. Do not clone the game, search game trajectories,
consume random numbers or cache mutable state across evaluations.

## 4. Interfaces & Data Contracts

Provide `evaluate_objective_security(game, perspective, available_unit_ids)`
in `battle_hexes_core.analysis`. Accept a core `Game`, an actual `Player` in
that game, and a read-only collection of unit IDs that are still allowed to
move for the **current** seat. The perspective player can be either seat.
An empty collection means no units in the current seat may move. This input
is separate from movement points: a unit can still have points after its
caller has marked it unavailable. After a cutoff that wraps the round, pass
the fresh current seat's availability, even if it is the opponent. Use the
game's scenario horizon rather than the cutoff.

Keep `battle_agent_rl.ppo.objective_security.evaluate_objective_security(
binding, pending_ids)` as an adapter. Pass the bound game, learner and current
seat's pending IDs to core. Preserve the binding's objective order if it
differs from the game's order. The adapter does not calculate any scores.

Return an immutable result with `aggregate` and ordered `objectives`:
each row contains `coords`, `credited` (live credit for the perspective
player) and `security` (independent local score). The aggregate is computed
from those scores as defined in REQ-003.
Return an empty tuple and `0.0` for no objectives. On an already completed core
game, use existing final objective credit (`0` or `1`) as each score with no
projected support and apply the same aggregation; the result describes objectives,
even if core ended by elimination. Increment 20 will own terminal-potential
handling. Reject a live non-movement phase, an invalid player perspective,
or a game with objectives but without an unambiguous scoring side. A live
game with objectives must have a finite turn limit and a current seat.

## 5. Acceptance Criteria

- **AC-001:** Crossroads positions with identical live objective control
  give different individual security scores for safe and threatened empty
  hexes. Threatened garrisons gain security from stronger defensive terrain
  or reachable friendly support. Check scores from both learner seats,
  including credit by occupation and by denial.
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
- **AC-004:** The aggregate equals the arithmetic mean of all individual
  scores, including ties, duplicate entries and completed games, and is `0.0`
  for no objectives. A supporter that can reach multiple objectives can
  contribute to each local score, even if it starts on another objective.
  Adding an objective without changing terrain, units or the scoring rule
  leaves existing individual scores unchanged.
- **AC-005:** Repeated calls give identical, finite, bounded output. Board
  occupancy, movement resources, fire readiness, scores, status, pending IDs,
  reinforcement state, event logs and random generator states are unchanged.
- **AC-006:** The same evaluator handles a non-Crossroads core game
  with different factions, a different objective count and a different
  turn limit. Change the configured scoring seat in the fixture and verify
  that credit and the occupation/denial support rules follow that setting.
- **AC-007:** Evaluate a core game without importing PPO or constructing
  a binding. Verify that the PPO adapter returns the shared values on live,
  cutoff and completed games and preserves the binding's objective order.

## 6. Test Automation Strategy

Add and update focused Python unit tests for individual scores, arithmetic
mean aggregation, scenario independence and positions with identical objective
control but different security. Keep metric tests in core and test the PPO
adapter separately.
Check expensive steps, enemy adjacency, occupied and full hexes, terrain
defense, arrivals and the end of the horizon. Use seeded Crossroads movement
states for integration and mutation checks; run
`./server-side-checks.sh`. No model training or browser tests are required.

## 7. Rationale & Context

Increment 18 found better final objective margins for shaped arms without
establishing better match outcomes. The new measure gives an empty but
unthreatened objective full credit for security and discounts threats or
support that arrive later. Fixed unit positions, scheduled additions for
eligible reserves and one mobile supporter per side keep the diagnostic bounded
and inspectable. The estimate omits coordinated attacks, moving blockers,
retreat outcomes and combat odds. Core victory rules and terminal rewards
provide the strategic incentive: PPO can learn economy of force, such as
leaving a safe objective lightly defended, without the evaluator prescribing
where to commit units. Higher security alone is not evidence of stronger play.

## 8. Dependencies & External Integrations

Use only the standard library and core game state, objective occupancy,
movement queries, terrain, reinforcement and scenario metadata. The metric
does not run scoring or victory evaluation or depend on `battle_agent_rl`.
Only the PPO adapter uses `DecisionBinding`.

## 9. Examples & Edge Cases

- An empty Wehrmacht-credited objective with `F=0, E=0` scores `1.0`.
  An otherwise identical hex with `E=2` scores `1/3`; feasible support worth
  `F=2` raises it to `3/5`, without changing live credit.
- An Airborne-held objective has Wehrmacht credit `C=0`. With `F=2, E=2`
  it scores `2/5` from Wehrmacht's perspective; without a feasible
  counterattack its score is zero.
- If the same reserve can support either of two objectives, each can score
  `3/5` in its own evaluation. If another objective scores `0`, the aggregate
  is `(3/5 + 3/5 + 0) / 3 = 2/5`. This does not predict the reserve can defend
  both objectives at once.

## 10. Validation Criteria

Publish reproducible Crossroads position inputs and per-objective results
under `evidence/19-crossroads-objective-security.md`. Include equal-credit
pairs, individual scores and their means, both early and late positions,
test results, and evaluator timings on a seeded set of at least 100 reachable
movement states spanning opening through late game. Warm up before timing and
exclude state creation and output formatting. Report median and 95th percentile
wall time and CPU/runtime; the 95th percentile must be at most 20 ms per call
using the [pinned x86_64 CPU runtime](evidence/18-crossroads-objective-control-evaluation.md#verification-and-reproduction).
Record the sample selection and timing method so the budget can be checked
again. Update the schedule and PPO guides after implementation and verification.

## 11. Related Specifications / Further Reading

- [Schedule 3: Objective-security evaluation](crossroads-strength-schedule.md#19--objective-security-evaluation)
- [08: Scenario environment and policy contract](08-crossroads-environment-policy-contract.md)
- [18: Crossroads objective-control evaluation results](evidence/18-crossroads-objective-control-evaluation.md)

## Open Questions

No questions.
