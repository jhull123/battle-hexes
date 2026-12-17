# 11 — Fixed 5×5 engine retirement

The final pre-removal revision is `4c083b368510f023f83dc56fa6f2e5201373ab58`.
For historical replay, use that revision and its
[PPO guide](https://github.com/jhull123/battle-hexes/blob/4c083b368510f023f83dc56fa6f2e5201373ab58/battle_agent_rl/PPO.md#run-locally).

## Removal and dependency audit

- Removed the following modules from `battle_agent_rl/src/battle_agent_rl/ppo/`:
  `scenario.py`, `players.py`, `environment.py`, `policy_state.py`,
  `turn_resolution.py`, `gym_env.py`, `rollout_inspection.py`,
  `inspection_audit.py`, `inspection_view.py`, `trained_inspection.py`,
  `train.py`, `training.py`, `evaluate.py`, `evaluation.py`, `experiment.py`,
  `metrics.py`, `inference.py`, and `local_game.py`. This removes the module
  commands `battle_agent_rl.ppo.{train,evaluate,local_game,rollout_inspection}`
  and the package exports `PPOTrainingEnvironment`, `Transition`, and `PPOPlayer`.
- Removed the root wrappers `inspect-ppo-rollout.sh` and
  `train-and-inspect-ppo.sh` and six legacy test modules under
  `battle_agent_rl/tests/ppo/`: `test_environment.py`, `test_evaluation.py`,
  `test_gym_env.py`, `test_inference.py`, `test_rollout_inspection.py`, and
  `test_training.py`.
- `ppo/artifacts.py` now contains only the shared file/tensor digest,
  runtime-version and JSON helpers. The 9×9 prototype owns its existing
  combat/status pass. `SnapshotPPO`, path conversion, and the scenario
  opponent schedule retain live callers.
- The server-side CI entry point now exercises Crossroads completion and
  cutoff through the scenario inspector. Reviewed imports, shell/CLI and CI
  entry points, and packaging references. Remaining PPO 5×5 references are
  historical text and incompatible-policy test data. Maintained tests cover
  legal masks including hold, seeded observation and event replay, cutoff
  versus core completion, and wrong-contract rejection without generating
  retired models.
- The bundled 9×9 artifacts and the Crossroads binding and selected files
  have no tracked changes.

## Runtime and server checks

Verified on x86_64 Linux `7.0.0-44-generic` (glibc 2.43, Intel i5-1230U)
with Python 3.12.16, NumPy 2.5.4, PyTorch 2.5.1+cpu, Gymnasium 1.2.3, and
Stable-Baselines3/SB3-Contrib 2.8.0, matching the 09c/10 replay runtime.
Campaign and parity commands used deterministic Torch CPU operations
with one intra-op and one inter-op thread.

From the repository root in that environment:

```sh
export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src:$PWD/battle_hexes_api/src"
export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
./server-side-checks.sh
python -m battle_agent_rl.ppo.multi_unit_inspection --seed 17 --cycle-limit 2 --policy random
demo=$(mktemp -d)
cp battle_agent_rl/archive/ppo/x86_64/{checkpoint.zip,manifest.json} "$demo/"
python -m battle_agent_rl.ppo.multi_unit_evaluate --run-dir "$demo" --seeds 1000:1020
```

Server checks passed: 213 Core, 344 RL and 310 API tests, with 11 DynamoDB
integration skips. Both scenario inspections and Flake8, Ruff and Pylint
passed. The API suite includes the advertised 9×9 opponent, artifact
validation, create and order handling, persistence/restart, and HTTP play
through core completion. The standalone 9×9 prototype inspector cut off
with core still in progress. The copied x86_64 serving checkpoint loaded and
replayed 20 core draws with zero cutoffs.

## Crossroads campaign smoke

From the root, in the same environment, use a fresh scratch directory:

```sh
scratch=$(mktemp -d)
python - "$scratch/campaign.json" <<'PY'
import json
from pathlib import Path
import sys

source = Path("battle_agent_rl/campaigns/ppo/09-crossroads/campaign.json")
config = json.loads(source.read_text())
config.update(total_timesteps=32, n_steps=16, batch_size=8,
              checkpoint_interval=1, training_seeds="60000:60033",
              validation_seeds="60100:60102", held_out_seeds="60200:60202")
Path(sys.argv[1]).write_text(json.dumps(config))
PY
for stage in train validate held-out; do
  python -m battle_agent_rl.experiments.ppo.cli "$stage" \
    --config "$scratch/campaign.json" --run-dir "$scratch/run"
done
```

Training accepted 32 legal orders. Both snapshots (16 and 32 orders) had
updated weights; validation froze the 16-order snapshot. All 24 held-out
games reached core completion with zero cutoffs. This bounded run verifies
the workflow; its strength result was inconclusive.

## Retained audit, frozen parity and resume

- Followed the [09c unpack-and-replay commands](09c-crossroads-benchmark.md#reproduce-and-inspect)
  in a separate scratch directory. The audit reproduced all 36 games exactly.
- Ran `python -m battle_hexes_api.crossroads_parity --trace "$scratch/trace.json"`
  with a new trace path and the retained 2,048-order checkpoint. All nine
  evaluator/core pairs matched across 303 PPO decisions: all 13 observation
  arrays, masks, orders for both sides, resolved fire/combat/arrival events,
  scores and core endings. The evaluator also matched the retained audit
  fields. The loaded policy tensor SHA-256 before and after each pair was
  `3b3437e82e88d66466b6f274dde9ab4372130448056bcd15f2dd3b318e2be24f`.
- `python -m pytest -q battle_hexes_api/tests/test_crossroads_local.py`
  passed all 28 tests, including detached resume after a PPO order, an
  Airborne hold, and Airborne defensive fire that consumed game RNG. Repeated
  the [10 two-process console check](10-crossroads-inference-parity.md#reproduce):
  submitted hold `227` at seed 190000, stopped at EOF, and resumed using the
  remaining Airborne hold orders. Core completed turn 8 with Wehrmacht winning
  3–0 and no pending orders.
- SHA-256 checks before and after parity and console resume matched the
  [10 artifact identities](10-crossroads-inference-parity.md#identity-and-runtime)
  for `freeze.json`, `selected/manifest.json`, and `selected/checkpoint.zip`.
