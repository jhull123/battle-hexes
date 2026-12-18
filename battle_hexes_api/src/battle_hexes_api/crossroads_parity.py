"""Compare evaluation and independent core play for the active checkpoint."""

import argparse
from collections import defaultdict
from dataclasses import asdict
import json
from pathlib import Path

import numpy as np

from battle_agent_rl.experiments.ppo.config import PPO
from battle_agent_rl.experiments.ppo.games import play_game
from battle_agent_rl.experiments.ppo.runtime import (
    configure_cpu,
    runtime_record,
)
from battle_agent_rl.ppo.artifacts import digest, policy_digest
from battle_agent_rl.ppo.crossroads_artifact import CAMPAIGN_DIR
from battle_agent_rl.ppo.crossroads_game import CrossroadsGame
from battle_agent_rl.ppo.scenario_controllers import (
    CONTROLLER_IDS,
    DEFAULT_SCRIPTED_OPENING,
    controller_action,
    scripted_openings,
    scripted_player_factory,
)
from battle_agent_rl.ppo.scenario_manifest import provenance_record

from .crossroads_local import LocalCrossroads, play_next


def _array_record(array):
    return {
        "shape": list(array.shape),
        "dtype": str(array.dtype),
        "values": array.tolist(),
    }


def prediction_record(inputs, mask, action):
    return {
        "observation": {
            key: _array_record(value) for key, value in inputs.items()
        },
        "mask": _array_record(mask),
        "action": action,
    }


class _RecordingPolicy:
    def __init__(self, policy):
        self.policy = policy
        self.predictions = []

    def predict(self, inputs, mask):
        action = self.policy.predict(inputs, mask)
        self.predictions.append(prediction_record(inputs, mask, action))
        return action


def _ordinary_game(local, seed, opponent, opening):
    factory = scripted_player_factory(
        local.task.learner_seat, None, opponent, seed, opening
    )
    session = CrossroadsGame.create(
        local.task, local.artifact, seed, airborne_factory=factory
    )
    opening_assignments = scripted_openings(session.game, seed, opening)
    opening_events = [
        asdict(event)
        for event in session.game.reinforcements_deployer.game_log
    ]

    def opponent_order(binding, pending):
        return controller_action(binding, pending, opponent, session.rng)

    trace, predictions = [], []
    events = defaultdict(list, reinforcements=opening_events)
    while not session.completed:
        before = session.state()
        update = play_next(session, opponent_order)
        if update.observation is not None:
            record = prediction_record(
                update.observation, update.mask, update.order["action"]
            )
            trace.append(_state_row(before, events, len(predictions), update))
            predictions.append(record)
            events = defaultdict(list)
        if update.order is not None:
            events["orders"].append(update.order)
        for name, values in update.events.items():
            events[name].extend(values)
    trace.append(_state_row(session.state(), events, len(predictions)))
    return trace, predictions, opening_assignments, session.policy_sha256


def _state_row(state, events, count, update=None):
    actor_independent = {
        k: v for k, v in state.items() if k not in ("actor", "phase")
    }
    outcome = None
    if state["core_status"] == "completed":
        outcome = {None: "draw", "Player 1": "loss", "Player 2": "win"}[
            state["winner"]
        ]
    result = {
        **actor_independent,
        "learner_orders": count,
        "outcome": outcome,
        "orders": events["orders"],
        "defensive_fire": events["defensive_fire"],
        "combats": events["combats"],
        "reinforcements": events["reinforcements"],
        "legal": np.flatnonzero(update.mask).tolist() if update else [],
    }
    if update:
        result["action"] = update.order["action"]
    return result


def _compare(label, actual, expected):
    if actual == expected:
        return
    if isinstance(actual, list) and isinstance(expected, list):
        for i, (left, right) in enumerate(zip(actual, expected)):
            if left != right:
                _compare(f"{label}[{i}]", left, right)
        raise ValueError(
            f"{label}: lengths differ ({len(actual)} vs {len(expected)})"
        )
    if (
        isinstance(actual, dict)
        and isinstance(expected, dict)
        and actual.keys() == expected.keys()
    ):
        for key in actual:
            if actual[key] != expected[key]:
                _compare(f"{label}.{key}", actual[key], expected[key])
    raise ValueError(f"{label}: {actual!r} != {expected!r}")


def _json_values(value):
    return json.loads(json.dumps(value))


def _pair(local, seed, opponent, identity):
    checkpoint = identity["checkpoint_sha256"]
    opening = DEFAULT_SCRIPTED_OPENING
    label = f"seed={seed} opponent={opponent}"

    policy, _ = local.artifact.load_policy(local.task, checkpoint)
    recording = _RecordingPolicy(policy)
    game, evaluation = play_game(
        local.task,
        seed,
        PPO,
        opponent,
        opening,
        policy=recording,
        checkpoint=checkpoint,
        audit=True,
    )
    ordinary, predictions, assignments, ordinary_weights = _ordinary_game(
        local, seed, opponent, opening
    )
    _compare(
        f"{label} ordinary trace vs evaluation",
        _json_values(ordinary),
        _json_values(evaluation),
    )
    _compare(
        f"{label} actual predictions", predictions, recording.predictions
    )
    _compare(
        f"{label} scripted openings",
        _json_values(assignments),
        _json_values(game["opening"]["scripted_assignments"]),
    )
    digests = [policy_digest(policy.model), ordinary_weights]
    _compare(
        f"{label} policy tensors after play",
        digests,
        [identity["policy_sha256"]] * 2,
    )
    verdict = {
        key: game[key]
        for key in (
            "seed",
            "opponent_policy",
            "learner_orders",
            "ending_turn",
            "scores",
            "winner",
            "core_reason",
        )
    }
    verdict.update(verdict="exact", policy_sha256_after=digests)
    return verdict, {
        "trace": ordinary,
        "predictions": predictions,
        "opening": game["opening"],
    }


def verify(campaign_dir, trace_path=None, *, serving=False, reference=None):
    local = LocalCrossroads(campaign_dir, serving=serving)
    paths = (
        "freeze.json",
        "selected/manifest.json",
        "selected/checkpoint.zip",
    )
    before = {name: digest(campaign_dir / name) for name in paths}
    freeze = json.loads((campaign_dir / "freeze.json").read_bytes())
    verdicts, traces = [], []
    for seed in (190000, 190001, 190002):
        for opponent in CONTROLLER_IDS:
            verdict, trace = _pair(
                local, seed, opponent, freeze["checkpoint"]
            )
            verdicts.append(verdict)
            if trace_path is not None or reference is not None:
                traces.append({**verdict, **trace})
    after = {name: digest(campaign_dir / name) for name in paths}
    _compare("frozen files after play", after, before)
    report = {
        "frozen_files_before": before,
        "frozen_files_after": after,
        "checkpoint": freeze["checkpoint"],
        "scenario": {
            "id": local.task.scenario_id,
            "version": local.task.scenario_version,
            "sha256": provenance_record(local.task)["sha256"],
        },
        "runtime": runtime_record(
            "crossroads_parity", include_revision=not serving,
        ),
        "pairs": verdicts,
    }
    full_report = {**report, "pairs": traces}
    if reference is not None:
        expected = json.loads(reference.read_bytes())
        for key in ("frozen_files_before", "checkpoint", "scenario", "pairs"):
            _compare(key, _json_values(full_report[key]), expected[key])
        report["matches_reference"] = True
    if trace_path is not None:
        with trace_path.open("x", encoding="utf-8") as stream:
            json.dump(full_report, stream)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign-dir", type=Path, default=CAMPAIGN_DIR)
    parser.add_argument(
        "--trace", type=Path, help="Write the full trace to a new JSON file"
    )
    parser.add_argument("--serving", action="store_true",
                        help="Use Crossroads serving runtime compatibility")
    parser.add_argument("--reference", type=Path,
                        help="Require equality with the x86_64 full trace")
    args = parser.parse_args()
    configure_cpu()
    print(json.dumps(verify(
        args.campaign_dir, args.trace, serving=args.serving,
        reference=args.reference,
    ), indent=2))


if __name__ == "__main__":
    main()
