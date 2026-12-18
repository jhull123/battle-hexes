"""Ordinary core-game live orders for Human Airborne and frozen Wehrmacht."""

from dataclasses import asdict, dataclass, replace
import random

import numpy as np

from battle_hexes_core.game.player import PlayerType
from battle_hexes_core.scoring.objective_scorer import ObjectiveScorer

from .artifacts import policy_digest
from .decision_actions import (
    action_mask,
    action_plan,
    pending_at_movement_start,
)
from .decision_binding import bind_decision
from .decision_observation import observation
from .live_turn import apply_live_plan, close_movement, end_side, finish_side
from .local_player import LocalPlayer


class CrossroadsPpoPlayer(LocalPlayer):
    def __init__(self, name):
        super().__init__(name, PlayerType.CPU)

    def movement(self):
        raise RuntimeError("Crossroads PPO requires one live order at a time")


class CheckpointUnavailable(ValueError):
    """The game-bound checkpoint could not be loaded for prediction."""


@dataclass(frozen=True)
class OrderResult:
    order: dict | None
    events: dict
    state: dict
    observation: dict | None = None
    mask: np.ndarray | None = None
    plan: object = None


class CrossroadsGame:
    @classmethod
    def create(cls, task, artifact, seed, *, airborne_factory=None):
        """Start from the verified scenario source used to load the policy."""
        policy, manifest = artifact.load_policy(task)
        rng = random.Random(seed)

        def player_for_seat(seat, name):
            if seat == 1:
                return CrossroadsPpoPlayer(name)
            return airborne_factory(seat, name) if airborne_factory else None

        game = task.create_game(rng, player_factory=player_for_seat).game
        ObjectiveScorer().recalculate_scenario_victory(game)
        game.finalize_completed_phase()
        session = cls._bind(
            game, task, artifact, manifest["checkpoint"]["sha256"], rng
        )
        session._start_movement()
        session._policy = policy
        return session

    @classmethod
    def _bind(cls, game, task, artifact, checkpoint_digest, rng):
        """Bind core state constructed from the verified scenario source."""
        if (
            game.scenario_id != task.scenario_id
            or game.scenario_version != task.scenario_version
            or not 1 <= game.turn_number <= task.spec.turn_limit
        ):
            raise ValueError("Incompatible frozen Crossroads game")
        if len(game.players) != 2:
            raise ValueError("Frozen Crossroads requires two core players")
        player = game.players[1]
        if (
            not isinstance(player, CrossroadsPpoPlayer)
            or task.learner_seat != 1
        ):
            raise ValueError(
                "Frozen Crossroads PPO must be the second core player"
            )
        self = cls()
        self._game = game
        self._wehrmacht = task.bind_game(game, learner=player)
        spec = task.spec
        self.airborne = bind_decision(
            game,
            replace(
                spec,
                learner_seat=0,
                learner_ids=spec.opponent_ids,
                opponent_ids=spec.learner_ids,
            ),
        )
        self.task = task
        self._artifact = artifact
        self._checkpoint_digest = checkpoint_digest
        self._rng = rng
        self._pending = set()
        self._movement_turn = game.turn_number
        self._movement_actor = game.current_player
        self._policy = None
        return self

    @classmethod
    def _restore_hydrated(cls, game, task, artifact, *,
                          checkpoint_digest, pending, rng):
        """Reconnect state only after the codec validates and hydrates it."""
        session = cls._bind(game, task, artifact, checkpoint_digest, rng)
        game.defensive_fire_resolver.rng = rng
        session._pending.update(pending)
        return session

    @property
    def game(self):
        return self._game

    @property
    def checkpoint_digest(self):
        return self._checkpoint_digest

    @property
    def rng(self):
        return self._rng

    @property
    def policy_sha256(self):
        return policy_digest(self._policy.model) if self._policy else None

    @property
    def pending(self):
        binding = self._active_binding()
        return (
            tuple(
                unit_id
                for unit_id in binding.spec.learner_ids
                if unit_id in self._pending
            )
            if binding
            else ()
        )

    def _active_binding(self):
        if self.game.current_phase != "movement" or self.completed:
            return None
        for binding in (self.airborne, self._wehrmacht):
            if self.game.current_player is binding.learner:
                return binding
        raise RuntimeError("Unexpected Crossroads current player")

    @property
    def completed(self):
        return self.game.get_game_status().state == "completed"

    def _start_movement(self):
        binding = self._active_binding()
        self._pending = (
            set(pending_at_movement_start(binding)) if binding else set()
        )
        self._movement_turn = self.game.turn_number
        self._movement_actor = self.game.current_player

    def submit_airborne_order(self, action):
        self._require_orders(self.airborne)
        return self._apply(self.airborne, action)

    def move_airborne(self, unit_id, destination):
        """Apply a browser order without automatically closing movement."""
        self._require_orders(self.airborne)
        spec = self.airborne.spec
        row, column = destination
        rows, columns = spec.board_size
        if not (0 <= row < rows and 0 <= column < columns):
            raise ValueError("Destination is outside the board")
        slot = spec.learner_ids.index(unit_id)
        action = slot * spec.cells + row * columns + column
        _, plan = action_plan(self.airborne, self._pending, action)
        resolution = self._resolve(
            self.airborne, plan, finish_when_spent=False,
        )
        return plan, resolution

    def close_airborne_movement(self):
        close_movement(self.game)
        self._start_movement()

    def end_airborne_turn(self):
        end_side(self.game)
        self._start_movement()

    @property
    def ppo_movement(self):
        return self._active_binding() is self._wehrmacht

    def play_ppo_order(self):
        self._require_orders(self._wehrmacht)
        inputs = observation(self._wehrmacht, self._pending)
        mask = action_mask(self._wehrmacht, self._pending)
        if self._policy is None:
            try:
                self._policy, _ = self._artifact.load_policy(
                    self.task, self.checkpoint_digest,
                )
            except (ValueError, ImportError) as error:
                raise CheckpointUnavailable(str(error)) from error
        action = self._policy.predict(inputs, mask)
        return self._apply(self._wehrmacht, action, inputs, mask)

    def _require_orders(self, binding):
        if (
            self._active_binding() is not binding
            or not self._pending
            or self.game.turn_number != self._movement_turn
            or self.game.current_player is not self._movement_actor
        ):
            raise RuntimeError(
                "Live order requires active movement with pending units"
            )

    def advance_without_order(self):
        """Advance an empty movement phase or a saved post-movement phase."""
        if self.completed or self._pending:
            raise RuntimeError(
                "Cannot advance while orders are pending or play is complete"
            )
        offsets = self._event_offsets()
        finish_side(self.game, self.rng)
        self.game.finalize_completed_phase()
        self._start_movement()
        return OrderResult(None, self._events(offsets), self.state())

    def _apply(self, binding, action, inputs=None, mask=None):
        _, plan = action_plan(binding, self._pending, action)
        offsets = self._event_offsets()
        order = {
            "role": "opponent" if binding is self.airborne else "learner",
            "turn_number": self.game.turn_number,
            "action": int(action),
            "unit_id": plan.unit.id,
            "path": tuple((tile.row, tile.column) for tile in plan.path),
        }
        self._resolve(binding, plan)
        return OrderResult(
            order, self._events(offsets), self.state(), inputs, mask, plan
        )

    def _resolve(self, binding, plan, *, finish_when_spent=True):
        resolution = apply_live_plan(
            self.game, plan, self._pending, self.rng,
            finish_when_spent=finish_when_spent,
        )
        resolution.game_status = self.game.get_game_status()
        if self.completed or self._active_binding() is not binding:
            self._start_movement()
        return resolution

    def state(self):
        status = self.game.get_game_status()
        actor = self.game.current_player
        return {
            "turn": self.game.turn_number,
            "core_status": status.state,
            "core_reason": status.reason,
            "winner": status.winner_player_name,
            "scores": [
                self.game.score_tracker.get_score(p)
                for p in reversed(self.game.players)
            ],
            "actor": actor.name if actor else None,
            "phase": self.game.current_phase,
        }

    def _histories(self):
        return {
            "defensive_fire": self.game.defensive_fire_log,
            "combats": self.game.combat_log,
            "reinforcements": self.game.reinforcements_deployer.game_log,
        }

    def _event_offsets(self):
        return {key: len(events) for key, events in self._histories().items()}

    def _events(self, offsets):
        return {
            key: [asdict(e) for e in events[offsets[key]:]]
            for key, events in self._histories().items()
        }
