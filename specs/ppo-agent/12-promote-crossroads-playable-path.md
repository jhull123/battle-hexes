---
title: "PPO Agent 12: Promote Crossroads Through the Playable Path"
date_created: 2026-12-17
tags: [design, ppo, crossroads, api, web, serving]
---

# Introduction

Make the evaluated Crossroads policy selectable in the browser. Reuse 07's
versioned HTTP commands, persistence and animation with 10's frozen
Crossroads game and snapshot adapter.

## 1. Purpose & Scope

Support **Trained Crossroads PPO** only on **Crossroads on D-Day**
(`d_day_crossroads`, version `"1"`) as Player 2 / Wehrmacht (core seat `1`).
Player 1 / Airborne (core seat `0`) can use any supported non-PPO player type.
Airborne opens every
cycle. The 18×18 scenario has three objectives and an eight-turn core limit.
Ordinary Crossroads matchups remain available. Delete the experimental 9×9 PPO
prototype entirely. Do not investigate, migrate, resume, replay or provide
fallback behavior for its old saved games or receipts.

Training, checkpoint reselection, strength improvements, more PPO matchups,
scenario changes, and a new game service or browser flow are outside scope.

## 2. Definitions

- **PPO:** Proximal Policy Optimization; this policy uses `MaskablePPO`.
- **Live PPO order:** One pending Wehrmacht unit's destination, resolved by
  core before the next decision. Its current hex is a hold and spends the order.
- **Pending IDs:** Permanent Wehrmacht unit IDs with an available PPO order.
  Airborne uses ordinary movement points and does not have pending orders.
- **Frozen selection:** The 2,048-order checkpoint chosen in 09; the campaign's
  `freeze.json` identifies the manifest, archive and policy tensors by SHA-256.
- **Cutoff:** An external evaluation stop while core remains `in_progress`.
  A playable game ends only when core reports `completed`.

## 3. Requirements, Constraints & Guidelines

- **REQ-001 — Selection and compatibility.** Advertise `ppo-crossroads-frozen`
  as **Trained Crossroads PPO** through the existing player catalog. Show it
  only in Crossroads Player 2. Every existing non-PPO player type offered by
  the API is eligible for Player 1, including Scripted. Apply the same
  scenario and seat rules in the picker and server-side game creation.
  Delete the experimental 9×9 playable prototype,
  including its public player type, game-creation path, live-order integration,
  serving artifact and prototype-specific tests. Do not investigate, migrate,
  resume or add fallback behavior for old 9×9 saves or receipts. Crossroads
  save/resume behavior remains in scope.
- **REQ-002 — Serve the evaluated artifact.** Package the existing
  `freeze.json`, `selected/manifest.json` and `selected/checkpoint.zip` with the
  API; use that bundle by default in the deployed image and for supported
  local development. Use 10's `CrossroadsArtifact` checks: freeze, manifest
  and archive identity, CPU runtime compatibility, exact normalized core
  scenario provenance, seat, horizon, ordered slots, exact spaces and loaded
  policy tensor digest. Validate before accepting a new PPO game, bind the
  archive digest at creation, and validate against that digest on resume.
  No training during build, startup or play; no repackaging, manifest edits,
  client-selected files or fallback weights. Ordinary games must work when
  the Crossroads artifact is absent or incompatible.
- **REQ-003 — Reuse live execution.** Compose 10's `CrossroadsGame`,
  `CrossroadsSnapshots`, and shared decision/live-turn operations through the
  existing API agent integration and `/ppo/order` adapter. Each PPO command
  resolves at most one deterministic masked order against the current
  resolved board. The last order closes movement, runs applicable combat
  once, and hands off through core if active. An active empty PPO movement
  phase closes through the same command without a prediction or a fabricated
  order. Wrong actor/phase, terminal calls and illegal predictions fail before
  mutation or a game RNG draw. Preserve core's scoring, defensive fire,
  retreat and reinforcement schedule, including the arrival attempt before
  Airborne moves on turn 3 and retries if blocked.
- **REQ-004 — Preserve ordinary movement for non-PPO players.** Airborne uses
  the existing adjacent-click interaction. Each legal click sends one `/move`
  and immediately resolves the step through core, including defensive fire.
  A unit can continue with another adjacent click when its remaining movement
  points and core rules allow it. There is no separate route submission, hold
  command, or Airborne order limit. Validate a Crossroads `/move` against the
  resolved board as one legal adjacent step by one Airborne unit; reject
  nonadjacent, unaffordable, enemy, or multi-unit changes. A step does not
  advance the phase unless core ends the game. Keep explicit `/end-movement`,
  `/combat`, and `/end-turn`, and reject board rewrites during phase
  transitions and ordinary commands during Wehrmacht's turn. For automated
  Airborne, use the selected player's ordinary batch movement and core
  phase transitions. Commit its batch and movement closure together so a
  reload cannot replan the same phase. `/movement` is for automated Airborne;
  `/move` is for Human Airborne. Other non-PPO matchups retain their existing
  behavior.
- **REQ-005 — Persist one continuation.** Keep the version-1 `ppo_state`
  extension. Save the resolved core state, checkpoint identity, PPO pending
  IDs and one shared random-number generator (RNG) state used
  by both sides' fire and combat. Commit that state and the command receipt
  together under the existing expected-version and idempotency protocol.
  Hydrate through the agent integration from authoritative scenario, seats
  and extension data; loading never advances play or loads model weights.
  Invalid saves and missing or changed game-bound artifacts fail clearly.
  An exact retry returns its recorded response; a stale new request cannot
  resolve another order. Preserve ordinary snapshot and command behavior.
- **REQ-006 — Resume and finish in the browser.** Construct the PPO controller
  from the authoritative player type at its seat. Reuse the per-order
  animation and event display; apply the returned board, fire/retreat,
  combat and reinforcement updates before requesting the next order. Resume
  the same game from `GET`, with Airborne's remaining movement points and
  Wehrmacht's pending orders restored. Start the active automated player
  on load and after each handoff. Stop issuing commands when core completes.
  Use the existing game-over
  display and scoreboard to show the core outcome, reason and objective
  scores for both sides, including on a completed-game reload.
- **CON-001 — Verify the release runtime.** The recorded x86_64 CPU runtime
  reports PyTorch `2.5.1+cpu`; the deployed `linux/arm64` CPU runtime reports
  `2.5.1`. If needed, allow only this exact build pair for this verified
  Crossroads serving bundle on the ARM64 CPU target, with all other existing
  checks intact. Keep exact version behavior for 09/10 replays.
  Before enabling the ARM64 configuration, verify actual tensor identity
  and deterministic decision/ending parity with x86_64 on the bounded 10
  fixtures. Report any divergence as a release blocker.
- **CON-002 — Ownership.** Core owns rules, scoring and completion; the RL
  package owns artifact validation and prediction; the API agent integration
  owns composition, command policy and snapshot adaptation. Routes and
  schemas adapt commands and already-computed results. Do not fork live
  gameplay or put PPO-specific logic in generic persistence.

## 4. Interfaces & Data Contracts

| Interface | Contract |
| --- | --- |
| `GET /player-types`, `POST /games` | Use the existing catalog and creation flow. PPO creation accepts `d_day_crossroads` with any catalogued non-PPO player in `playerTypes[0]` and `ppo-crossroads-frozen` in `playerTypes[1]`. Unsupported combinations return a clear `422`; unavailable serving artifact returns `503 ppoArtifactUnavailable`. |
| `POST /games/{id}/ppo/order` | No client action. Use `Idempotency-Key` and `Expected-Game-Version`. Return `gameVersion`, `game`, `ppoTurn`, `plan`, `defensiveFireEvents` and `combatEvents`. `plan` is `null` only for a successful empty-phase advance; apply events and state even without a path to animate. A rejected PPO turn or prediction returns `409` without committing. |
| `POST /games/{id}/move` | Standard sparse board and version/idempotency headers. For Human Airborne, exactly one friendly unit must change to a legal adjacent hex. Return the resolved board, step plan, and defensive-fire events. A rejected step does not commit. |
| `POST /games/{id}/movement` | Automated Airborne generates its normal batch plans. Return the resolved board, plans, defensive-fire events and the resulting phase after closing movement in the same command. A retry replays the receipt; a new command cannot regenerate a closed phase. |
| Game projection | Creation, `GET /games/{id}` and game-bearing command responses use the actual `scenarioVersion` and ordered `playerTypeIds`. `ppoTurn.{pendingUnitIds,checkpointDigest,contract}` describes PPO; its pending list is empty outside PPO movement. The Crossroads PPO projection includes each unit's authoritative `movementPointsRemaining` and has no human pending IDs. The existing `scores` map and `gameStatus` carry the authoritative outcome. |
| Saved state and errors | Retain `contract`, `checkpoint_digest`, `checkpoint_path`, `pending_unit_ids`, and `rng_state` under `ppo_state`. New browser saves store only PPO pending IDs, empty outside PPO movement or at completion. Older browser saves with valid Airborne pending IDs ignore that ledger on restore and retain the resolved board, remaining points and RNG. Reject malformed or stray extensions. Missing, corrupt or replaced bound artifacts use `409 ppoSavedCheckpointUnavailable` on saved-game reads and new commands. |
| Policy | Use 08's `battle-hexes-unit-destination-live-v2`, all thirteen arrays, stable Wehrmacht slots (including two reserves), and the `bool[1620]` legal-action mask. `action = slot * 324 + row * 18 + column`; active `remaining_cycles = 9 - turn_number`. No policy inputs or outputs are added to HTTP. |

## 5. Acceptance Criteria

- **AC-001 — Selectable matchup:** The title screen and API accept each
  existing non-PPO type as Airborne versus PPO Wehrmacht, including Human
  and Scripted. Airborne acts first. The browser and API exclude swapped
  seats, both sides PPO, PPO on other scenarios, and
  9×9 PPO games. The 9×9 prototype, its serving artifact and its player-type
  registration are removed; no old 9×9 save or receipt compatibility test is
  required. Ordinary Crossroads and another ordinary batch-player game still
  work.
- **AC-002 — Frozen serving:** The deployed image and supported local runtime
  load the same 09 archive and policy tensors. Compare the serving manifest,
  archive and loaded policy tensor SHA-256 digests to the values recorded in
  the [09c benchmark evidence](evidence/09c-crossroads-benchmark.md), not just
  to the serving bundle's own `freeze.json`. This is a release check; the
  reusable loader need not pin historical digests. A substituted checkpoint,
  mismatched runtime, or scenario edit that preserves spaces is rejected.
  Compare release-target predictions on the 10 parity fixtures against the
  recorded x86_64 runtime; log actual identities and show the policy tensors
  and bundle files remain unchanged after play. An unavailable artifact
  produces the documented error without affecting ordinary play.
- **AC-003 — Commands and durable continuation:** Exercise a mid-Airborne
  reload after a resolved order and a mid-Wehrmacht reload with a spent hold
  and another order pending. Compare resumed and uninterrupted branches for
  next order, RNG continuation, events, scores and ending. Cover exact
  receipt replay, stale version, invalid input/prediction, post-fire state,
  once-per-side combat, an empty PPO phase and early core completion. After
  an Airborne step and reload, the same unit can take a second legal step if
  it has points left. Verify an illegal step cannot take effect and that
  Airborne stays in movement until explicitly ending it or core ends the game.
- **AC-004 — Browser completion:** In a browser using the deployed release
  backend and its configured durable repository, select the matchup, play
  alternating turns and reload during play. Show two consecutive clicks moving
  the same Airborne unit through two separately resolved `/move` commands.
  Show defensive fire stopping a unit on its first step and verify that the
  PPO side cannot order a spent unit again. Demonstrate pending PPO resume
  from a fresh browser session (a separate game may be used for this check).
  Run Scripted Airborne versus PPO Wehrmacht through automatic handoffs,
  reload mid-game, and verify neither side repeats or skips a turn before
  the final result.
  Show live movement, defensive fire/retreat when emitted, and turn-3
  reinforcements. Complete at least one game at the eight-turn limit; record
  the objective scores, core reason and winner or draw and verify the same
  result is shown after reload. A CLI run, mock backend, 9×9 game or cutoff
  does not satisfy this gate.
- **AC-005 — Supported deployment limits:** Run the release image under the
  deployed task's CPU and memory limits. Record startup/load time, peak
  memory, PPO order response times (first and subsequent) and whether the
  snapshots and receipts fit the configured durable store through a completed
  Crossroads game. Document supported runtime, artifact availability, seat
  and scenario limits and the measured serving results. Link the 09 held-out
  comparison and report its measured weakness; there is no strength threshold.

## 6. Test Automation Strategy

- Extend the existing Python API/codec and JavaScript player/picker tests.
  Use controlled core fixtures for empty turns and invalid commands; use
  the frozen bundle for a representative complete HTTP game and a
  detached resume through the normal command service.
- Remove prototype-only 9×9 serving, command, persistence and web tests with
  the 9×9 runtime. Do not add characterization, migration or fallback tests
  for old 9×9 saves or receipts. Preserve coverage for ordinary games and the
  Crossroads save/resume contract.
- Reuse the nine 10 seed/controller pairs on the pinned reference and
  release runtimes. Compare the actual observations, masks, chosen actions,
  events, scores and endings, excluding platform metadata from trace equality.
  Keep the full 09 campaign out of the gate.
- Run `./server-side-checks.sh`, `npm run test-and-build` in `battle-hexes-web`,
  and the ARM64 image smoke check with the Crossroads selection. Use
  `./cloudformation-checks.sh` if a measured need requires changes to the
  CloudFormation template. Record the durable browser run separately.

## 7. Rationale & Context

The integration risk is at the handoff: the deployed API and browser currently
assume the first-seat 9×9 player, whereas 10 has already verified the opposite
seat and the exact Crossroads policy in ordinary core play. Reusing the command
and snapshot path preserves one-order retries and resume. Verifying the actual
serving image and a completed browser game closes gaps that local parity alone
cannot cover.

## 8. Dependencies & External Integrations

- **DAT-001:** [09 frozen campaign bundle](../../battle_agent_rl/campaigns/ppo/09-crossroads)
  and the core-loaded Crossroads v1 definition.
- **PLT-001:** Existing pinned CPU inference stack and ARM64 API image; the
  existing x86_64 CPU runtime is the reference.
- **INF-001:** Existing versioned API command service, version-1 codec,
  deployed durable DynamoDB repository and backend-connected web client.
  The current deployment allocation is 256 CPU units and 512 MiB.

## 9. Examples & Edge Cases

- The Feldwache holds. Its position and movement points stay unchanged; the
  next `GET` must omit it from pending IDs and resume with the remaining
  Wehrmacht orders only.
- A resumed active Wehrmacht movement phase has no pending orders.
  `/ppo/order` returns `plan: null` with the new authoritative phase or
  terminal state; the browser applies it without animating an invented move.
- A checkpoint replacement after game creation does not migrate that
  game. `GET` and new commands report the unavailable game-bound checkpoint;
  a replay of an existing receipt still returns the original response.

## 10. Validation Criteria

Record commands, revisions and image identity, runtime versions, manifest,
checkpoint and tensor digests, parity results, resource measurements, and the
browser game IDs with versions at reload and at completion. Include evidence
of the UI scores and the matching core status. Mark 12 complete only after
AC-001–AC-005 pass and the evidence is verified; then update the active
schedule, `PPO.md`, `PPO-EXPLAINER.md` and the serving instructions.

## 11. Related Specifications / Further Reading

- [Active schedule: increment 12](playable-player-schedule.md#12--promote-crossroads-through-the-playable-path)
- [07 live-order API and browser path](07-trained-9x9-human-visible-slice.md)
- [07 serving image and artifact](07-bundled-serving-artifact.md)
- [API game-agent integration boundary](spec-architecture-game-agent-integration-boundary.md)
- [08 Crossroads decision contract](08-crossroads-environment-policy-contract.md)
- [09 held-out benchmark results](evidence/09c-crossroads-benchmark.md)
- [10 frozen parity and snapshot contract](10-frozen-policy-crossroads-inference-parity.md)

## Open Questions

No questions.
