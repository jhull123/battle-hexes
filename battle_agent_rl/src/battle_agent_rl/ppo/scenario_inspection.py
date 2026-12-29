"""Repeatable non-learning inspection; no Gym, Torch or trainer is imported."""

import argparse
from dataclasses import asdict
import json
import hashlib
import platform
import random
from pathlib import Path

import numpy as np

from .decision_audit import audit_decision
from .reward_shaping import RewardShaper, TrainingReward
from .scenario_controllers import CONTROLLER_IDS
from .scenario_environment import ScenarioEnvironment
from .scenario_task import ScenarioTask


def _state_record(env, transition):
    inputs = transition.observation
    return {
        "turn": env.game.turn_number,
        "positions": [u.get_coords() for u in env.binding.slots],
        **{key: inputs[key].tolist() for key in (
            "unit_status", "pending", "movement_remaining", "fire_flags",
            "scores", "objective_control", "reinforcement",
            "remaining_cycles")},
        "legal": np.flatnonzero(transition.legal_action_mask).tolist(),
    }


def _result_record(transition):
    info = transition.info
    return {
        **{key: info[key] for key in (
            "decision_count", "orders", "core_status", "core_reason",
            "winner", "outcome", "scores")},
        **({"scripted_openings": info["scripted_openings"]}
           if "scripted_openings" in info else {}),
        **{key: [asdict(event) for event in info[key]] for key in (
            "defensive_fire", "combats", "reinforcements")},
        "reward": transition.reward, "terminated": transition.terminated,
        "truncated": transition.truncated,
    }


def _configuration_record(env, seed, policy_seed, policy):
    task = env.task
    snapshot = json.dumps(task.scenario.model_dump(mode="json"),
                          sort_keys=True)
    return {
        "scenario": task.scenario_id,
        "scenario_version": task.scenario_version,
        "contract": task.contract, "learner_seat": task.learner_seat,
        "slot_ids": task.spec.slot_ids, "seed": seed,
        "policy_seed": policy_seed, "policy": policy,
        "opponent_policy": env.opponent_policy, "cycle_limit": env.cycle_limit,
        "scenario_horizon": task.spec.turn_limit,
        "scenario_digest": hashlib.sha256(snapshot.encode()).hexdigest(),
        "python": platform.python_version(), "numpy": np.__version__,
    }


def inspect(task, seed=0, policy="random", opponent_policy="random",
            cycle_limit=None, policy_seed=None, output=print, *,
            training_reward=None):
    """Print deterministic JSON lines with provenance and live events."""
    if policy not in CONTROLLER_IDS or opponent_policy not in CONTROLLER_IDS:
        raise ValueError("Inspection requires random, hold or scripted-live")
    policy_seed = seed if policy_seed is None else policy_seed
    learner_rng = random.Random(policy_seed)
    env = ScenarioEnvironment(task, cycle_limit, opponent_policy)

    def emit(kind, **values):
        output(json.dumps({"kind": kind, **values}, sort_keys=True))

    config = _configuration_record(env, seed, policy_seed, policy)
    shaper = None
    if training_reward is not None:
        shaper = RewardShaper(training_reward)
        config["training_reward"] = training_reward.record()
    emit("configuration", **config)
    transition = env.reset(seed, learner_policy=policy)
    audit_decision(env, transition)
    if shaper is not None:
        shaper.reset(transition, env)
    emit("reset", core_player_order=[p.name for p in env.game.players],
         **_result_record(transition))
    bound = len(task.spec.learner_ids) * env.cycle_limit
    while not env.done:
        if env.decision_count >= bound:
            raise AssertionError("Rollout exceeded derived order bound")
        action = env.choose_learner_action(learner_rng)
        emit("decision", decision=env.decision_count + 1, action=action,
             **_state_record(env, transition))
        transition = env.step(action)
        audit_decision(env, transition)
        record = _result_record(transition)
        if shaper is not None:
            record.update(shaper.step(
                transition, env, env.decision_count, action))
        emit("transition", **record)
    emit("ending", **{**_state_record(env, transition),
                      **_result_record(transition)})
    return transition


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--scenario-dir", type=Path)
    parser.add_argument("--learner-seat", type=int, choices=(0, 1),
                        required=True)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--policy-seed", type=int)
    parser.add_argument("--policy", choices=CONTROLLER_IDS,
                        default="random")
    parser.add_argument("--opponent-policy", choices=CONTROLLER_IDS,
                        default="random")
    parser.add_argument("--cycle-limit", type=int)
    parser.add_argument("--expect-ending", choices=("completed", "cutoff"))
    parser.add_argument("--objective-control-weight", type=float,
                        help="trace reward components using this weight")
    parser.add_argument("--objective-security-weight", type=float,
                        help="trace reward components using this weight")
    args = parser.parse_args()
    settings = None
    if (args.objective_control_weight is not None
            or args.objective_security_weight is not None):
        try:
            settings = TrainingReward(
                objective_control_weight=args.objective_control_weight or 0.0,
                objective_security_weight=args.objective_security_weight or 0,
            )
        except ValueError as error:
            parser.error(str(error))
    task = ScenarioTask.load(args.scenario, learner_seat=args.learner_seat,
                             scenario_dir=args.scenario_dir)
    final = inspect(task, args.seed, args.policy, args.opponent_policy,
                    args.cycle_limit, args.policy_seed,
                    training_reward=settings)
    ending = "completed" if final.terminated else "cutoff"
    if args.expect_ending and ending != args.expect_ending:
        parser.exit(1, f"Expected {args.expect_ending}, got {ending}\n")


if __name__ == "__main__":
    main()
