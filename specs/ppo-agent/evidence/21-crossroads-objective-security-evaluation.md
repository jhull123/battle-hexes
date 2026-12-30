# 21 — Crossroads objective-security reward shaping

**Primary verdict: security shaping supported.** Security weight `0.5`
scored **+0.09375 match points per game** over terminal-only training
(paired 95% interval **[+0.05729, +0.13021]**). The shaped policies won
19 of 192 held-out games; the terminal-only policies won 1 of 192. Most
of the gain came from model seed `9023`. Both arms still trailed scripted
Wehrmacht. The 09c serving checkpoint remains in place.

## Training, selection and held-out results

The run followed the [predeclared protocol](../21-evaluate-objective-security-reward-shaping.md)
on `d_day_crossroads` version `1`, scenario SHA-256
`325d4c799884b1b15251b2ea167a32868e82d5d2627dd7d08fb5793b0b5bfe68`.
All six runs collected 8,192 legal orders and one format-2 reward row per
order. Initial tensor digests matched within each seed pair. The four
post-update checkpoints per run had changed weights, reloaded successfully,
and passed the all-arm preflight before any validation game. All 576
validation games completed. Each of the six freezes binds the complete
validation matrix and ranking; held-out and replay preflight recomputed the
ranking and verified the winner.

All 512 held-out games completed against `scripted-live` Airborne at
epsilon `0`: 507 by objective control and five by unit elimination. There
were no cutoffs, missing matchups or opening mismatches.

| Wehrmacht policy | Selected order | Validation match points / 24 | Held-out W/L/D | Mean final margin |
| --- | ---: | ---: | ---: | ---: |
| Terminal-only 9022 | 4,096 | 0 | 0/64/0 | −2.500 |
| Terminal-only 9023 | 2,048 | 4 | 1/63/0 | −2.000 |
| Terminal-only 9024 | 8,192 | 1 | 0/64/0 | −1.312 |
| Security 0.5, 9022 | 6,144 | 1 | 2/62/0 | −1.125 |
| Security 0.5, 9023 | 4,096 | 9 | 17/47/0 | −0.875 |
| Security 0.5, 9024 | 8,192 | 0 | 0/64/0 | −2.562 |
| Frozen 09c PPO | 2,048 | — | 0/64/0 | −2.875 |
| Scripted Wehrmacht | — | — | 25/39/0 | −0.250 |

The primary bootstrap endpoint sums were `[22, 50]`, with denominator `384`.
The seed-level match-point effects were `+0.03125`, `+0.25000` and `0` for
9022, 9023 and 9024. The interval measures game-seed variation for these
trained policies; it does not estimate variation over new training runs.
Descriptively, the shaped arm improved final objective margin by **0.417**
points per game [paired 95% interval +0.229, +0.604], but scored
**−0.292** match points per game relative to scripted Wehrmacht.
Seed 9024's shaped policy had a worse final margin than its terminal-only
partner despite the tied match result across the two policies (zero wins
or draws for either).

Everyone reached the start of cycle 3 with all objectives credited to
Wehrmacht. At the start of cycle 8 the shaped arm averaged `0.753` credited
objectives (190 games), versus `0.557` for terminal-only (192 games).
Those averages are conditional on reaching the cycle. The report keeps
terminal samples separate; the match-point comparison uses all 64 blocks.

## Tactical review

All nine audit pairs include both policies' full opening and first-response
phases in `held-out/tactical-review.json`. In all three audited blocks, each
policy repeated its own opening. Both arms held with the Crossroads Feldwache;
the two infantry orders differed in every matched pair. For example, at
model seed 9022, terminal-only moved B toward `(5, 8)` and A to `(3, 16)`,
while security shaping moved B to `(6, 1)` and held A at `(3, 15)`. No opening
Wehrmacht phase changed objective occupation or involved fire or combat.

For each policy, the table shows the first cycle that started with Airborne
occupying an objective, the occupied coordinates, and counts of moving
orders and holds throughout that Wehrmacht phase. All 18 responses occurred.

| Game seed | Model seed | Terminal-only: cycle; occupation; moves/holds | Security 0.5: cycle; occupation; moves/holds |
| --- | --- | --- | --- |
| 390000 | 9022 | 4; `(6, 9)`; 1/3 | 4; `(6, 9)`; 0/4 |
| 390000 | 9023 | 4; `(6, 9)`; 0/4 | 5; `(2, 3)`, `(6, 9)`; 1/2 |
| 390000 | 9024 | 4; `(6, 9)`; 0/4 | 4; `(6, 9)`; 0/3 |
| 390001 | 9022 | 4; `(2, 3)`; 1/4 | 4; `(2, 3)`; 0/5 |
| 390001 | 9023 | 5; `(2, 3)`; 0/4 | 4; `(2, 3)`; 2/3 |
| 390001 | 9024 | 4; `(2, 3)`; 0/5 | 4; `(2, 3)`; 0/5 |
| 390002 | 9022 | 4; `(2, 3)`; 1/4 | 4; `(2, 3)`; 0/5 |
| 390002 | 9023 | 5; `(2, 3)`; 1/3 | 4; `(2, 3)`; 2/3 |
| 390002 | 9024 | 4; `(2, 3)`; 0/5 | 4; `(2, 3)`; 0/5 |

None of the 18 response phases changed objective occupation or drew defensive
fire during Wehrmacht movement. In seed 390002, model seed 9023,
terminal-only moved the StuG to `(4, 15)` and it retreated two hexes in
combat. The shaped policy's earlier response on that seed instead moved the
StuG to `(7, 9)` and the MG to `(4, 14)`, without combat that turn. These
examples show different timing and positioning, without establishing why
the match outcomes changed.

## Verification and reproduction

The official plan bound clean commit `28cd7913270d6a5a78fc15f50391ac92a204b7b2`
and the pinned x86_64 CPU runtime before training. It ran on Linux
`7.0.0-48-generic` (glibc 2.43), Intel Core i5-1230U, Python 3.12.16, PyTorch
`2.5.1+cpu`, NumPy 2.5.4, Gymnasium 1.2.3 and Stable-Baselines3/SB3-Contrib
2.8.0. Torch used deterministic operations and one intra-op and one
inter-op thread. The [PPO guide](../../../battle_agent_rl/PPO.md#evaluate-objective-security-shaping-increment-21)
gives the executed stages: `train`, `validate`, `held-out`,
`held-out --replay-audit`, and `report`. The exact command arguments and
resolved runtime are in the retained records.

The [records archive](../../../battle_agent_rl/campaigns/ppo/21-crossroads-objective-security/records.tar.gz)
includes plans, raw scenario data, training reset and reward rows, candidate
manifests, validation games and rankings, freezes, held-out rows, paired
inputs and reports, the 24 full audit traces, and their tactical review.
The [six selected checkpoint archives](../../../battle_agent_rl/campaigns/ppo/21-crossroads-objective-security/runs)
are retained alongside it. A fresh process reproduced all 24 audit games
using the retained bundle without unselected checkpoint archives and
regenerated the readable report byte-for-byte.

From the repository root, activate the pinned Python runtime above and run:

```sh
(
    set -eu
    repo="$PWD"
    bundle="$repo/battle_agent_rl/campaigns/ppo/21-crossroads-objective-security"
    scratch="$(mktemp -d "${TMPDIR:-/tmp}/crossroads-21-replay.XXXXXX")" || exit 1
    source_dir="$scratch/source"
    run="$scratch/run"
    mkdir "$run"
    tar -xzf "$bundle/records.tar.gz" -C "$run"
    cp -R "$bundle/runs/." "$run/runs/"
    git worktree add --detach "$source_dir" 28cd7913270d6a5a78fc15f50391ac92a204b7b2
    trap 'git -C "$repo" worktree remove "$source_dir"' EXIT
    cd "$source_dir"
    export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src"
    export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
    comparison() {
        python -m battle_agent_rl.experiments.ppo.security_comparison \
            "$@" --run-dir "$run"
    }
    comparison held-out --replay-audit
    comparison report > "$scratch/regenerated.txt"
    cmp "$run/held-out/report.txt" "$scratch/regenerated.txt"
)
```

Server-side checks passed (235 core, 508 agent and 326 API tests;
11 DynamoDB integration skips), plus inspection smokes and lint. The
bounded workflow rejected both a malformed late-arm candidate and a valid
candidate frozen in place of the recomputed winner before playing any
affected evaluation games. Historical 09c, 15 and 18 audits replayed
exactly (36, 24 and 33 games, respectively).
