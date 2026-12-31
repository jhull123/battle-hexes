# Fixed-checkpoint evaluation verification

See the [Increment 03 specification](../03-evaluate-fixed-checkpoints.md).

## Bounded CPU campaign

Using Python 3.12.16, Torch `2.5.1+cpu`, NumPy `2.5.4`, Gymnasium `1.2.3`
and Stable-Baselines3/SB3-Contrib `2.8.0`, the campaign trained Crossroads
Wehrmacht for 16 accepted orders with training opponent epsilon `0.25`.
Scripted-only validation on seed `30000` froze the step-16 policy. Both
fixed checkpoints and the frozen policy completed their games against
scripted Airborne at epsilon zero.

| Accepted orders | Held-out seeds | Completed games | Checkpoint archive SHA-256 from this run |
| ---: | --- | ---: | --- |
| 8 | 191000, 191001 | 2 | `94f1015f388faa9d28f696bb9e566381ee3652cbe2189f3b3a674aa35c118089` |
| 16 | 191000, 191001 | 2 | `f2d7342523cdb7e90fa65eefd2564e22f8a2160c67fe30cfff74945f728a7b31` |

The two step-16 game records matched the ordinary selected-policy records
exactly, including outcomes, openings and objective samples. The read-only
reader returned both checkpoint identities, settings, runtime provenance,
and all four rows with game play disabled. These runs verify evaluation
behavior and are too small to estimate playing strength.

### Reproduce

From the repository root, activate the
[pinned PPO CPU environment](../../../battle_agent_rl/PPO.md#reusable-scenario-campaign-09b-complete).

```sh
export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src"
export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
scratch="$(mktemp -d "${TMPDIR:-/tmp}/ppo-fixed-smoke.XXXXXX")" || exit 1
export config="$scratch/campaign.json" run="$scratch/run"
python - <<'PY'
import json
import os
from pathlib import Path

source = Path("battle_agent_rl/campaigns/ppo/09-crossroads/campaign.json")
config = json.loads(source.read_text())
config.update(
    total_timesteps=16, n_steps=8, batch_size=4, checkpoint_interval=1,
    training_seeds="20000:20017", validation_seeds=[30000],
    held_out_seeds=[191000, 191001],
    opponent_schedule={
        "version": 2,
        "scripted_opening": config["opponent_schedule"]["scripted_opening"],
        "epsilon_start": 0.25, "epsilon_end": 0.25,
    },
)
Path(os.environ["config"]).write_text(json.dumps(config), encoding="utf-8")
PY
campaign() {
    python -m battle_agent_rl.experiments.ppo.cli "$@" \
        --config "$config" --run-dir "$run"
}
campaign train
campaign validate --scripted-only
campaign fixed-checkpoints --step 8 --step 16
campaign held-out --scripted-only
```

## Regression checks

The campaign tests cover preflight before play, including a corrupt second
archive; no-freeze operation and byte-for-byte isolation; a missing stage
versus incomplete or altered evidence; different training and evaluation
runtimes; and rejection of out-of-horizon cycles, missing openings and
malformed game matrices on publication and read-back. The bounded river-map
workflow replays all 24 ordinary audit games after removing the original
candidate archives. The retained Increment 09c benchmark also replayed all
36 audit games exactly using its original frozen artifact.

The read-only pilot check validated all nine saved runs and regenerated
objective diagnostics from their 576 retained games without game play.

`./server-side-checks.sh` passed: 235 core, 602 agent and 326 API tests, with
11 DynamoDB integration skips. The scenario inspection checks and Flake8,
Ruff and Pylint also passed.

### PR #456 review follow-up

Publication and read-back now validate the campaign runtime record, nested
first-seat opening events, and the recorded outcome against the core winner
and scenario player identities. The 58 focused tests passed, including
single-checkpoint rejection cases and valid win, loss, and draw records that
use the core winner rather than inferring victory from scores. Training and
evaluation can still record different source revisions and runtime versions.

The four previously saved fixed-checkpoint games and all 576 saved pilot
games passed the stricter game-record checks without replay. The selected
checkpoint's two fixed-game rows still matched its ordinary held-out rows
exactly. The nine pilot runtime records and the Increment 09c evaluation
runtime record passed the provenance checks. Increment 09c's retained
validation games reproduced all four ranks and the step-2,048 winner. Its
768 held-out games reproduced the stored metrics; all 36 audit games replayed
exactly. The saved audit traces also verified nested defensive-fire, combat
and reinforcement record shapes.

`./server-side-checks.sh` passed: 235 core, 637 agent and 326 API tests, with
11 DynamoDB integration skips. The inspection and lint checks also passed.
