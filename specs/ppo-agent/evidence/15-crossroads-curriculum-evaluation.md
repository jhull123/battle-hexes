# 15 — Crossroads stochastic scripted curriculum

This experiment follows the
[predeclared increment 15 protocol](../15-evaluate-stochastic-scripted-curriculum.md).
Every strength comparison uses scripted-live Airborne at epsilon zero and
the same 64 fresh held-out game seeds. Match points and objective scores
are from Wehrmacht's perspective.

**Primary result: inconclusive.** Decay scored **+0.021 match points per
game** relative to fixed epsilon (paired 95% interval **[−0.0208, +0.0625]**).
The unscaled bootstrap endpoints were `−8` and `24` with denominator
`384`. Effects varied by model seed. Both arms scored above the 09c
checkpoint on this split but remained below scripted Wehrmacht.

## Training

Each run collected 8,192 legal learner orders in 64 rollouts and took 1,280
optimizer steps. Every run produced four distinct post-update policy tensor
digests, all different from the initial digest. The initial digests matched
within each model-seed pair. The final episode in each run was partial.

| Arm | Model seed | Resets | Completed W/L/D | Orders in final partial episode |
| --- | ---: | ---: | ---: | ---: |
| Decay | 9009 | 305 | 84/220/0 | 14 |
| Decay | 9010 | 304 | 87/216/0 | 1 |
| Decay | 9011 | 293 | 75/217/0 | 13 |
| Fixed | 9009 | 318 | 58/259/0 | 12 |
| Fixed | 9010 | 311 | 50/260/0 | 17 |
| Fixed | 9011 | 328 | 66/261/0 | 18 |

The decay arm spent 12,247 orders at epsilon zero, winning 5 of 467
completed games at that setting. Its highest epsilon bucket `(0.75, 1]`
accounted for 3,123 orders and 93 wins in 95 completed games. The fixed arm
spent all 24,576 orders at epsilon `0.25`. The full report breaks the
exposure and outcomes down by realized epsilon and model seed. These
training outcomes mix different opponent strengths; the strength verdict
uses the held-out games.

## Validation and held-out games

All 576 validation games completed. Validation chose a checkpoint for each
run against epsilon-zero Airborne; all six selections and the two comparator
identities were fixed before the first held-out reset. All 512 held-out
games completed under core rules (509 by objective control and 3 by unit
elimination) with no missing cells, cutoffs, or Airborne opening mismatches.

| Wehrmacht policy | Selected step | Validation match points / 24 | Held-out W/L/D | Held-out mean final objective margin |
| --- | ---: | ---: | ---: | ---: |
| Decay 9009 | 8,192 | 5 | 10/54/0 | −1.188 |
| Decay 9010 | 2,048 | 0 | 1/63/0 | −2.344 |
| Decay 9011 | 2,048 | 0 | 0/64/0 | −2.781 |
| Fixed 9009 | 2,048 | 0 | 1/63/0 | −2.188 |
| Fixed 9010 | 8,192 | 0 | 0/64/0 | −2.312 |
| Fixed 9011 | 8,192 | 2 | 6/58/0 | −1.500 |
| Frozen 09c PPO | 2,048 | — | 0/64/0 | −2.844 |
| Scripted Wehrmacht | — | — | 27/37/0 | −0.094 |

| Paired comparison | Match points per game [95% interval] | Final objective margin [95% interval] |
| --- | ---: | ---: |
| Decay − fixed | **+0.021 [−0.021, +0.0625]** | −0.104 [−0.302, +0.094] |
| Decay − 09c PPO | +0.057 [+0.026, +0.089] | +0.740 [+0.542, +0.938] |
| Fixed − 09c PPO | +0.036 [+0.016, +0.0625] | +0.844 [+0.635, +1.031] |
| Decay − scripted Wehrmacht | −0.365 [−0.495, −0.240] | −2.010 [−2.417, −1.615] |
| Fixed − scripted Wehrmacht | −0.385 [−0.516, −0.260] | −1.906 [−2.292, −1.542] |

Only decay minus fixed match points is the primary contrast. By model seed
(`9009`, `9010`, `9011`), its point estimates were `+0.141`, `+0.016`, and
`−0.094`. The intervals account for paired game-seed variation for these
three trained pairs; they do not estimate variation over new training runs.

All eight policies had three Wehrmacht-credited objectives at the start of
cycle 3. By cycle 8, the decay and fixed arms averaged 0.48 and 0.52
Wehrmacht-credited objectives, respectively (192 games per arm). Scripted
Wehrmacht averaged 1.51 in the 61 games that reached that sample. The full
report separates these cycle-start samples from final occupation. The
late-game control gap and the mixed per-seed effects do not support
preferring one training schedule, or promoting either arm on this evidence.

## Replay and artifact verification

A fresh process reproduced all 24 frozen audit games on seeds
`250000`–`250002`: live masks, orders, fire and combat, arrivals, scores,
endings, and objective-control samples. The 09c serving bundle matched its
published identity throughout. The comparison report regenerated
byte-for-byte from the retained rows.

## Runtime and reproduction

The recorded source revision is `955de9c31abd6bdd41a90811e6e106437735bd49`
with the increment 15 changes in the working tree. The runs used an Intel
Core i5-1230U on Linux `7.0.0-48-generic` x86_64 (glibc 2.43), Python 3.12.16,
PyTorch `2.5.1+cpu`, NumPy 2.5.4, Gymnasium 1.2.3, and Stable-Baselines3 and
SB3-Contrib 2.8.0. Torch used deterministic operations and one intra-op and
one inter-op thread. The machine records include the exact commands, dependency
inventory, Torch build, raw and normalized scenario, and artifact digests.

Use the [increment 15 commands](../../../battle_agent_rl/PPO.md#crossroads-curriculum-comparison-increment-15-complete)
to repeat training and evaluation into a fresh directory. To replay the exact
retained checkpoints and regenerate the report without training, activate the
same pinned runtime and run the following from the repository root:

```sh
export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src"
export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
bundle="$PWD/battle_agent_rl/campaigns/ppo/15-crossroads-curriculum"
run="$(mktemp -d "${TMPDIR:-/tmp}/crossroads-15-replay.XXXXXX")" || exit 1
tar -xzf "$bundle/records.tar.gz" -C "$run"
cp -R "$bundle/runs/." "$run/runs/"
comparison() {
    python -m battle_agent_rl.experiments.ppo.curriculum_comparison \
        "$@" --run-dir "$run"
}
comparison held-out --replay-audit
comparison report > "$run/held-out/regenerated.txt"
cmp "$run/held-out/report.txt" "$run/held-out/regenerated.txt"
```

[`records.tar.gz`](../../../battle_agent_rl/campaigns/ppo/15-crossroads-curriculum/records.tar.gz)
contains experiment and campaign plans, training and
validation rows, rankings, freeze files, candidate and selected manifests,
held-out game rows, the comparison and its per-seed inputs, and the 24-game
audit. The [six selected checkpoint ZIPs](../../../battle_agent_rl/campaigns/ppo/15-crossroads-curriculum/runs)
are stored separately. The extracted bundle reproduced the audit and report
without the unselected ZIPs. Replay also loads the unchanged 09c serving
checkpoint from its checked-in location.

The full server-side checks passed: 212 core, 417 reinforcement-learning
and 326 API tests (11 skipped), plus inspection smokes, Flake8, Ruff and
Pylint's module-size check. The historical 09c audit replay still matched all
36 retained games.
