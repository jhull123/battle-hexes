# 18 — Crossroads objective-control reward shaping

**Primary verdict: inconclusive.** Weight `0.5` scored **−0.0208 match
points per game** relative to terminal-only training (paired 95% interval
**[−0.0573, +0.0156]**). Both shaping weights improved final objective
margin descriptively, but neither established better game outcomes. The
09c serving checkpoint is unchanged.

The run followed the [predeclared protocol](../18-evaluate-objective-control-reward-shaping.md).
All strength comparisons use deterministic masked play, fresh held-out
games and live scripted Airborne at epsilon `0`. Outcomes and margins are
from Wehrmacht's perspective.

## Training, validation and held-out results

All nine runs collected exactly 8,192 legal orders and logged 8,192 reward
rows each. Each run completed 64 rollouts and 1,280 optimizer steps and
produced four distinct post-update checkpoints with tensor digests different
from the initial policy. Initial tensor digests matched across the three
weights for each model seed. All candidates passed the reward, discount and
reset-provenance checks before their run's validation games.

All 864 validation games completed. The nine selected checkpoints were
frozen before the first held-out game. All 704 held-out games completed,
699 by objective control and five by unit elimination. There were no
cutoffs, missing cells or opening mismatches.

| Wehrmacht policy | Selected step | Validation match points / 24 | Held-out W/L/D | Mean final margin |
| --- | ---: | ---: | ---: | ---: |
| Terminal-only 9012 | 6,144 | 2 | 9/55/0 | −1.281 |
| Terminal-only 9013 | 8,192 | 1 | 2/62/0 | −2.156 |
| Terminal-only 9014 | 2,048 | 0 | 0/64/0 | −2.531 |
| Half-weight 9012 | 8,192 | 2 | 4/60/0 | −1.375 |
| Half-weight 9013 | 8,192 | 0 | 1/63/0 | −1.750 |
| Half-weight 9014 | 8,192 | 1 | 2/62/0 | −2.062 |
| Unit-weight 9012 | 2,048 | 1 | 1/63/0 | −2.062 |
| Unit-weight 9013 | 8,192 | 5 | 12/52/0 | −1.031 |
| Unit-weight 9014 | 4,096 | 2 | 1/63/0 | −1.969 |
| Frozen 09c PPO | 2,048 | — | 0/64/0 | −3.000 |
| Scripted Wehrmacht | — | — | 24/40/0 | −0.406 |

| Paired contrast | Match points per game [95% interval] | Final objective margin [95% interval] |
| --- | ---: | ---: |
| Half-weight − terminal-only | **−0.0208 [−0.0573, +0.0156]** | +0.260 [+0.125, +0.406] |
| Unit-weight − terminal-only | +0.0156 [−0.0313, +0.0677] | +0.302 [+0.083, +0.531] |

Terminal-only won 11 of 192 games, half-weight won 7, and unit-weight
won 14. The primary comparison's exact bootstrap endpoint sums were
`−22` and `6`, with denominator `384`. Half-weight's effects at model
seeds `9012`, `9013`, and `9014` were `−0.0781`, `−0.0156`, and `+0.0313`
match points per game. The intervals measure paired game-seed variation
for these trained policies. All three arms scored above 09c and below
scripted Wehrmacht on the same seeds; those comparisons are descriptive.

### Objective control over time

Every game reached cycle 3 with all three objectives credited to
Wehrmacht. At the start of cycle 8, terminal-only averaged `0.521` credited
objectives (192 games), half-weight `0.665` (191), unit-weight `0.703` (192),
09c PPO `0` (64), and scripted Wehrmacht `1.350` (60). These averages are
conditional on reaching the cycle; late-cycle rows may compare different
subsets of games. The reports include contributing counts and Airborne
occupation rates for each objective by cycle. Terminal samples are reported
separately, and the paired match-point verdict uses all 64 seed blocks.

The higher margins are useful for diagnosing where shaping affects play.
They do not justify replacing terminal-only as the default for the next
comparison or promoting a checkpoint. Later objective-security work still
needs a held-out game-outcome comparison.

## Verification and reproduction

The official plan bound clean source commit
`a70158d001b38b64dbbb0257e662ae17cdc0ea1c` and its runtime before training.
The run used Python 3.12.16, PyTorch `2.5.1+cpu`, NumPy 2.5.4, Gymnasium
1.2.3, and Stable-Baselines3/SB3-Contrib 2.8.0 on an Intel Core i5-1230U
running Linux `7.0.0-48-generic` x86_64 (glibc 2.43). Torch used deterministic
operations and one intra-op and one inter-op thread. Training, validation,
held-out play and replay verified the stored binding before playing.

Use the [documented increment 18 commands](../../../battle_agent_rl/PPO.md#evaluate-objective-control-shaping-increment-18)
from the bound source to repeat training and evaluation. The records contain
the exact executed stage commands, resolved dependency inventory and Torch
build, scenario snapshot and digest, plans, reset and reward rows, validation
games and rankings, freeze files, candidate manifests, held-out rows, and
machine-readable and readable reports with the bootstrap inputs.

The [records archive](../../../battle_agent_rl/campaigns/ppo/18-crossroads-objective-control/records.tar.gz)
and [nine selected checkpoint ZIPs](../../../battle_agent_rl/campaigns/ppo/18-crossroads-objective-control/runs)
are retained separately. A fresh process reproduced all 33 audit games
from this bundle without the unselected ZIPs. The readable report
regenerated byte-for-byte, and the 09c freeze, manifest and archive
checksums matched before and after the experiment.

From the repository root, activate the bound Python environment (its exact
dependency inventory is in the archive's `plan.json` under `runtime`).
Then extract and replay with a clean checkout at the recorded commit:

```sh
(
    set -eu
    repo="$PWD"
    bundle="$repo/battle_agent_rl/campaigns/ppo/18-crossroads-objective-control"
    scratch="$(mktemp -d "${TMPDIR:-/tmp}/crossroads-18-replay.XXXXXX")" || exit 1
    source_dir="$scratch/source"
    run="$scratch/run"
    mkdir "$run"
    tar -xzf "$bundle/records.tar.gz" -C "$run"
    cp -R "$bundle/runs/." "$run/runs/"
    git worktree add --detach "$source_dir" a70158d001b38b64dbbb0257e662ae17cdc0ea1c
    trap 'git -C "$repo" worktree remove "$source_dir"' EXIT
    cd "$source_dir"
    export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src"
    export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
    comparison() {
        python -m battle_agent_rl.experiments.ppo.shaping_comparison \
            "$@" --run-dir "$run"
    }
    comparison held-out --replay-audit
    comparison report > "$scratch/regenerated.txt"
    cmp "$run/held-out/report.txt" "$scratch/regenerated.txt"
)
```

Server-side checks passed: 214 core, 473 agent and 326 API tests (11
integration skips), inspection smokes, Flake8, Ruff and Pylint. Historical
replays matched all 36 09c audit games and all 24 increment 15 audit games.
