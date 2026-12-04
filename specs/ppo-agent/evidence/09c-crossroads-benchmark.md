# 09c — D-Day Crossroads PPO benchmark

**Primary result: weakness supported.** With both Wehrmacht policies facing
`scripted-live` Airborne on the same 64 held-out seeds, frozen PPO scored
**−0.500 match points per game** relative to `scripted-live` Wehrmacht
(paired 95% interval **[−0.625, −0.375]**). PPO lost all 64 games; scripted
Wehrmacht won 32 and lost 32. The official run passed the
[increment 09 protocol](../09-crossroads-training-setup.md).

The selected checkpoint is from **2,048 accepted training orders**:
[checkpoint.zip](../../../battle_agent_rl/campaigns/ppo/09-crossroads/selected/checkpoint.zip)
and [manifest.json](../../../battle_agent_rl/campaigns/ppo/09-crossroads/selected/manifest.json).

```text
Checkpoint SHA-256: 68484eab457270f08c36deef991fb410ddfb9d87d4aa60f612505dd900fb3f4c
Manifest SHA-256:   681a92d6145630f5cb7eb298108ee58cddf6cad56c4e24a6d722b6938f66b13a
Policy SHA-256:     3b3437e82e88d66466b6f274dde9ab4372130448056bcd15f2dd3b318e2be24f
Freeze SHA-256:     81ab79429a8d4466c7c9b31c4cdf2a944c86c734ab7b92a07c2b17a08e4f7458
```

## Training and validation

The single official training run collected **8,192/8,192 legal live orders**.
It completed 64 rollouts and 1,280 optimizer steps. Each saved policy differed
from the initial policy; the four saved tensor digests also differed from one
another. There were 269 resets on seeds 20000–20268, alternating random and
`scripted-live` Airborne from the first reset. PPO recorded 134 wins against
random, and 1 win and 133 losses against `scripted-live`. The final random
episode was partial (28 orders); it was excluded from outcome counts.

All **192 validation games** completed: 24 per opponent for each of the four
checkpoints. The table gives totals over each 24-game matchup. Ranking uses
match points against scripted Airborne, then objective margin against that
opponent, then match points against random Airborne, then the earlier step
and finally the candidate path.

| Rank | Snapshot step | Completed rollouts | Optimizer steps | Scripted match points | Scripted objective margin | Random match points |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | **2,048** | 16 | 320 | 0 | −68 | 24 |
| 2 | 4,096 | 32 | 640 | 0 | −68 | 24 |
| 3 | 6,144 | 48 | 960 | 0 | −70 | 24 |
| 4 | 8,192 | 64 | 1,280 | 0 | −72 | 24 |

The earlier-step tie-break selected 2,048 over 4,096. The CLI copied the
selected archive and manifest byte-for-byte and wrote `freeze.json`. The
validation matrix and ranking were independently checked and the frozen files
hashed **before the first held-out reset**.

## Held-out results

All **768** games completed under core rules: 766 by objective control and
2 by unit elimination. There were **0 external cutoffs**, **0 missing
matchups**, and **0 Airborne opening mismatches** across 192 paired seed and
opponent blocks. All win/loss/draw counts and objective scores below are from
the Wehrmacht perspective. Each row represents 64 completed games.

| Airborne | Wehrmacht | W/L/D | Final objective scores (Wehrmacht–Airborne × games) | Mean Wehrmacht / Airborne score | External cutoffs |
| --- | --- | --- | --- | ---: | ---: |
| Random | PPO | 64/0/0 | 3–0 × 64 | 3.000 / 0.000 | 0 |
| Random | Random | 64/0/0 | 3–0 × 64 | 3.000 / 0.000 | 0 |
| Random | Hold | 64/0/0 | 3–0 × 64 | 3.000 / 0.000 | 0 |
| Random | Scripted | 64/0/0 | 2–1 × 1, 3–0 × 63 | 2.984 / 0.016 | 0 |
| Hold | PPO | 64/0/0 | 3–0 × 64 | 3.000 / 0.000 | 0 |
| Hold | Random | 64/0/0 | 3–0 × 64 | 3.000 / 0.000 | 0 |
| Hold | Hold | 64/0/0 | 3–0 × 64 | 3.000 / 0.000 | 0 |
| Hold | Scripted | 64/0/0 | 3–0 × 64 | 3.000 / 0.000 | 0 |
| Scripted | PPO | 0/64/0 | 0–3 × 61, 1–2 × 3 | 0.047 / 2.953 | 0 |
| Scripted | Random | 1/63/0 | 0–3 × 52, 1–2 × 11, 2–1 × 1 | 0.203 / 2.797 | 0 |
| Scripted | Hold | 0/64/0 | 0–3 × 43, 1–2 × 21 | 0.328 / 2.672 | 0 |
| Scripted | Scripted | 32/32/0 | 0–3 × 5, 1–2 × 27, 2–1 × 30, 3–0 × 2 | 1.453 / 1.547 | 0 |

The following are PPO minus the same-seat baseline, paired by game seed with
the Airborne policy fixed (64 pairs per row). Match points are 1/½/0 for a
win/draw/loss; objective margin is Wehrmacht's score minus Airborne's. The
intervals use 10,000 paired seed bootstrap resamples. Only the bold
match-point contrast is primary; all other intervals are descriptive and
unadjusted.

| Airborne | Wehrmacht baseline | Match-point difference [95% interval] | Objective-margin difference [95% interval] |
| --- | --- | ---: | ---: |
| Random | Random | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| Random | Hold | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| Random | Scripted | 0.000 [0.000, 0.000] | +0.031 [0.000, +0.094] |
| Hold | Random | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| Hold | Hold | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| Hold | Scripted | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| Scripted | Random | −0.016 [−0.047, 0.000] | −0.312 [−0.531, −0.094] |
| Scripted | Hold | 0.000 [0.000, 0.000] | −0.562 [−0.812, −0.281] |
| Scripted | Scripted | **−0.500 [−0.625, −0.375]** | −2.812 [−3.125, −2.469] |

Every Wehrmacht policy won all games against random and hold Airborne. Those
matchups were at the win-rate ceiling, so they did not distinguish PPO from
the baselines. Against scripted Airborne, PPO and hold both lost every game,
but hold conceded fewer objectives. The primary result supports weakness for
this checkpoint and matchup; the interval does not estimate variability across
training runs or performance against humans. Held-out results did not affect
checkpoint selection or tuning.

## Reload and audit

A fresh CLI process **reproduced all 36 audit games exactly** (seeds
40000–40002, 12 matchups each). The replay checked order choices and legal
masks, resolved events, scores, and core endings. The reloaded tensor digest
matched the saved candidate and stayed unchanged during evaluation. The
freeze, manifest, and archive matched their pre-held-out digests, and all run
file contents were unchanged after replay. See the
[replay verification](../../../battle_agent_rl/campaigns/ppo/09-crossroads/held-out/replay-verification.json).

For example, in seed 40000 against scripted Airborne, the audit records the
two Wehrmacht reinforcements entering `(0, 16)` at the wrap into turn 3. After
Airborne's turn, the first three Wehrmacht decisions selected action indices
`1380`, `346`, and `66` from masks with 139, 94, and 57 legal actions,
respectively. The full trace records those masks, the orders, and the
intervening core events; the game finished 0–3 at turn 8.

As a separate repeatability check, two 128-order Crossroads smoke runs used
model seed 9063, rollout size 64, minibatch 32, and training seeds starting
at 60000. Each saved at steps 64 and 128 and made 40 optimizer updates. The
action sequences, reset and outcome records, and policy tensors matched
between runs. Within each run the in-memory and reloaded step-128 policy
replayed the same legal masked trace on seed 61000 against hold. These seeds
and artifacts were outside the official campaign.

## Reproduce and inspect

Training, validation, held-out evaluation and audit used a clean checkout of
`bc4533f69710dad8da68539d21de6dd8a61267ac`, the #424 merge. Its history
includes `6317010` (09b workflow), `a82533e` (campaign package move), and
`69a5eb4` (serving-archive symlink guard). The CPU was a 12th Gen Intel
Core i5-1230U on Linux `7.0.0-43-generic` x86_64 (glibc 2.43).
Python 3.12.16, PyTorch 2.5.1+cpu, NumPy 2.5.4, Gymnasium 1.2.3, and
Stable-Baselines3/SB3-Contrib 2.7.0 were used with deterministic Torch CPU
operations and one intra-op and one inter-op thread. Measured stage times:
262.4 s training, 118.0 s validation, 286.1 s held-out, and 17.5 s audit replay
including fresh-process startup.

The [campaign directory](../../../battle_agent_rl/campaigns/ppo/09-crossroads)
retains these records:

- `campaign.json`, `plan.json`, `scenario.json.gz`: pinned configuration, exact
  commands and runtime, raw and normalized scenario data and digests, seeds,
  algorithm settings, and task contract.
- `training.json.gz`, `candidates/*/manifest.json`, `validation/`: actual
  resets, accepted actions, outcomes, tensor and archive identities, per-seed
  validation games and ranking. `repeat-smoke.json.gz` records the separate
  repeatability check.
- `freeze.json`, `selected/`, `held-out/`: immutable selection, reloadable
  artifact, full [machine report](../../../battle_agent_rl/campaigns/ppo/09-crossroads/held-out/report.json),
  per-game rows including opening records, audit traces and replay verification.

Exact official CLI commands from the repository root (the run directory
must be fresh for training):

```sh
source .venv312/bin/activate
export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src"
export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
config=battle_agent_rl/campaigns/ppo/09-crossroads/campaign.json
run=/tmp/opencode/battle-hexes-09c-bc4533f

python -m battle_agent_rl.experiments.ppo.cli train --config "$config" --run-dir "$run"
python -m battle_agent_rl.experiments.ppo.cli validate --config "$config" --run-dir "$run"
python -m battle_agent_rl.experiments.ppo.cli held-out --config "$config" --run-dir "$run"
python -m battle_agent_rl.experiments.ppo.cli held-out --config "$config" --run-dir "$run" --replay-audit
```

To reload the **retained exact artifact** and replay the recorded audit without
training, use a checkout containing the evidence and the same campaign code,
with the environment and `config` above:

```sh
replay="$(mktemp -d /tmp/opencode/crossroads-09c-replay.XXXXXX)"
cp -R "$(dirname "$config")/." "$replay/"
gzip -d "$replay/scenario.json.gz" "$replay/training.json.gz" "$replay/held-out/audit.json.gz"
python -m battle_agent_rl.experiments.ppo.cli held-out --config "$config" --run-dir "$replay" --replay-audit
```

This unpack-and-replay command also reproduced all 36 games using only the
retained bundle, which contains no candidate ZIPs.

`./server-side-checks.sh` passed: 213 core, 383 RL, and 282 API tests
(11 API integration skips), plus lint and legacy smoke checks.
