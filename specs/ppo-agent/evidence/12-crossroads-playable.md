# Increment 12 — Crossroads playable verification

Implementation verified against the working tree based on `52e369d`, using
the unchanged 09 Crossroads bundle. This record distinguishes local acceptance
from verification on the hosted release deployment.

The original browser run below used one Airborne order per unit. The revised
REQ-004 restores per-click movement. The current
[browser regression](../../../battle-hexes-web/e2e/crossroads-movement.test.js)
was verified in Chrome against the local API: consecutive clicks resolved
separate Airborne steps, the first step into defensive fire stopped further
movement, and Wehrmacht's orders used distinct units.

After expanding Airborne eligibility, the
[automated browser regression](../../../battle-hexes-web/e2e/crossroads-scripted.test.js)
created Scripted Airborne vs. PPO Wehrmacht against the local API, reloaded
after Airborne's turn-two movement committed but before the page received
the response, and observed uninterrupted command versions and one Airborne
movement batch per turn. Scripted won 3–0 by objective control on turn 8;
the browser result matched the API. The same verification run exercised
Human vs. PPO and a Human vs. Random Crossroads move.

## Matchup and checkpoint

- `d_day_crossroads` version `"1"`, Human Airborne first and PPO Wehrmacht
  second. The old 9×9 scenario, implementation, artifacts and selection were
  removed. Ordinary Crossroads and ordinary batch-player games remain covered.
- The pinned x86_64 CPU runtime (Python 3.12.16, PyTorch `2.5.1+cpu`,
  NumPy 2.5.4, Gymnasium 1.2.3, SB3 and SB3-Contrib 2.8.0) passed all nine
  increment 10 fixtures: 303 PPO decisions, with identical policy inputs,
  masks, actions, events, scores and endings. The archive, manifest and
  loaded policy tensors matched the evaluated 09 checkpoint:

  | Identity | SHA-256 |
  | --- | --- |
  | Manifest | `0f2e26682bf1884df42629316ed398b0536e513254b5d3bddd790af99ed46b2c` |
  | Checkpoint | `fa482b0596643f139e11d8c9e34d8b6fb6c1b1cbed649b6158359a1788ef4159` |
  | Loaded policy tensors | `3b3437e82e88d66466b6f274dde9ab4372130448056bcd15f2dd3b318e2be24f` |

  The [09 held-out benchmarks](09c-crossroads-benchmark.md) measured a
  deficit of 0.406 match points per game against the scripted Wehrmacht
  baseline when each faced scripted Airborne (paired 95% interval
  −0.531 to −0.281). Browser integration makes no new strength claim.

## Local API and browser

The compiled web client ran against Uvicorn with a disk-backed DynamoDB Local
3.3.2 repository. Chromium selected the matchup through the title screen and
played game `561e9223-4aae-4c65-86d1-0ccd6f731960`.

1. Airborne Inf. A moved from `(12, 11)` to `(8, 10)` in one five-step order.
   A fresh browser loaded version 2 and the spent unit was absent from
   `humanPendingUnitIds`.
2. At version 5, Wehrmacht had ordered B / Inf. Zug and left A / Inf. Zug
   and Crossroads Feldwache pending. After interrupting the browser before
   the next order committed, a fresh browser continued through versions 6
   and 7. DynamoDB receipts show those two units acting exactly once, then
   Player 1 active on turn 2.
3. At version 8, Feldwache's defensive fire forced Airborne Inf. A back
   from `(7, 9)` to `(8, 9)`. The API and browser game log exposed the retreat.
   Both German reserves arrived at `(0, 16)` on turn 3.
4. The browser finished at version 55, turn 8, reason `objective_control`.
   The dialog and scoreboard matched the core result on completion and after
   reload: Wehrmacht won 3–0 by objective control. The final DynamoDB snapshot
    estimated 12,192 bytes; the largest of the game's 55 committed receipts
    estimated 13,090 bytes using the repository's encoded-item sizer.
5. A separate local deployment of the ARM64 release image
   (`sha256:122cc7b9054d909235dd003a0bd0094a0f2d0abe2904e2265c26571b590c0058`)
   read the same durable snapshot under the 256 CPU unit / 512 MiB task
   limits. The full GET response matched the x86_64 server, including the
   checkpoint digest and version-55 result.

The public command tests verify exact receipt replay, stale-version rejection,
an empty Wehrmacht movement phase, artifact availability errors, and explicit
Airborne movement closure after the last order. Detached local continuation
tests compare resumed and uninterrupted state, including after a Wehrmacht
hold or an Airborne order that used the game random-number generator.

## ARM64 image smoke

The ARM64 release image also passed all nine increment 10 parity fixtures.
`crossroads_parity --serving --reference` compared the full trace against
the pinned x86_64 run: all 303 observations, masks and actions matched, as
did the resolved events, scores and endings. The bundle files and loaded
policy tensor digests remained unchanged.

`./battle_hexes_api/image-smoke.sh battle-hexes-api:crossroads-12-release`
passed under ARM64 emulation with 256 CPU units and 512 MiB. It compared the
image's manifest, archive and loaded tensor digests with 09c and verified a
complete HTTP game: `c5a03771-3d54-40d8-b4fe-5fd2ef5c17f8`, version 53,
36 PPO orders and a 3–0 Wehrmacht win on turn 8. Ordinary game creation,
movement and reload also succeeded. The image uses Python 3.12.3 and the
pinned ARM64 CPU build of PyTorch `2.5.1`.

| Measurement | Emulated ARM64 |
| --- | ---: |
| Time to HTTP health | 57 s |
| Cold PPO creation, including model load | 230.483 s |
| First PPO order after creation | 3.800 s |
| Later PPO orders, median / maximum | 5.617 s / 9.914 s |
| Steady container memory | 435.5 MiB |
| Peak cgroup memory | 496,693,248 bytes (473.7 MiB) |

The timing values include QEMU emulation and the CPU quota. They do not
measure native hosted latency.

## Reproduce

- Run `./server-side-checks.sh` with the pinned x86_64 dependencies and
  `DYNAMODB_TEST_ENDPOINT_URL` pointing at DynamoDB Local to include the
  durable integration tests. The local run passed 212 core, 317 agent and 312
  API tests (including 11 DynamoDB integration tests), plus Flake8, Ruff and
  Pylint. `npm run test-and-build` in `battle-hexes-web` passed 241 tests,
  lint and build.
- Follow the [API serving instructions](../../../battle_hexes_api/README.md#serve-crossroads-ppo)
  and [ARM64 image and parity commands](../../../battle_hexes_api/README.md#arm64-deployment-image).
- For the browser run, start the HTTP build of the web client, select
  **Crossroads on D-Day → Trained Crossroads PPO**, and use the game URL
  to reload. Airborne can hold the remaining units through **End Movement**.

## Hosted Dev browser verification (AC-004)

On 2026-12-18, six Chromium checks passed against the hosted web and durable
API deployed from `750f34f644fdb48bbecf06754d2bdbff2ec87a09`
([web deployment](https://github.com/jhull123/battle-hexes/actions/runs/50382115715),
[API deployment](https://github.com/jhull123/battle-hexes/actions/runs/50382062914)).

- **Human Airborne vs. PPO Wehrmacht:** Five successive clicks sent five
  separate single-step movement commands for Airborne Inf. A. Defensive fire
  on the first step of turn 2 stopped further movement. Wehrmacht used a
  different unit for each order.
- **Fresh-session PPO resume:** With the first PPO response withheld after
  commit, a new Chromium context loaded the identical version-9 snapshot.
  B / Inf. Zug was already spent. Only A / Inf. Zug and Crossroads Feldwache
  acted at versions 10 and 11, then control returned to Airborne.
- **Scripted Airborne vs. PPO Wehrmacht:** Reloaded after the turn-2 Scripted
  movement batch committed at version 7 but before the browser received the
  response. Versions remained contiguous, with one Scripted movement batch
  per turn and no duplicated or skipped handoffs. StuG. III Zug A and MG
  Trupp A arrived on turn 3. Scripted Airborne won 3–0 by objective control
  at the turn-8 limit (version 50). The browser dialog matched the API before
  and after terminal reload, and the final API snapshot was unchanged.
- **Regression checks:** Ordinary Human vs. Random Crossroads movement passed.
  Scripted movement also recovered from a forced stale-version response
  without submitting a second batch.

Run the four committed checks from `battle-hexes-web` with
`BATTLE_HEXES_E2E_LIVE_URL=https://dev.battlehexes.com npx playwright test crossroads --workers=1`.
Two supplemental checks adapted those regressions for a fresh Chromium
context during PPO movement and a terminal reload. This hosted run did not
rerun offline parity, remeasure container limits, or assess policy strength.
