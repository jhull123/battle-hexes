# Battle Hexes API

**The service that runs and saves a match.** This FastAPI app connects the
[Battle Hexes browser client](../battle-hexes-web/README.md) to the
[Python rules engine](../battle_hexes_core/README.md). It lists scenarios and
player types, creates games, runs human and computer orders, and returns the
updated board, score, and event log.

## Run locally

Use **Python 3.12**. From the repository root:

```sh
python3.12 -m venv .venv312
source .venv312/bin/activate
python -m pip install -r requirements.txt
./battle_hexes_api/dev.sh
```

Open [the interactive API docs](http://localhost:8000/docs) or check the
service:

```sh
curl -fsS http://localhost:8000/health
curl -fsS http://localhost:8000/ready
```

[`dev.sh`](dev.sh) makes the sibling Python packages importable and starts
FastAPI with auto-reload. The default store is in memory: no AWS account is
needed, and restarting the API clears those games. To play in the browser, see
the [web client's local API setup](../battle-hexes-web/README.md#play-a-full-game-against-the-local-api).

When you create a new game with a Scripted seat, look in the **API terminal**
for `INFO: Scripted player started`, including the seat and its `ε`
value. Loading an existing game does not repeat this line.

## Try the HTTP API

Create an Elimination Demo game and load its saved state. Run this in another
terminal while the local API is up:

```sh
api=http://localhost:8000
create_key=$(python3.12 -c 'from uuid import uuid4; print(uuid4())')
game=$(curl -fsS "$api/games" \
  -H 'Content-Type: application/json' \
  -H "Idempotency-Key: $create_key" \
  -d '{"scenarioId":"elim_1","playerTypes":["human","random"]}')
game_id=$(printf '%s' "$game" | python3.12 -c 'import json, sys; print(json.load(sys.stdin)["id"])')
curl -fsi "$api/games/$game_id"
```

| Route | Use it to |
| --- | --- |
| `GET /scenarios`, `GET /player-types` | Discover the choices available for a new match. |
| `POST /games`, `GET /games/{game_id}` | Create or resume a game. |
| `POST /games/{game_id}/move` | Submit human movement. |
| `POST /games/{game_id}/movement` or `/ppo/order` under the same game URL | Run ordinary CPU movement or one trained Crossroads PPO order. |
| `POST` to `/end-movement`, `/combat`, or `/end-turn` under the game URL | Advance the turn through its phases. |
| `GET /health`, `GET /ready` | Check process liveness or cached readiness. In DynamoDB mode readiness reflects the read path, not write availability. |

Every `POST` needs an `Idempotency-Key`. Send `Expected-Game-Version` on
commands for an existing game, using the latest `Game-Version` header or JSON
`gameVersion`. New games start at version 1. Retry the same command with the
same key, route, body, and expected version to replay a committed response
without applying the command again. On a version conflict (`409`), reload
the game and reconsider the order rather than resending it against the new
version.

## How the pieces fit

The browser sends commands, the API coordinates and persists them, and core
decides what is legal and how movement, combat, scoring, and victory resolve.
Computer policies choose orders on the server. The API serves trained models
but doesn't train them.

| Start here | Responsibility |
| --- | --- |
| [`application.py`](src/battle_hexes_api/application.py) | Wires up FastAPI, routes, and the selected repository at startup. |
| [`game_routes.py`](src/battle_hexes_api/game_routes.py), [`command_adapters/`](src/battle_hexes_api/command_adapters/) | Accept HTTP commands and translate them into core operations. |
| [`schemas/`](src/battle_hexes_api/schemas/) | Validate requests and serialize already-computed results as camelCase JSON. |
| [`persistence/`](src/battle_hexes_api/persistence/) | Load detached game snapshots, handle versions and retries, and save the new snapshot and replayable response together. |
| [`agent_integrations/`](src/battle_hexes_api/agent_integrations/) | Connect server-side opponent policies and their game state to the command flow. |

## Storage and readiness

| Runtime setting | Where games live |
| --- | --- |
| `DYNAMODB_ENABLED=false` (default) | In one API process. Good for local play and tests. |
| `DYNAMODB_ENABLED=true` with `DDB_TABLE_NAME` set | In DynamoDB, so API tasks can share and resume games across restarts. Startup checks the table's key schema; there is no fallback to memory. |
| `BATTLE_HEXES_ACCESS_LOG=errors` (default) | Log only failed API requests. `/v1/models` probe requests are always suppressed. |
| `BATTLE_HEXES_ACCESS_LOG=all` | Restore access logging for successful and failed requests (except `/v1/models`). |

These settings apply to Uvicorn request logs. The separate `npm run serve`
terminal on port 4173 still logs successful requests for pages, JavaScript,
and other static files.

Games expire 24 hours after the last successful change; reading a game or
replaying a command does not extend its lifetime. For table requirements,
permissions, and rollout or rollback procedures, use the
[DynamoDB runbook](../documentation/dynamodb-cutover-runbook.md).

## Serve Crossroads PPO

Ordinary games don't need the PPO runtime. For **Trained Crossroads PPO** and the full
Python test suite, install the platform-specific dependencies in your Python
3.12 environment. The same environment can train and serve PPO checkpoints.
On **x86_64**:

```sh
python -m pip install -r requirements.txt -r requirements-test.txt -r requirements-ppo-x86-serving.txt
```

On **Linux ARM64**, substitute `requirements-ppo-serving.txt` for
`requirements-ppo-x86-serving.txt`. Start `./battle_hexes_api/dev.sh`,
then choose **Crossroads on D-Day** with **Human** as Player 1 / Airborne and
**Trained Crossroads PPO** as Player 2 / Wehrmacht. This is the only PPO
matchup: Crossroads version 1, 18×18, eight turns.

The launcher and the image serve the
[same evaluated bundle](../battle_agent_rl/campaigns/ppo/09-crossroads).
`BATTLE_HEXES_PPO_RUN_DIR` is a server-side override for a compatible bundle
root containing `freeze.json` and `selected/{manifest.json,checkpoint.zip}`.
Use immutable bundles while serving. A worker reuses its loaded frozen model
after checking the current artifact and the game-bound digest. Replacing the
bundle can make saved games unavailable. For the benchmark, see the
[held-out report](../specs/ppo-agent/evidence/09c-crossroads-benchmark.md).

## Checks

With the [PPO runtime](#serve-crossroads-ppo) installed and
`.venv312` active, run from the repository root:

```sh
python -m pip install -r requirements-test.txt
./battle_hexes_api/checks.sh  # API tests and Flake8
./server-side-checks.sh      # core, agent, and API tests and linting
```

The DynamoDB integration tests are opt-in. To include them, point
`DYNAMODB_TEST_ENDPOINT_URL` at a running DynamoDB Local-compatible service on
loopback, for example:

```sh
DYNAMODB_TEST_ENDPOINT_URL=http://127.0.0.1:8001 ./battle_hexes_api/checks.sh
```

For infrastructure changes, run the repository's CloudFormation lint check
in a separate environment: its SymPy dependency conflicts with the PPO Torch
version.

```sh
python3.12 -m venv .venv-cfn312
.venv-cfn312/bin/python -m pip install -r requirements-infrastructure.txt
PATH="$PWD/.venv-cfn312/bin:$PATH" ./cloudformation-checks.sh
```

## ARM64 deployment image

The [Dockerfile](Dockerfile) bundles the evaluated Crossroads model.
Build and smoke-test the release image from the
repository root with Docker Buildx on ARM64 or with ARM64 emulation:

```sh
docker buildx build --platform linux/arm64 --provenance=false \
  -f battle_hexes_api/Dockerfile -t battle-hexes-api:ppo-arm64 --load .
./battle_hexes_api/image-smoke.sh battle-hexes-api:ppo-arm64
```

The smoke check verifies the archive, manifest and loaded tensor digests
against the 09 benchmark. It plays a complete Crossroads game and an ordinary
game over HTTP under the 256 CPU unit / 512 MiB task limit and prints timing
and memory measurements. Its in-memory repository keeps this check independent
of the durable browser run.

To verify ARM64 predictions, first capture the nine seed/controller traces
on the pinned x86_64 runtime, then compare with the release image:

```sh
export PYTHONPATH="$PWD/battle_hexes_core/src:$PWD/battle_agent_rl/src:$PWD/battle_hexes_api/src"
export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
scratch=$(mktemp -d)
python -m battle_hexes_api.crossroads_parity --trace "$scratch/x86.json"
docker run --rm --platform linux/arm64 --entrypoint python \
  -e PYTHONHASHSEED=0 -v "$scratch:/replay:ro" battle-hexes-api:ppo-arm64 \
  -m battle_hexes_api.crossroads_parity --serving --reference /replay/x86.json
```

To run the built image locally on a free port 8000:

```sh
docker run --rm --platform linux/arm64 -p 127.0.0.1:8000:8000 battle-hexes-api:ppo-arm64
```

For the hosted dev API, the manually triggered
[Deploy API to Dev workflow](../.github/workflows/api-deploy.yml) publishes an
ARM64 image to ECR and updates the [ECS/Fargate stack](ecs-backend.yml) by
image digest. The stack uses the table configured by the separate
[DynamoDB workflow](../.github/workflows/deploy-dev-dynamodb.yml).
