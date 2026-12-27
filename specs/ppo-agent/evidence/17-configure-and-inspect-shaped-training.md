# 17 — Shaped training verification

[Specification](../17-configure-and-inspect-shaped-training.md). Verified on
Python 3.12.16, Gymnasium 1.2.3 and SB3/SB3-Contrib 2.8.0 on x86_64 CPU.

| Criterion | Evidence |
| --- | --- |
| AC-001 | Invalid weight tests reject booleans, strings, null, non-finite and out-of-range inputs before publishing a run. The `fit` test uses model discount `0.25` and verifies it in reward arithmetic. Omitted and explicit zero produced identical current traces. The current zero-weight campaign also matched the previous trainer's actions, episodes and both policy digests. |
| AC-002 | Controlled rolls cover intermediate holds, true completion and cutoff with arrivals. At weight `0.5` the post-arrival cutoff records about `-0.335` before the vector wrapper casts it. The collector sees exactly the `float32` cast, then bootstraps once from the cutoff observation. The final row survives auto-reset and contains no bootstrap. The same calculation produces the inspector's components without trainer imports. |
| AC-003 | Repeated both Crossroads training commands at weights `0` and `0.5`. Each run collected 32 legal orders. The standalone request for 30 rounded up to 32 and each run recorded six cutoffs and seven resets; the campaign recorded its opening reset. Within each setting, the accepted actions, reward rows, resets, loaded policy digests and legal deterministic predictions matched. All checkpoints changed from their initial weights and reloaded. Weight zero had no shaping terms; weight `0.5` had 32 nonzero terms in each command's smoke. |
| AC-004 | A new zero-weight plan missing the descriptor, unsupported markers, and misaligned rows are rejected. A campaign trained by the pre-increment code at `dba71f4` validated and replayed 36 games; its plan, log and candidate manifest checksums were unchanged. The published 09c serving bundle also replayed all 36 audit games exactly. |
| AC-005 | Candidate 1 loads normally; candidate 2 passes manifest and identity checks but loads with a different `gamma`. Validation plays zero games. The frozen selection equivalent prevents both held-out play and replay. A valid shaped Crossroads campaign froze its 16-order snapshot and replayed 36 held-out audit games exactly. |

`./server-side-checks.sh` passed: 214 core, 466 agent and 326 API tests,
11 DynamoDB integration skips, both inspection smokes, Flake8, Ruff and the
Pylint module-length check. The bounded runs verify reward and artifact
handling. They are not a playing-strength comparison.

## Reproduce

Use the [pinned CPU environment](../../../battle_agent_rl/PPO.md#reusable-scenario-campaign-09b-complete)
from the repository root.

```sh
export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src"
export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
scratch="$(mktemp -d "${TMPDIR:-/tmp}/ppo17-crossroads.XXXXXX")" || exit 1
source_config=specs/ppo-agent/evidence/14-crossroads-curriculum-smoke.json

for weight in 0 0.5; do
    for trial in 0 1; do
        config="$scratch/campaign-$weight-$trial.json"
        python - "$source_config" "$config" "$weight" "$trial" <<'PY'
import json
import sys
from pathlib import Path

source, dest, weight, trial = sys.argv[1:]
config = json.loads(Path(source).read_text())
config.update(total_timesteps=32, n_steps=16, batch_size=8)
if (weight, trial) != ("0", "0"):
    config["objective_control_weight"] = float(weight)
Path(dest).write_text(json.dumps(config))
PY
        python -m battle_agent_rl.experiments.ppo.cli train --config "$config" --run-dir "${config%.json}"
        set -- --objective-control-weight "$weight"
        if [ "$weight-$trial" = "0-0" ]; then set --; fi
        python -m battle_agent_rl.ppo.scenario_train --scenario d_day_crossroads --learner-seat 1 --seed 23 --total-timesteps 30 --n-steps 16 --batch-size 8 --cycle-limit 2 --run-dir "$scratch/standalone-$weight-$trial" "$@"
    done
done

config="$scratch/campaign-0.5-0.json"
python -m battle_agent_rl.experiments.ppo.cli validate --config "$config" --run-dir "${config%.json}"
python -m battle_agent_rl.experiments.ppo.cli held-out --config "$config" --run-dir "${config%.json}"
python -m battle_agent_rl.experiments.ppo.cli held-out --config "$config" --run-dir "${config%.json}" --replay-audit
```

Compare `reward_steps` and the resolved descriptor in `training.json`, and
`training.episode_resets` in the final manifest. Use `load_model` for standalone
checkpoints and `CampaignRun.load_checkpoint` for campaign candidates to
verify legal deterministic predictions and policy digests. For the unversioned
campaign, train the same omitted-weight configuration in a checkout of
`dba71f4`, then run the current validate, held-out and replay commands against
that run. For the published audit, use the [09c replay commands](09c-crossroads-benchmark.md#reproduce-and-inspect).
