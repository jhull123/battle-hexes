#!/usr/bin/env bash
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "$0")" && pwd)"
export PYTHONPATH="$REPO_ROOT/battle_hexes_core/src:$REPO_ROOT/battle_agent_rl/src:$REPO_ROOT/battle_hexes_api/src:${PYTHONPATH:-}"

python3 - <<'PY'
import sys

if sys.version_info[:2] != (3, 12):
    print(
        f"Server-side checks require Python 3.12; got {sys.version.split()[0]} "
        f"from {sys.executable}. Activate .venv312 first: "
        "source .venv312/bin/activate",
        file=sys.stderr,
    )
    sys.exit(1)
PY

if ! python3 -c 'import flake8' >/dev/null 2>&1; then
  python3 -m pip install --quiet flake8
fi
if ! python3 -c 'import pylint' >/dev/null 2>&1; then
  python3 -m pip install --quiet 'pylint>=3.2,<4'
fi

cd "$REPO_ROOT/battle_hexes_core"
python3 -m pytest
cd "$REPO_ROOT/battle_agent_rl"
python3 -m pytest
cd "$REPO_ROOT/battle_hexes_api"
python3 -m pytest

cd "$REPO_ROOT"
python3 -m battle_agent_rl.ppo.scenario_inspection \
  --scenario d_day_crossroads --learner-seat 1 --seed 17 \
  --policy random --expect-ending completed >/dev/null
python3 -m battle_agent_rl.ppo.scenario_inspection \
  --scenario d_day_crossroads --learner-seat 1 --seed 0 \
  --policy hold --opponent-policy hold --cycle-limit 2 \
  --expect-ending cutoff >/dev/null
python3 -m flake8 \
  battle_hexes_core/src battle_hexes_core/tests \
  battle_agent_rl/src battle_agent_rl/tests \
  battle_hexes_api/src battle_hexes_api/tests
python3 -m ruff check \
  battle_hexes_core/src battle_hexes_core/tests \
  battle_agent_rl/src battle_agent_rl/tests \
  battle_hexes_api/src battle_hexes_api/tests
python3 -m pylint \
  --disable=all --enable=too-many-lines --max-module-lines=300 \
  battle_hexes_core/src battle_agent_rl/src battle_hexes_api/src
