# How to Train PPO

Here is an example!

```bash
source .venv312-ppo/bin/activate
export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src"
export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
config=battle_agent_rl/campaigns/ppo/09-crossroads/campaign.json
run="$(mktemp -d /tmp/opencode/crossroads-ppo28.XXXXXX)/run"
echo "Run directory: $run"
python -m battle_agent_rl.experiments.ppo.cli train  --config "$config" --run-dir "$run"
jq '{accepted_orders, completed_rollouts, optimizer_steps,  parameters_changed, outcomes, snapshots: [.candidates[].steps]}' "$run/training.json"
python -m battle_agent_rl.experiments.ppo.cli validate --config "$config" --run-dir "$run"
python -m battle_agent_rl.experiments.ppo.cli held-out  --config "$config" --run-dir "$run"
python -m battle_agent_rl.experiments.ppo.cli held-out  --config "$config" --run-dir "$run" --replay-audit
cat "$run/held-out/report.txt"
```
