# 10 — Frozen-policy Crossroads inference parity

**AC-001–AC-004 passed.** The retained 2,048-order Wehrmacht policy played
independent core games with exact evaluator parity on all nine declared
seed/controller pairs. Local save/resume preserved pending orders and the
shared RNG on both sides. This verifies execution of the evaluated policy.

## Identity and runtime

Scenario: `d_day_crossroads`, version `"1"`, eight turns, Airborne first and
PPO in core seat `1`. Its normalized scenario SHA-256 was
`48681dfe50f7cacbd377562ea47c8d099890488fe674dcdf8ae548ba7e938128`.

| Verified identity | SHA-256 before and after replay |
| --- | --- |
| `freeze.json` | `373e5fba0af98fbcd9543989580d9aef305510a239f07faffa008c8466c5e947` |
| `selected/manifest.json` | `0f2e26682bf1884df42629316ed398b0536e513254b5d3bddd790af99ed46b2c` |
| `selected/checkpoint.zip` | `fa482b0596643f139e11d8c9e34d8b6fb6c1b1cbed649b6158359a1788ef4159` |
| Loaded policy tensors in both paths | `3b3437e82e88d66466b6f274dde9ab4372130448056bcd15f2dd3b318e2be24f` |

Replay used Python 3.12.16, PyTorch 2.5.1+cpu, NumPy 2.5.4, Gymnasium
1.2.3 and Stable-Baselines3/SB3-Contrib 2.8.0 on x86_64 Linux
7.0.0-44-generic (glibc 2.43, Intel i5-1230U). Torch deterministic algorithms
were enabled with one intra-op and one inter-op thread. The command emits the
actual runtime and identities.

## AC-001 — Artifact and binding

The local loader pins the 09c freeze hash, checks the manifest and archive
against the frozen selection, and compares loaded policy tensors with the
freeze. It uses the same task-bound interface, masked inference and runtime
checks as evaluation. The local snapshot adapter validates scenario provenance,
including an edit to defensive fire that leaves the decision spaces unchanged.
Tests reject wrong seat, scenario ID/version or horizon, runtime mismatch,
changed freeze or manifest, mismatching tensors, a missing archive, and a
substituted 9×9 checkpoint. A foreign archive must match the selected archive
digest before model loading. Existing 9×9 and ordinary game codec and command
tests passed.

## AC-002 — Nine independent seed pairs

Each pair used fresh players and a fresh game RNG. Random Airborne shared that
RNG with core and sampled the sorted legal choices at each live order. Scripted
Airborne used the original randomized opening and seat-local stream with
balanced probability `0.5`. Hold and PPO made no policy RNG draws.

| Seed | Airborne | PPO orders | Turn | Wehrmacht–Airborne | Core winner | Verdict |
| --- | --- | ---: | ---: | ---: | --- | --- |
| 190000 | random | 36 | 8 | 3–0 | Wehrmacht | Exact |
| 190000 | hold | 36 | 8 | 3–0 | Wehrmacht | Exact |
| 190000 | scripted-live | 29 | 8 | 0–3 | Airborne | Exact |
| 190001 | random | 36 | 8 | 3–0 | Wehrmacht | Exact |
| 190001 | hold | 36 | 8 | 3–0 | Wehrmacht | Exact |
| 190001 | scripted-live | 29 | 8 | 0–3 | Airborne | Exact |
| 190002 | random | 36 | 8 | 3–0 | Wehrmacht | Exact |
| 190002 | hold | 36 | 8 | 3–0 | Wehrmacht | Exact |
| 190002 | scripted-live | 29 | 8 | 0–3 | Airborne | Exact |

All games completed with reason `objective_control`. Across 303 corresponding
PPO decisions, the actual thirteen observation arrays (keys, shapes, dtypes and
values), Boolean masks and chosen actions matched. Ordered plans for both sides,
opening assignments, fire, combat, arrival events, scores and core endings
also matched. The fresh evaluator reproduced the corresponding retained audit
records exactly. No divergence occurred.

## AC-003 and AC-004 — Orders, core phases, and detached resume

- **Explicit console play:** Seed 190000 took one submitted Airborne hold
  (`227`) and stopped at EOF. A second CLI process resumed the snapshot,
  offered only the five remaining Airborne units, and accepted the remaining
  explicit holds through core completion at turn 8, 3–0 to Wehrmacht. The
  terminal save had no pending orders.
- **Detached continuation:** Seed 190000 was saved mid-Wehrmacht with an order
  resolved and others pending, mid-Airborne after a hold with full movement
  still available, and mid-Airborne after defensive fire consumed a draw.
  Each resumed branch matched its uninterrupted run through turn 8: ordered
  plans, subsequent observations, masks and predictions, events and scores,
  RNG state after every order, and final version-1 snapshot. The fire case
  included one applicable Airborne combat at the close of that side's turn.
- **Controlled phases:** Verified the next PPO input after a retreat, blocked
  arrival attempts on turns 3 and 4 followed by placement on turn 5, an empty
  Wehrmacht phase (including reload before closing it), and early Airborne
  completion with no later prediction. Invalid console input and an illegal
  model prediction left the snapshot and RNG unchanged. Resume rejected
  malformed RNG state, bad checkpoint identity and pending lists with a
  wrong owner, duplicate, wrong order, or a unit that had spent movement.
- **Bounded evaluation:** A two-cycle cap returned `cutoff`, core
  `in_progress`, on turn 3 with `remaining_cycles=[6]`. A bound of eight
  preserved core completion and `remaining_cycles=[1]`.

## Reproduce

With the recorded CPU dependencies installed, run from the repository root:

```sh
export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src:$PWD/battle_hexes_api/src"
export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
python -m battle_hexes_api.crossroads_parity --trace /tmp/crossroads-10-trace.json
python -m pytest -q battle_hexes_api/tests/test_crossroads_local.py
./server-side-checks.sh
```

The trace path must be new. The parity command reads the retained bundle in
place. For the two-process console check, use a fresh snapshot path and submit
one order before EOF, then the remaining Airborne hold indices:

```sh
python -m battle_hexes_api.crossroads_local --seed 190000 --save /tmp/crossroads-10-game.json
python -m battle_hexes_api.crossroads_local --resume /tmp/crossroads-10-game.json
```

The hold indices on each Airborne turn in this run are `227`, `547`, `934`,
`1261`, `1584`, and `1915`, in slot order. The full server-side checks passed:
213 core, 384 RL and 310 API tests, with 11 DynamoDB integration skips;
Flake8, Ruff and Pylint also passed.
