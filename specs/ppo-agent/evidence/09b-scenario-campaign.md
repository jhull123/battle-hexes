# 09b — Reusable scenario campaign

The [09 spec](../09-crossroads-training-setup.md) separates the new workflow
from the actual Crossroads campaign. The Crossroads configuration is pinned
and validated, but no official Crossroads training or held-out games were run.
No serving assets changed.

## Workflow smoke

The test exports 08's 5×7, four-unit fixture to
`editor-created-river-map.json` and runs the experiment CLI’s `train`, `validate`,
`held-out`, and `held-out --replay-audit` in separate processes. It passes the
scenario directory in JSON with no registry or code changes for the map.
Reproduce from the repository root with Python 3.12 and PPO dependencies:

```sh
source .venv312/bin/activate
export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
python -m pytest -q battle_agent_rl/tests/experiments/ppo/test_campaign_workflow.py \
  battle_agent_rl/tests/experiments/ppo/test_campaign_evaluation.py
./server-side-checks.sh
```

The plan derived learner seat 0, two slots on each side, `Discrete(70)` and
a four-turn horizon. The smoke trained 32/32 legal orders (rollout size 16,
minibatch size 8), with changed tensors and snapshots after 20 and 40 optimizer
steps. Seeds 50000–50005 were consumed in order with alternating random and
scripted opponents. The last game was partial rather than counted as a loss.
Both snapshots completed the four validation games each; the tie-break chose
step 16 in the smoke. The frozen archive reloaded and completed all 24 held-out
games on seeds 50200–50201, then a fresh process reproduced all 24 audit traces
exactly. The primary contrast was inconclusive; this is workflow evidence,
not a playing-strength result.

## Acceptance checks

- The CLI refuses held-out play before the freeze and rejects a corrupt frozen
  archive before any held-out reset. After held-out play starts, `validate`
  rejects reselection and leaves `freeze.json`, `selected/manifest.json` and
  `selected/checkpoint.zip` byte-for-byte unchanged.
- Held-out evaluation and replay work without the original scenario file or
  unselected checkpoints. They use the pinned scenario copy and check the
  resolved plan, checkpoint, manifest and tensor identities.
- Seed definitions reject overlap, duplicates and a too-small reset reserve.
  An explicit Gym model seed cannot replace or rewind the game sequence.
  Repeat training matches action, reset/outcome and tensor records; in-memory
  and reloaded policies agree on a deterministic masked trace.
- Controlled tests reject incomplete or duplicate matrices, check opening
  parity, verify the validation tie-breaks and paired-bootstrap arithmetic,
  exclude cutoff scores, and capture core completion during reset with zero
  learner decisions.

Checks passed on Python 3.12.16: **22 campaign checks** within the full
`./server-side-checks.sh` run (**213 core, 382 RL, 282 API passed**;
11 API integration skips). Flake8, Ruff, Pylint's module-size check and
the legacy inspection smokes also passed.
