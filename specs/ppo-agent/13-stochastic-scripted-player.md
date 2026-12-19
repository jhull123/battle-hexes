---
title: "PPO Agent 13: Stochastic Scripted Player"
date_created: 2026-12-19
tags: [design, ppo, crossroads, scripted-player]
---

# Introduction

Add configurable movement randomness to the existing `ScriptedPlayer` so a
later Crossroads training curriculum can vary how often its opponent follows
the objective script. The Crossroads benchmark's selected policy lost all
64 held-out games against scripted Airborne; this increment provides the
opponent behavior needed to test a curriculum.

## 1. Purpose & Scope

Extend ordinary batch movement and live single-order movement. Preserve
existing callers at the default setting. Epsilon scheduling, training and
evaluation changes, and checkpoint selection belong to increments 14 and 15.
No new player type, API or browser option, command-line flag, or save format
is needed.

## 2. Definitions

- **Epsilon (`epsilon`):** The probability of using the random destination
  branch for an eligible unit order. It is not the probability of moving or
  choosing a destination different from the scripted one.
- **Hold:** Choose the unit's current hex.
- **Batch movement:** Build plans in the player's existing unit order, using
  projected occupancy from earlier plans in the same batch.
- **Live order:** Choose one pending unit's destination on the resolved board;
  the turn driver applies the order and consumes the pending unit ID.
- **RNG:** Random-number generator. **PPO:** Proximal Policy Optimization.

## 3. Requirements, Constraints & Guidelines

- **REQ-001 — Configuration.** Accept a keyword-only `epsilon` with default
  `0.0`. Accept finite `int` or `float` values in `[0, 1]`, excluding booleans.
  Reject wrong types, non-finite values and out-of-range values with
  `ValueError` at construction; do not coerce strings or clamp values.
- **REQ-002 — Selection.** For each eligible order, use the scripted choice
  at `epsilon = 0`, the random choice at `epsilon = 1`, and otherwise take the
  random branch exactly when `movement_rng.random() < epsilon`. Skip the branch
  draw at both endpoints. Eligibility means a deployed, living friendly unit
  with a positive base movement allowance that the existing path selects for
  an order. Objective assignment is not a prerequisite for random movement.
  At positive epsilon, both entry points can sample even on a board with no
  objectives: batch movement still considers its mobile units, and live
  movement still considers the supplied pending unit. The scripted branch
  holds without a target. At zero epsilon, an objective-free board still
  produces no batch plans and a live hold, with no movement RNG draws.
  An immobile unit stays put without a draw. An eligible unit with no reachable
  destination beyond its starting hex holds.
- **REQ-003 — Legal destinations.** Sample uniformly from the distinct hexes
  reachable under core's rules on the decision board with the unit's remaining
  movement points. Include the current hex exactly once and order candidates by
  `(row, column)` before indexing with `movement_rng.randrange`. The scripted
  destination remains eligible for sampling. On the scripted branch keep the
  existing objective heuristic and tie-breaking; a missing target means hold.
- **REQ-004 — Shared logic and execution.** Reuse one destination selector
  for both entry points and reuse the existing objective heuristic. Batch
  movement keeps its sorted unit order and `MovementProjection`; convert
  non-holds to core paths and project only those plans. A batch hold emits no
  plan. Live movement returns the destination for the supplied unit, including
  an explicit hold, and recomputes legal choices after each prior order has
  resolved. Keep live validation, phase preparation and pending-ID consumption
  in the existing workflow; hold, retreat and elimination do not refund an
  order. Empty turns issue no orders and consume no movement draws.
- **REQ-005 — Assignments and RNG isolation.** Keep the opening sampler,
  objective assignments, overflow preparation and reinforcement callback
  behavior unchanged. Sampling a destination does not directly reassign a
  unit; later phases may see a different board and make their usual assignment
  decisions. Use a dedicated movement RNG per player, separate from the
  opening sampler, other players' streams and core fire/combat RNG. At zero
  epsilon, do not create or advance a default movement RNG or consume any
  supplied movement RNG. Changing epsilon may change which game events occur,
  but sampling itself never spends an opening or core draw.
- **CON-001 — Compatibility.** Keep active environment/controller settings,
  masked action and observation contracts, core rules, terminal rewards,
  architecture, frozen inference and historical benchmark replay unchanged.
  Existing API-created and restored scripted players stay at zero epsilon.

## 4. Interfaces & Data Contracts

| Interface | Contract |
| --- | --- |
| `ScriptedPlayer(name, factions=None, board=None, *, opening_sampler=None, epsilon=0.0, movement_rng=None)` | `movement_rng` accepts a dedicated `random.Random` supplied by the caller for seeded runs; the player uses it for the lifetime of the instance. If omitted, create a private generator lazily for stochastic movement. Callers must provide a separate instance per seat and a fresh seeded instance for a replay. Opening settings and the opening seed continue through `opening_sampler`. |
| `movement() -> list[UnitMovementPlan]` | Return the existing batch plan representation. Earlier non-hold plans affect later reachability through the projection; planning does not mutate the live board or resolve fire. |
| `live_destination(unit) -> tuple[int, int]` | Return `(row, column)` on the current resolved board. Keep rejecting undeployed, eliminated or foreign units before drawing. The live driver selects the pending unit, validates the destination and resolves it before asking for the next order. |

## 5. Acceptance Criteria

- **AC-001:** Construction accepts `0`, an intermediate value and `1`.
  It rejects booleans, strings, `None`, NaN, infinities and values outside
  the interval.
- **AC-002:** On the same seeded fixtures, omitted and explicit zero epsilon
  match pre-change batch plans, live destinations and objective assignments,
  with no added RNG calls. At one, every eligible order samples a legal
  destination and the scripted branch is never used.
- **AC-003:** A controlled RNG exercises both branches at intermediate
  epsilon, including equality at the threshold. Candidate coverage includes
  hold and the scripted destination and excludes unreachable hexes. Test both
  movement entry points, immobile units, hold-only occupancy, and an eligible
  unit with no assigned objective. On a board with no objectives, verify both
  entry points can select a non-hold at positive epsilon with a controlled
  draw and retain their existing no-plan or hold behavior at zero epsilon.
- **AC-004:** Batch coverage shows a later legal choice depends on projected
  occupancy. Live coverage shows a later choice depends on the board after
  defensive fire resolves the first order and that consumed holds cannot be
  chosen again. Blocked reinforcements cannot order or be assigned early;
  successful arrivals receive the existing assignments and can sample on
  their first eligible order.
- **AC-005:** Fresh games with identical initial state, configuration, runtime
  and per-stream seeds reproduce assignments, selected orders, core events and
  ending. On a fixed board, selecting a destination leaves the core RNG state
  unchanged; with the same opening seed, changing epsilon leaves initial
  assignments unchanged.

## 6. Test Automation Strategy

Add focused Python unit tests under `battle_agent_rl/tests/scripted` using
small boards and controlled draws; avoid statistical thresholds. Exercise a
stochastically configured player through the existing live controller and core
order flow in `battle_agent_rl/tests/ppo`. In the test, replace the
`scripted_player_factory` used by `scenario_environment` with one that builds
the seeded stochastic player. Do not add an environment setting or a public
factory override for this test. Use a bounded seeded scenario replay and retain the zero-epsilon benchmark regressions. Run `./server-side-checks.sh` for core, agent and API regressions.

## 7. Rationale & Context

The existing script already chooses objectives and prioritizes units. Randomize
only the destination so epsilon has the same meaning across batch and live
movement. At one, the player still uses scripted unit order and callbacks;
it is not the separate random player. Stable candidate order and independent
RNG streams let tests reproduce choices without perturbing unrelated draws.

## 8. Dependencies & External Integrations

Depends on 09a's live scripted controller, 12's supported playable path and
core movement reachability/path calculation. Uses Python's standard RNG.
No external service, training runtime or deployment change is required.

## 9. Examples & Edge Cases

With epsilon `0.25`, a branch draw of `0.24` samples; a draw of `0.25` follows
the script. If the legal destinations are `(2, 0)` (the start), `(2, 1)`
(the scripted choice) and `(3, 0)`, each is selected with probability `1/3`
conditional on taking the random branch. A sampled hold emits no batch plan
but consumes a live order once resolved. A unit with zero base movement does
not draw; a mobile unit pinned at its starting hex can only hold.

## 10. Validation Criteria

Demonstrate AC-001 through AC-005 with passing tests and full server-side
checks. Record the seeded replay settings and result with the implementation
evidence. After verification, update the strength schedule, `PPO.md` and
`PPO-EXPLAINER.md` to reflect delivery. A measured strength gain is not part of
this increment's completion gate.

## 11. Related Specifications / Further Reading

- [Crossroads playing-strength schedule](crossroads-strength-schedule.md)
- [09a live benchmark evidence](evidence/09a-live-benchmark-controllers.md)
- [09c Crossroads benchmark results](evidence/09c-crossroads-benchmark.md)
- [12 playable Crossroads path](12-promote-crossroads-playable-path.md)

## Open Questions

No questions.
