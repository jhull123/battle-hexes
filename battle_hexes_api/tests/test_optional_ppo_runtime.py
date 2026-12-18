"""The documented base API installation does not install PPO dependencies."""

import subprocess
import sys
from textwrap import dedent


def test_api_serves_ordinary_games_without_ppo_dependencies():
    subprocess.run(
        [sys.executable, "-c", dedent("""
            import sys
            from uuid import uuid4

            for module in ("numpy", "gymnasium", "torch",
                           "stable_baselines3", "sb3_contrib"):
                sys.modules[module] = None

            from fastapi.testclient import TestClient
            from battle_hexes_api.main import app

            def create(client, opponent):
                return client.post("/games", json={
                    "scenarioId": "d_day_crossroads",
                    "playerTypes": ["human", opponent],
                }, headers={"Idempotency-Key": str(uuid4())})

            with TestClient(app) as client:
                assert client.get("/health").status_code == 200
                assert client.get("/ready").status_code == 200
                result = create(client, "random")
                assert result.status_code == 200, result.text
                game_id = result.json()["id"]
                assert client.get(f"/games/{game_id}").status_code == 200
                result = create(client, "ppo-crossroads-frozen")
                assert result.status_code == 503, result.text
                assert result.json()["code"] == "ppoArtifactUnavailable"
        """)],
        check=True,
        timeout=20,
    )
