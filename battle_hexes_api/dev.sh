#!/usr/bin/env bash

set -euo pipefail

API_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$API_DIR/.." && pwd)"
export PYTHONPATH="$REPO_ROOT/battle_hexes_core/src:$REPO_ROOT/battle_agent_rl/src:$API_DIR/src${PYTHONPATH:+:$PYTHONPATH}"
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-1}" MKL_NUM_THREADS="${MKL_NUM_THREADS:-1}"

export BATTLE_HEXES_PPO_RUN_DIR="${BATTLE_HEXES_PPO_RUN_DIR:-$REPO_ROOT/battle_agent_rl/campaigns/ppo/09-crossroads}"
if [[ ! -f "$BATTLE_HEXES_PPO_RUN_DIR/freeze.json" || \
      ! -f "$BATTLE_HEXES_PPO_RUN_DIR/selected/manifest.json" || \
      ! -f "$BATTLE_HEXES_PPO_RUN_DIR/selected/checkpoint.zip" ]]; then
  printf 'Configured Crossroads PPO bundle is incomplete: %s\n' \
    "$BATTLE_HEXES_PPO_RUN_DIR" >&2
fi

cd "$API_DIR"
exec python -m fastapi dev src/battle_hexes_api/main.py "$@"
