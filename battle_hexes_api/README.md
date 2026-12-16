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
| `POST /games/{game_id}/movement` or `/ppo/order` under the same game URL | Run ordinary CPU movement or one experimental PPO order. |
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

Games expire 24 hours after the last successful change; reading a game or
replaying a command does not extend its lifetime. For table requirements,
permissions, and rollout or rollback procedures, use the
[DynamoDB runbook](../documentation/dynamodb-cutover-runbook.md).

## Serve the experimental PPO opponent

Ordinary games don't need the PPO runtime. For **Trained 9×9 PPO** and the full
Python test suite, install the platform-specific dependencies in your Python
3.12 environment. The same environment can train and serve PPO checkpoints.
On **x86_64**:

```sh
python -m pip install -r requirements.txt -r requirements-test.txt -r requirements-ppo-x86-serving.txt
```

On **ARM64**, substitute `requirements-ppo-serving.txt` for
`requirements-ppo-x86-serving.txt`. Start or restart `dev.sh`, then select
**Elimination Demo 3** in the browser. The launcher defaults to the committed checkpoint for the host
architecture; `BATTLE_HEXES_PPO_RUN_DIR` overrides it with a compatible
artifact directory. A saved PPO game is tied to its checkpoint digest and
can't silently resume against different weights.

For training, replacement, and evaluation commands, see the
[agent's 9×9 PPO guide](../battle_agent_rl/PPO.md#experimental-trained-99-game-increment-07-complete).

## Checks

With the [PPO runtime](#serve-the-experimental-ppo-opponent) installed and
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

The [Dockerfile](Dockerfile) bundles and validates the committed ARM64 model
without retraining it. Build and smoke-test the release image from the
repository root with Docker Buildx on ARM64 or with ARM64 emulation:

```sh
docker buildx build --platform linux/arm64 --provenance=false \
  -f battle_hexes_api/Dockerfile -t battle-hexes-api:ppo-arm64 --load .
./battle_hexes_api/image-smoke.sh battle-hexes-api:ppo-arm64
```

The smoke check exercises the bundled ARM64 model and ordinary game commands
over HTTP under the current 256 CPU / 512 MiB task limit. It uses memory
storage, so it doesn't verify DynamoDB persistence or browser play.

To run the built image locally on a free port 8000:

```sh
docker run --rm --platform linux/arm64 -p 127.0.0.1:8000:8000 battle-hexes-api:ppo-arm64
```

For the hosted dev API, the manually triggered
[Deploy API to Dev workflow](../.github/workflows/api-deploy.yml) publishes an
ARM64 image to ECR and updates the [ECS/Fargate stack](ecs-backend.yml) by
image digest. The stack uses the table configured by the separate
[DynamoDB workflow](../.github/workflows/deploy-dev-dynamodb.yml).
