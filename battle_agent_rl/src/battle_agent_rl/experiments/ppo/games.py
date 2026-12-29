"""Play and audit one structural scenario game; never train or score it."""

from dataclasses import asdict
import hashlib
import random

import numpy as np

from .config import PPO, RANDOM_SEED_DOMAIN
from .movement_audit import movement_boundary
from battle_agent_rl.ppo.decision_audit import audit_decision
from battle_agent_rl.ppo.scenario_environment import ScenarioEnvironment


_EVENTS = ("defensive_fire", "combats", "reinforcements")


def evaluated_seed(game_seed, seat):
    key = f"{RANDOM_SEED_DOMAIN}:{game_seed}:{seat}".encode("ascii")
    return int.from_bytes(hashlib.sha256(key).digest(), "big")


def play_game(task, seed, evaluated, opponent, opening, *,
              policy=None, checkpoint=None, cycle_limit=None, audit=False,
              observe_boundary=None, audit_movement=False):
    if evaluated == PPO and (policy is None or checkpoint is None):
        raise ValueError("PPO evaluation needs a bound policy and checkpoint")
    if evaluated != PPO and (policy is not None or checkpoint is not None):
        raise ValueError("Baseline evaluation cannot use a PPO checkpoint")
    phases = []

    def observe_movement(binding, boundary):
        phases.append(movement_boundary(binding, boundary))

    env = ScenarioEnvironment(
        task, cycle_limit, opponent, observe_boundary=observe_boundary,
        observe_learner_movement=observe_movement
        if audit and audit_movement else None,
    )
    state = env.reset(seed, learner_policy=None if policy else evaluated,
                      scripted_opening=opening)
    assignments = state.info.get("scripted_openings", [])
    rng_seed = (evaluated_seed(seed, task.learner_seat)
                if evaluated == "random" else None)
    rng = random.Random(rng_seed) if rng_seed is not None else None
    trace, opening_orders = [], []
    bound = len(task.spec.learner_ids) * env.cycle_limit
    while True:
        _collect_opening(env, state, opening_orders)
        if audit:
            trace.append(_trace_state(env, state))
        if env.done:
            break
        if env.decision_count >= bound:
            raise RuntimeError("Evaluation exceeded the derived order bound")
        action = (env.choose_learner_action(rng) if policy is None else
                  policy.predict(state.observation, state.legal_action_mask))
        if audit:
            trace[-1]["action"] = int(action)
        state = env.step(action)
    row = _game_record(env, state, seed, evaluated, opponent, checkpoint)
    row.update(opening=_opening_record(env, assignments, opening_orders),
               evaluated_policy_seed=rng_seed)
    if audit and audit_movement:
        return row, {"transitions": trace, "learner_movement": phases}
    return row, trace if audit else None


def _collect_opening(env, state, orders):
    seat_zero_role = "opponent" if env.task.learner_seat else "learner"
    orders.extend(o for o in state.info["orders"]
                  if o["turn_number"] == 1 and o["role"] == seat_zero_role)


def _opening_record(env, assignments, orders):
    game = env.game
    first = game.players[0].name
    return {
        "scripted_assignments": assignments,
        "first_seat": {
            "orders": orders,
            "scripted_opening": next(
                (r for r in assignments if r["seat"] == 0), None),
            "defensive_fire": _first_side_events(game.defensive_fire_log,
                                                 first),
            "combats": _first_side_events(game.combat_log, first),
            "reinforcements": [asdict(e) for e in
                               game.reinforcements_deployer.game_log
                               if e.turn_number == 1],
        },
    }


def _first_side_events(events, player):
    return [asdict(e) for e in events
            if e.turn_number == 1 and e.player_name == player]


def _game_record(env, state, seed, evaluated, opponent, checkpoint):
    info = state.info
    seat = env.task.learner_seat
    policies = (evaluated, opponent) if seat == 0 else (opponent, evaluated)
    return {
        "seed": seed, "evaluated_policy": evaluated,
        "opponent_policy": opponent, "evaluated_seat": seat,
        "seats": [{"seat": i, "player": player.name,
                   "factions": [f.name for f in player.factions],
                   "policy": policies[i]}
                  for i, player in enumerate(env.game.players)],
        "checkpoint_sha256": checkpoint, "outcome": info["outcome"],
        "core_status": info["core_status"], "core_reason": info["core_reason"],
        "winner": info["winner"], "ending_turn": info["turn_number"],
        "learner_orders": info["decision_count"], "scores": info["scores"],
        "scores_final": state.terminated, "cycle_limit": env.cycle_limit,
        "cutoff_reason": "external cycle limit" if state.truncated else None,
    }


def _trace_state(env, state):
    audit_decision(env, state)
    info = state.info
    return {
        "turn": info["turn_number"], "learner_orders": info["decision_count"],
        "scores": info["scores"], "outcome": info["outcome"],
        "core_status": info["core_status"], "core_reason": info["core_reason"],
        "winner": info["winner"], "orders": info["orders"],
        "legal": np.flatnonzero(state.legal_action_mask).tolist(),
        **{key: [asdict(event) for event in info[key]] for key in _EVENTS},
    }
