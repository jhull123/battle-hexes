"""Non-learning scenario environment: live orders, core turns and endings."""

from dataclasses import dataclass, replace
import random

from battle_hexes_core.game.live_turn import apply_live_plan, finish_side
from battle_hexes_core.scoring.objective_scorer import ObjectiveScorer

from .decision_actions import (
    action_mask, action_plan, pending_at_movement_start,
)
from .decision_binding import bind_decision
from .decision_observation import observation
from .scenario_controllers import (
    DEFAULT_SCRIPTED_OPENING, controller_action, scripted_openings,
    scripted_player_factory,
    validate_controller,
)


@dataclass(frozen=True)
class Transition:
    observation: dict
    legal_action_mask: tuple[bool, ...]
    reward: int
    terminated: bool
    truncated: bool
    info: dict


class ScenarioEnvironment:
    """Scenario facts come from a task; its explicit seat selects the learner.

    Every active return is a learner movement decision. Internal empty turns
    use the same phase workflow as ordered turns, without a synthetic action.
    One seeded RNG is shared by core and a random opponent, never the learner.
    An optional opponent controller(binding, pending_ids) supplies one explicit
    order at a time; waiting for human input preserves execution semantics.
    An optional boundary observer reads the binding at first-seat movement
    entry and at core completion, before the environment returns to its caller.
    A learner movement observer sees phase entry and the resolved board before
    automatic combat or turn advancement, including phases with no orders.
    """

    def __init__(self, task, cycle_limit=None, opponent_policy="random", *,
                 observe_boundary=None, observe_learner_movement=None):
        horizon = task.spec.turn_limit
        if cycle_limit is None:
            cycle_limit = horizon
        if type(cycle_limit) is not int or not 1 <= cycle_limit <= horizon:
            raise ValueError(f"cycle_limit must be between 1 and {horizon}")
        validate_controller(opponent_policy)
        self.task = task
        self.cycle_limit = cycle_limit
        self.opponent_policy = opponent_policy
        self._observe_boundary = observe_boundary
        self._observe_learner_movement = observe_learner_movement
        self.game = None
        self.done = False

    def reset(self, seed=None, *, opponent_policy=None, learner_policy=None,
              scripted_opening=DEFAULT_SCRIPTED_OPENING, opponent_epsilon=0.0):
        """Start an episode, optionally selecting its live controllers."""
        self._create_episode(seed, learner_policy, opponent_policy,
                             scripted_opening, opponent_epsilon)
        opening = scripted_openings(self.game, seed, scripted_opening)
        self.learner = self.binding.learner
        spec = self.task.spec
        self.opponent_binding = bind_decision(self.game, replace(
            spec, learner_seat=1 - spec.learner_seat,
            learner_ids=spec.opponent_ids, opponent_ids=spec.learner_ids))
        self.pending = set()
        self._turn_key = None
        self.decision_count = 0
        self.done = False
        ObjectiveScorer().recalculate_scenario_victory(self.game)
        orders = []
        self._advance(orders)
        # Opening fire/combat and any initial deployment belong to reset.
        transition = self._transition((0, 0, 0), orders)
        if opening:
            transition.info["scripted_openings"] = opening
        return transition

    def _create_episode(self, seed, learner_policy, opponent_policy, opening,
                        opponent_epsilon):
        opponent = (self.opponent_policy if opponent_policy is None
                    else opponent_policy)
        validate_controller(opponent)
        if learner_policy is not None:
            validate_controller(learner_policy)
        factory = scripted_player_factory(
            self.task.learner_seat, learner_policy, opponent, seed, opening,
            opponent_epsilon=opponent_epsilon,
        )
        self._opponent_override = opponent_policy
        self.learner_policy = learner_policy
        self.seed = seed
        self.rng = random.Random(seed)
        self.binding = self.task.create_game(self.rng, player_factory=factory)
        self.game = self.binding.game

    def choose_learner_action(self, rng=None):
        """Ask the episode's learner controller; apply only through step."""
        if self.game is None or self.done or self.learner_policy is None:
            raise RuntimeError("No active learner controller")
        return controller_action(
            self.binding, self.pending, self.learner_policy, rng,
        )

    def step(self, action):
        if self.game is None or self.done:
            raise RuntimeError("Reset before stepping")
        # Validation is read-only, including core path/budget validation. No
        # counters, pending IDs, event offsets or RNG advance on invalid input.
        _, plan = action_plan(self.binding, self.pending, action)
        offsets = self._event_offsets()
        orders = [self._order_record(self.binding, action, plan)]
        observer = self._observe_learner_movement
        apply_live_plan(self.game, plan, self.pending, self.rng,
                        finish_when_spent=observer is None)
        if observer is not None and (not self.pending
                                     or self.game.current_phase is None):
            observer(self.binding, "end")
        self.decision_count += 1
        self._advance(orders)
        return self._transition(offsets, orders)

    def action_masks(self):
        if self.game is None:
            raise RuntimeError("Reset before requesting masks")
        return action_mask(self.binding, self.pending, active=not self.done)

    def _advance(self, orders):
        while True:
            if self.game.finalize_completed_phase():
                self.done = True
                if self._observe_boundary is not None:
                    self._observe_boundary(self.binding, "terminal")
            elif self.game.turn_number > self.cycle_limit:
                # Core's wrap (including arrival) is retained, but the next
                # first-seat turn must not act. Core completion wins this race.
                self.done = True
            if self.done:
                self.pending.clear()
                return
            binding = (self.binding if self.game.current_player is self.learner
                       else self.opponent_binding)
            key = (self.game.turn_number, self.game.current_player)
            if key != self._turn_key:
                if (self._observe_boundary is not None
                        and self.game.current_player is self.game.players[0]
                        and self.game.current_phase == "movement"):
                    self._observe_boundary(self.binding, "cycle_start")
                self.pending = set(pending_at_movement_start(binding))
                self._turn_key = key
                observer = self._observe_learner_movement
                if (observer is not None and binding is self.binding
                        and self.game.current_phase == "movement"):
                    observer(binding, "start")
                    if not self.pending:
                        observer(binding, "end")
            if not self.pending:
                finish_side(self.game, self.rng)
            elif binding is self.binding:
                return
            else:
                self._opponent_order(binding, orders)

    def _opponent_order(self, binding, orders):
        # An explicit-order controller may block awaiting human input. It uses
        # exactly the substitute controller's conversion/execution path.
        policy = (self.opponent_policy if self._opponent_override is None
                  else self._opponent_override)
        action = controller_action(binding, self.pending, policy, self.rng)
        _, plan = action_plan(binding, self.pending, action)
        orders.append(self._order_record(binding, action, plan))
        apply_live_plan(self.game, plan, self.pending, self.rng)

    def _order_record(self, binding, action, plan):
        return {"role": "learner" if binding is self.binding else "opponent",
                "turn_number": self.game.turn_number,
                "action": int(action), "unit_id": plan.unit.id,
                "path": tuple((h.row, h.column) for h in plan.path)}

    def _event_offsets(self):
        return (len(self.game.defensive_fire_log), len(self.game.combat_log),
                len(self.game.reinforcements_deployer.game_log))

    def _transition(self, offsets, orders):
        status = self.game.get_game_status()
        completed = status.state == "completed"
        outcome = "cutoff" if self.done else None
        if completed:
            outcome = ("draw" if status.winner_player_name is None else
                       "win" if status.winner_player_name == self.learner.name
                       else "loss")
        inputs = observation(self.binding, self.pending, active=not self.done)
        mask = self.action_masks()
        if not self.done and not mask.any():
            raise RuntimeError("Active learner has no legal action")
        fire, combat, arrival = offsets
        return Transition(
            inputs, mask, {"win": 1, "loss": -1}.get(outcome, 0),
            completed, self.done and not completed,
            {"outcome": outcome, "core_status": status.state,
             "core_reason": status.reason, "winner": status.winner_player_name,
             "scores": inputs["scores"].tolist(),
             "turn_number": self.game.turn_number,
             "decision_count": self.decision_count,
             "orders": tuple(orders),
             "defensive_fire": tuple(self.game.defensive_fire_log[fire:]),
             "combats": tuple(self.game.combat_log[combat:]),
             "reinforcements": tuple(
                 self.game.reinforcements_deployer.game_log[arrival:])})
