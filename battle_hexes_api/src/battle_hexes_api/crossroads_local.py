"""Play or resume a local Human Airborne vs. frozen PPO Crossroads game."""

import argparse
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from battle_agent_rl.ppo.crossroads_artifact import (
    CAMPAIGN_DIR,
    LEARNER_SEAT,
    SCENARIO_ID,
    SCENARIO_VERSION,
    CrossroadsArtifact,
)
from battle_agent_rl.ppo.crossroads_game import CrossroadsGame
from battle_agent_rl.ppo.scenario_human import console_orders
from battle_agent_rl.ppo.scenario_task import ScenarioTask
from battle_hexes_core.scenario.scenario_loader import load_scenario_data

from .agent_integrations.crossroads_state import (
    PLAYER_TYPES,
    CrossroadsSnapshots,
)
from .persistence.contracts import StoredGame
from .persistence.errors import SavedGameIncompatibleError
from .persistence.game_state_codec import GameStateCodec


class LocalCrossroads:
    def __init__(self, campaign_dir=CAMPAIGN_DIR, *, scenario_dir=None,
                 serving=False):
        def load_source(scenario_id):
            if scenario_id != SCENARIO_ID:
                raise ValueError("Expected Crossroads scenario")
            return load_scenario_data(scenario_id, scenario_dir=scenario_dir)

        self.task = ScenarioTask(load_source(SCENARIO_ID), LEARNER_SEAT)
        self.artifact = CrossroadsArtifact(campaign_dir, serving=serving)
        snapshots = CrossroadsSnapshots(self.task, self.artifact)
        self._codec = GameStateCodec(
            load_source, snapshots, player_factory=snapshots.create_player
        )

    def create(self, seed):
        session = CrossroadsGame.create(self.task, self.artifact, seed)
        session.game.player_type_ids = PLAYER_TYPES
        session.game.crossroads_session = session
        return session

    def save(self, session):
        return self._codec.encode(
            session.game, scenario_version=SCENARIO_VERSION
        )

    def resume(self, snapshot):
        try:
            game_id = json.loads(snapshot)["game_id"]
            stored = StoredGame(
                game_id=game_id,
                version=1,
                state_schema_version=GameStateCodec.STATE_SCHEMA_VERSION,
                scenario_id=SCENARIO_ID,
                scenario_version=SCENARIO_VERSION,
                state=snapshot,
                updated_at=0,
                expires_at=1,
            )
        except (KeyError, TypeError, ValueError) as error:
            raise SavedGameIncompatibleError("invalid_state") from error
        return self._codec.decode(stored).crossroads_session


def play_next(session, human_orders=console_orders):
    """Request one order from the current actor or advance an empty phase."""
    pending = session.pending
    if not pending:
        return session.advance_without_order()
    if session.game.current_player is session.airborne.learner:
        return session.submit_airborne_order(
            human_orders(session.airborne, pending)
        )
    return session.play_ppo_order()


def play(session, human_orders=console_orders, *, on_update=None):
    while not session.completed:
        result = play_next(session, human_orders)
        if on_update is not None:
            on_update(result)
    return session.state()


def _write_snapshot(path, snapshot):
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(snapshot)
            stream.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign-dir", type=Path, default=CAMPAIGN_DIR)
    start = parser.add_mutually_exclusive_group()
    start.add_argument("--seed", type=int)
    start.add_argument("--resume", type=Path)
    parser.add_argument(
        "--save",
        type=Path,
        help="Update this snapshot after each resolved order",
    )
    args = parser.parse_args()
    path = args.save or args.resume
    try:
        local = LocalCrossroads(args.campaign_dir)
        session = (
            local.resume(args.resume.read_bytes())
            if args.resume is not None
            else local.create(args.seed if args.seed is not None else 0)
        )

        def emit(result):
            if path is not None:
                _write_snapshot(path, local.save(session))
            print(
                json.dumps(
                    {"order": result.order, **result.events, **result.state}
                )
            )

        if path is not None and args.resume is None:
            _write_snapshot(path, local.save(session))
        print(json.dumps({"kind": "ending", **play(session, on_update=emit)}))
    except (EOFError, KeyboardInterrupt):
        parser.exit(1, "Crossroads play aborted.\n")
    except (OSError, ValueError, SavedGameIncompatibleError) as error:
        parser.exit(1, f"Crossroads play failed: {error}\n")


if __name__ == "__main__":
    main()
