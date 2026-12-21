# How to Train PPO

To check a Crossroads benchmark's progress, results and saved checksums:

```bash
./battle_agent_rl/replace-crossroads-benchmark.sh inspect /tmp/crossroads-ppo28
./battle_agent_rl/replace-crossroads-benchmark.sh inspect --report
```

Omit the workspace to inspect the canonical bundle. `--report` adds the
full held-out table. Inspection does not run games or load model weights.

To run the campaign stages directly:

```bash
source .venv312-ppo/bin/activate
export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src"
export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
config=specs/ppo-agent/evidence/14-crossroads-curriculum-smoke.json
run="$(mktemp -d /tmp/opencode/crossroads-curriculum.XXXXXX)/run"
echo "Run directory: $run"
python -m battle_agent_rl.experiments.ppo.cli train  --config "$config" --run-dir "$run"
jq '{accepted_orders, completed_rollouts, optimizer_steps,  parameters_changed, outcomes, snapshots: [.candidates[].steps]}' "$run/training.json"
python -m battle_agent_rl.experiments.ppo.cli validate --config "$config" --run-dir "$run"
python -m battle_agent_rl.experiments.ppo.cli held-out  --config "$config" --run-dir "$run"
python -m battle_agent_rl.experiments.ppo.cli held-out  --config "$config" --run-dir "$run" --replay-audit
cat "$run/held-out/report.txt"
```

This config runs a small verification campaign. For other training settings,
use a version 2 `opponent_schedule`; see the
[curriculum guide](PPO.md#opponent-curriculum-increment-14-complete). The
version 1 config in the serving bundle is retained for historical replay.
