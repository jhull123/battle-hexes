# 09c — D-Day Crossroads PPO benchmark

**Primary result: weakness supported.** With both Wehrmacht policies facing
`scripted-live` Airborne on the same 64 held-out seeds, frozen PPO scored
**−0.406 match points per game** relative to `scripted-live` Wehrmacht
(paired 95% interval **[−0.531, −0.281]**). PPO lost all 64 games; scripted
Wehrmacht won 26 and lost 38. The retained 2.8.0 run passed the
[increment 09 protocol](../09-crossroads-training-setup.md).

The selected checkpoint is from **2,048 accepted training orders**:
[checkpoint.zip](../../../battle_agent_rl/campaigns/ppo/09-crossroads/selected/checkpoint.zip)
and [manifest.json](../../../battle_agent_rl/campaigns/ppo/09-crossroads/selected/manifest.json).

```text
Checkpoint SHA-256: fa482b0596643f139e11d8c9e34d8b6fb6c1b1cbed649b6158359a1788ef4159
Manifest SHA-256:   0f2e26682bf1884df42629316ed398b0536e513254b5d3bddd790af99ed46b2c
Policy SHA-256:     3b3437e82e88d66466b6f274dde9ab4372130448056bcd15f2dd3b318e2be24f
Freeze SHA-256:     373e5fba0af98fbcd9543989580d9aef305510a239f07faffa008c8466c5e947
```

The campaign was retrained under 2.8.0 with the original training and
validation seeds and a fresh held-out split. The selected policy tensor digest
matches the previous selection; the checkpoint archive and manifest digests differ.

## Training and validation

The retained training run collected **8,192/8,192 legal live orders**.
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
validation matrix and ranking were checked by the campaign CLI and the frozen
files hashed **before the first held-out reset**.

## Held-out results

All **768** games on seeds 190000–190063 completed under core rules: 767 by
objective control and 1 by unit elimination. There were **0 external cutoffs**,
**0 missing matchups**, and **0 Airborne opening mismatches** across 192 paired seed and
opponent blocks. All win/loss/draw counts and objective scores below are from
the Wehrmacht perspective. Each row represents 64 completed games.

| Airborne | Wehrmacht | W/L/D | Final objective scores (Wehrmacht–Airborne × games) | Mean Wehrmacht / Airborne score | External cutoffs |
| --- | --- | --- | --- | ---: | ---: |
| Random | PPO | 64/0/0 | 3–0 × 64 | 3.000 / 0.000 | 0 |
| Random | Random | 64/0/0 | 2–1 × 1, 3–0 × 63 | 2.984 / 0.016 | 0 |
| Random | Hold | 64/0/0 | 2–1 × 1, 3–0 × 63 | 2.984 / 0.016 | 0 |
| Random | Scripted | 64/0/0 | 3–0 × 64 | 3.000 / 0.000 | 0 |
| Hold | PPO | 64/0/0 | 3–0 × 64 | 3.000 / 0.000 | 0 |
| Hold | Random | 64/0/0 | 3–0 × 64 | 3.000 / 0.000 | 0 |
| Hold | Hold | 64/0/0 | 3–0 × 64 | 3.000 / 0.000 | 0 |
| Hold | Scripted | 64/0/0 | 3–0 × 64 | 3.000 / 0.000 | 0 |
| Scripted | PPO | 0/64/0 | 0–3 × 61, 1–2 × 3 | 0.047 / 2.953 | 0 |
| Scripted | Random | 0/64/0 | 0–3 × 53, 1–2 × 11 | 0.172 / 2.828 | 0 |
| Scripted | Hold | 0/64/0 | 0–3 × 39, 1–2 × 25 | 0.391 / 2.609 | 0 |
| Scripted | Scripted | 26/38/0 | 0–3 × 2, 1–2 × 36, 2–1 × 24, 3–0 × 2 | 1.406 / 1.594 | 0 |

The following are PPO minus the same-seat baseline, paired by game seed with
the Airborne policy fixed (64 pairs per row). Match points are 1/½/0 for a
win/draw/loss; objective margin is Wehrmacht's score minus Airborne's. The
intervals use 10,000 paired seed bootstrap resamples. Only the bold
match-point contrast is primary; all other intervals are descriptive and
unadjusted.

| Airborne | Wehrmacht baseline | Match-point difference [95% interval] | Objective-margin difference [95% interval] |
| --- | --- | ---: | ---: |
| Random | Random | 0.000 [0.000, 0.000] | +0.031 [0.000, +0.094] |
| Random | Hold | 0.000 [0.000, 0.000] | +0.031 [0.000, +0.094] |
| Random | Scripted | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| Hold | Random | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| Hold | Hold | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| Hold | Scripted | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| Scripted | Random | 0.000 [0.000, 0.000] | −0.250 [−0.469, −0.062] |
| Scripted | Hold | 0.000 [0.000, 0.000] | −0.688 [−0.938, −0.438] |
| Scripted | Scripted | **−0.406 [−0.531, −0.281]** | −2.719 [−3.031, −2.406] |

Every Wehrmacht policy won all games against random and hold Airborne. Those
matchups were at the win-rate ceiling, so they did not distinguish PPO from
the baselines. Against scripted Airborne, PPO, random, and hold all lost every
game; both baselines conceded fewer objectives than PPO. The primary result
supports weakness for this checkpoint and matchup; the interval does not
estimate variability across training runs or performance against humans.
Held-out results did not affect checkpoint selection or tuning.

## Reload and audit

A fresh CLI process **reproduced all 36 audit games exactly** (seeds
190000–190002, 12 matchups each). The replay checked order choices and legal
masks, resolved events, scores, and core endings. The reloaded tensor digest
matched the saved candidate and stayed unchanged during evaluation. The
freeze, manifest, and archive matched their bound digests. See the
[replay verification](../../../battle_agent_rl/campaigns/ppo/09-crossroads/held-out/replay-verification.txt).

For example, in seed 190000 against scripted Airborne, the audit records the
two Wehrmacht reinforcements entering `(0, 16)` at the wrap into turn 3. After
Airborne's turn, the first three Wehrmacht decisions selected action indices
`1380`, `346`, and `66` from masks with 139, 94, and 57 legal actions,
respectively. The full trace records those masks, the orders, and the
intervening core events; the game finished 0–3 at turn 8.

## Reproduce and inspect

The campaign recorded revision `85ecb5c9a8408b577b5f14c85a089490ba798857`
with a dirty working tree. The CPU was a 12th Gen Intel Core i5-1230U on
Linux `7.0.0-44-generic` x86_64 (glibc 2.43).
Python 3.12.16, PyTorch 2.5.1+cpu, NumPy 2.5.4, Gymnasium 1.2.3, and
Stable-Baselines3/SB3-Contrib 2.8.0 were used with deterministic Torch CPU
operations and one intra-op and one inter-op thread. The wrapper reported
116 s training, 68 s validation, 279 s held-out evaluation, and 16 s audit
replay, including process startup.

The [campaign directory](../../../battle_agent_rl/campaigns/ppo/09-crossroads)
retains these records:

- `campaign.json`, `plan.json`, `scenario.json.gz`: pinned configuration, exact
  commands and runtime, raw and normalized scenario data and digests, seeds,
  algorithm settings, and task contract.
- `training.json.gz`, `candidates/*/manifest.json`, `validation/`: actual
  resets, accepted actions, outcomes, tensor and archive identities, per-seed
  validation games and ranking.
- `freeze.json`, `selected/`, `held-out/`: immutable selection, reloadable
  artifact, full [machine report](../../../battle_agent_rl/campaigns/ppo/09-crossroads/held-out/report.json),
  per-game rows including opening records, audit traces and replay verification.

To retrain the historical version 1 benchmark, use the recorded training
revision, a fresh workspace, and a predeclared held-out range through the
wrapper's start-seed argument. New versions of the trainer require a version 2
curriculum; see the [current training commands](../../../battle_agent_rl/HOW_TO_TRAIN_PPO.md).

```sh
./battle_agent_rl/replace-crossroads-benchmark.sh run /tmp/crossroads-campaign 191000
```

To reload the **retained exact artifact** and replay the recorded audit without
training, use a checkout containing the evidence and campaign code. Activate a
Python 3.12 environment with `requirements.txt` and
`requirements-ppo-x86-serving.txt` installed, then run:

```sh
export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src"
export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
config=battle_agent_rl/campaigns/ppo/09-crossroads/campaign.json
replay="$(mktemp -d "${TMPDIR:-/tmp}/crossroads-09c-replay.XXXXXX")" || exit 1
cp -R "$(dirname "$config")/." "$replay/"
gzip -d "$replay/scenario.json.gz" "$replay/training.json.gz" "$replay/held-out/audit.json.gz"
python -m battle_agent_rl.experiments.ppo.cli held-out --config "$config" --run-dir "$replay" --replay-audit
```

This unpack-and-replay command reproduced all 36 games using the installed
bundle, which contains no unselected checkpoint ZIPs.
