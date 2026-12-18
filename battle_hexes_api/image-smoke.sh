#!/usr/bin/env bash
# Exercise the release image on its ARM64 target (QEMU or native ARM64).
set -euo pipefail

image="${1:?Usage: image-smoke.sh IMAGE (build with --platform linux/arm64 --load)}"
repo="$(cd "$(dirname "$0")/.." && pwd)"
benchmark="$repo/specs/ppo-agent/evidence/09c-crossroads-benchmark.md"
if [[ "$(docker image inspect -f '{{.Architecture}}' "$image")" != arm64 ]]; then
  echo 'Smoke test requires a linux/arm64 image' >&2
  exit 1
fi
digest="$(sed -n 's/^Checkpoint SHA-256: //p' "$benchmark")"
manifest_digest="$(sed -n 's/^Manifest SHA-256: *//p' "$benchmark")"
policy_digest="$(sed -n 's/^Policy SHA-256: *//p' "$benchmark")"
docker run --rm --platform linux/arm64 --memory 512m --cpus 0.25 \
  --entrypoint python "$image" -c '
import os, sys
from pathlib import Path
from battle_agent_rl.ppo.artifacts import digest, policy_digest, versions
from battle_agent_rl.ppo.crossroads_artifact import CrossroadsArtifact
from battle_agent_rl.ppo.scenario_task import ScenarioTask

root = Path(os.environ["BATTLE_HEXES_PPO_RUN_DIR"])
task = ScenarioTask.load("d_day_crossroads", learner_seat=1)
policy, _ = CrossroadsArtifact(root, serving=True).load_policy(task)
actual = [digest(root / "selected/checkpoint.zip"),
          digest(root / "selected/manifest.json"), policy_digest(policy.model)]
assert actual == sys.argv[1:], actual
print(f"runtime={versions()} checkpoint={actual[0]} manifest={actual[1]} policy={actual[2]}")
' "$digest" "$manifest_digest" "$policy_digest"

start="$(date +%s)"
container="$(docker run -d --rm --platform linux/arm64 --memory 512m --cpus 0.25 \
  -p 127.0.0.1::8000 "$image")"
trap 'docker logs "$container" >&2; docker rm -f "$container" >/dev/null || true' EXIT
port="$(docker port "$container" 8000/tcp | sed 's/.*://')"
url="http://127.0.0.1:$port"
until curl -fsS "$url/health" >/dev/null 2>&1; do
  if (( $(date +%s) - start > 300 )); then
    echo 'API failed to start within 300 seconds' >&2
    exit 1
  fi
  if [[ "$(docker inspect -f '{{.State.Running}}' "$container")" != true ]]; then
    echo 'API container exited before health check' >&2
    exit 1
  fi
  sleep 1
done
echo "startup_seconds=$(( $(date +%s) - start ))"
echo "startup_memory=$(docker stats --no-stream --format '{{.MemUsage}}' "$container")"
API_URL="$url" EXPECTED_DIGEST="$digest" python3 -u - <<'PY'
import json
import os
from statistics import median
from time import perf_counter
from urllib.request import Request, urlopen

base = os.environ['API_URL']


def request(method, path, *, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = Request(base + path, data=data, method=method, headers={
        **({'Content-Type': 'application/json'} if data else {}),
        **(headers or {}),
    })
    with urlopen(req, timeout=300) as response:
        return json.load(response)


def command(game, operation, body=None):
    version = game['gameVersion']
    return request('POST', f"/games/{game['id']}/{operation}", body=body, headers={
        'Idempotency-Key': f"smoke-{game['id']}-{version}",
        'Expected-Game-Version': str(version),
    })


started = perf_counter()
game = request('POST', '/games', body={
    'scenarioId': 'd_day_crossroads',
    'playerTypes': ['human', 'ppo-crossroads-frozen'],
}, headers={'Idempotency-Key': 'image-create-crossroads'})
print(f"ppo_create_and_model_load_seconds={perf_counter() - started:.3f}")
digest = game['ppoTurn']['checkpointDigest']
assert digest == os.environ['EXPECTED_DIGEST']
assert game['activePlayer'] == 'Player 1'
times = []
for _ in range(96):
    if game['gameStatus']['state'] == 'completed':
        break
    if game['activePlayer'] == 'Player 2':
        started = perf_counter()
        response = command(game, 'ppo/order')
        times.append(perf_counter() - started)
        assert response['plan']['unitId'] in game['ppoTurn']['pendingUnitIds']
        game = response['game']
        if len(times) == 1:
            assert len(game['ppoTurn']['pendingUnitIds']) == 2
            assert request('GET', f"/games/{game['id']}") == game
    else:
        operation = {'movement': 'end-movement', 'combat': 'combat',
                     'end_turn': 'end-turn'}[game['currentPhase']]
        response = command(game, operation, {'units': game['board']['units']})
        game = response.get('game', response)
        if operation == 'combat':
            game = request('GET', f"/games/{game['id']}")

assert game['gameStatus']['state'] == 'completed'
assert game['turnNumber'] == game['turnLimit'] == 8
assert sum(game['scores'].values()) == 3
assert request('GET', f"/games/{game['id']}")['gameStatus'] == game['gameStatus']
print(f"ppo_first_order_seconds={times[0]:.3f} "
      f"ppo_later_order_median_seconds={median(times[1:]):.3f} "
      f"ppo_later_order_max_seconds={max(times[1:]):.3f}")
print(f"crossroads_game={game['id']} version={game['gameVersion']} "
      f"orders={len(times)} turn={game['turnNumber']} scores={game['scores']}")
ordinary = request('POST', '/games', body={
    'scenarioId': 'elim_1', 'playerTypes': ['human', 'random'],
}, headers={'Idempotency-Key': 'image-create-ordinary'})
movement = request('POST', f"/games/{ordinary['id']}/movement", headers={
    'Idempotency-Key': 'image-movement-ordinary',
    'Expected-Game-Version': str(ordinary['gameVersion']),
})
assert request('GET', f"/games/{ordinary['id']}")['gameVersion'] == movement['gameVersion']
print(f"ordinary_version={movement['gameVersion']}")
PY
echo "steady_memory=$(docker stats --no-stream --format '{{.MemUsage}}' "$container")"
echo "peak_memory_bytes=$(docker exec "$container" cat /sys/fs/cgroup/memory.peak)"
