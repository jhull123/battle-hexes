"""Strict paired contrasts of retained PPO evaluation records."""

from dataclasses import dataclass
from statistics import mean

from .metrics import bootstrap, matrix, objective_margin, verify_final_score


@dataclass(frozen=True)
class HeldOutReplicate:
    """A saved campaign plan and held-out rows for one trained policy."""

    plan: dict
    games: list


def _declared_seeds(seeds, kind):
    distinct = set(seeds)
    if not distinct or len(distinct) != len(seeds):
        raise ValueError(f"Need distinct, nonempty declared {kind} seeds")
    return distinct


def _evaluation_conditions(plan, game):
    config = plan["config"]
    protocol = plan["protocol"]
    # Version 1 already evaluated scripted movement at epsilon zero.
    epsilon = (0.0 if protocol["version"] == 1
               else protocol["training_opponent"]["evaluation_epsilon"])
    return {
        "scenario_id": config["scenario_id"],
        "scenario_sha256": config["scenario_sha256"],
        "evaluated_seat": config["learner_seat"],
        "evaluated_policy": game["evaluated_policy"],
        "opponent_policy": game["opponent_policy"],
        "cycle_limit": game["cycle_limit"],
        "scripted_opening": config["opponent_schedule"]["scripted_opening"],
        "evaluation_epsilon": epsilon,
    }


def _identity(game):
    artifact = game["artifact"]
    step = game["step"]
    digest = artifact["checkpoint_sha256"]
    if (step != artifact["steps"] or not digest
            or digest != game["checkpoint_sha256"]):
        raise ValueError(
            f"Inconsistent checkpoint identity on seed {game['seed']}"
        )
    return step, artifact


def _check_replicate_games(replicate, seeds, conditions, model_seed):
    games = replicate.games
    opponent = conditions["opponent_policy"]
    policy = conditions["evaluated_policy"]
    indexed, missing = matrix(games, sorted(seeds), (opponent,), (policy,))
    if missing:
        raise ValueError("Expected a completed final game per game seed")
    identity = _identity(games[0])
    for game in games:
        verify_final_score(game)
        if game["model_seed"] != model_seed:
            raise ValueError(f"Wrong model seed on game seed {game['seed']}")
        if _identity(game) != identity:
            raise ValueError(
                f"Mixed checkpoint identities on seed {game['seed']}"
            )
        for field in ("evaluated_seat", "cycle_limit"):
            if game[field] != conditions[field]:
                raise ValueError(f"Mismatched {field} on seed {game['seed']}")
    return {seed: indexed[seed, opponent, policy] for seed in sorted(seeds)}


def _index_replicates(left, right, model_seeds):
    indexed = {"left": {}, "right": {}}
    expected_seeds, expected_conditions = None, None
    for side, replicates in (("left", left), ("right", right)):
        for model_seed in sorted(model_seeds):
            replicate = replicates[model_seed]
            try:
                config = replicate.plan["config"]
                seeds = _declared_seeds(config["held_out_seeds"], "game")
                if config["model_seed"] != model_seed:
                    raise ValueError("Plan model seed differs from replicate")
                if not replicate.games:
                    raise ValueError("No held-out games for replicate")
                conditions = _evaluation_conditions(replicate.plan,
                                                    replicate.games[0])
                if expected_seeds is None:
                    expected_seeds, expected_conditions = seeds, conditions
                if seeds != expected_seeds:
                    raise ValueError("Declared game seed sets differ")
                for field, expected in expected_conditions.items():
                    if conditions[field] != expected:
                        raise ValueError(f"Mismatched evaluation {field}")
                indexed[side][model_seed] = _check_replicate_games(
                    replicate, seeds, conditions, model_seed,
                )
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError(
                    f"{side} model seed {model_seed}: {error}"
                ) from error
    return indexed, expected_conditions["evaluated_seat"]


def _paired_games(indexed, evaluated_seat):
    openings = {}
    for model_seed, left in indexed["left"].items():
        right = indexed["right"][model_seed]
        pairs = {}
        for seed, new in left.items():
            previous = right[seed]
            if evaluated_seat == 1:
                for side, game in (("left", new), ("right", previous)):
                    record = game.get("opening")
                    opening = (
                        record.get("first_seat")
                        if isinstance(record, dict) else None
                    )
                    if not isinstance(opening, dict) or openings.setdefault(
                        seed, opening,
                    ) != opening:
                        raise ValueError(
                            f"{side} model seed {model_seed}: fixed opponent "
                            f"opening differs or is missing on seed {seed}"
                        )
            new_win = int(new["outcome"] == "win")
            previous_win = int(previous["outcome"] == "win")
            pairs[seed] = {
                "win": new_win - previous_win,
                "margin": objective_margin(new) - objective_margin(previous),
            }
        yield model_seed, pairs


def _paired_effect(pairs, metric, scale):
    seeds = next(iter(pairs.values()))
    blocks = {seed: sum(games[seed][metric] for games in pairs.values())
              for seed in seeds}
    result = bootstrap(blocks, len(pairs))
    # Retain the notebook's scaling order for the reported estimate/endpoints.
    factor = scale / result["denominator"]
    per_model = {seed: scale * mean(game[metric] for game in games.values())
                 for seed, games in pairs.items()}
    return {
        "estimate": factor * sum(blocks.values()),
        "interval": tuple(factor * total for total in result["interval_sums"]),
        "model_seed_range": (min(per_model.values()), max(per_model.values())),
        "by_model_seed": per_model,
    }


def paired_comparison(left, right, *, model_seeds):
    """Compare model-seed mappings without dropping any declared pairs."""
    expected = _declared_seeds(model_seeds, "model")
    for side, replicates in (("left", left), ("right", right)):
        if replicates.keys() != expected:
            raise ValueError(
                f"{side} replicate keys differ from declared model seeds: "
                f"missing {sorted(expected - replicates.keys())}, "
                f"extra {sorted(replicates.keys() - expected)}"
            )
    indexed, seat = _index_replicates(left, right, expected)
    pairs = dict(_paired_games(indexed, seat))
    return {
        "pairs": pairs,
        "model_count": len(pairs),
        "block_count": len(next(iter(pairs.values()))),
        "win": _paired_effect(pairs, "win", 100),
        "margin": _paired_effect(pairs, "margin", 1),
    }


def fixed_replicates(design, fixed):
    """Group verified fixed games by arm, recorded step and model seed."""
    groups = {}
    for (arm, model_seed), run_id in design.run_ids.items():
        if run_id not in fixed:
            continue
        record = fixed[run_id]
        by_step = {}
        for game in record["games"]:
            by_step.setdefault(game["step"], []).append(game)
        for step, games in by_step.items():
            groups.setdefault((arm, step), {})[model_seed] = HeldOutReplicate(
                record["plan"], games,
            )
    return groups


def weight_contrasts(design, groups):
    """Report complete contrasts and identify missing replicates."""
    results, pending = {}, {}
    for contrast in design.contrasts:
        sides = ((contrast.left_arm, contrast.left_step),
                 (contrast.right_arm, contrast.right_step))
        left, right = (groups.get(side, {}) for side in sides)
        missing = [(arm, step, seed)
                   for (arm, step), group in zip(sides, (left, right))
                   for seed in design.model_seeds if seed not in group]
        if missing:
            pending[contrast] = missing
        else:
            results[contrast] = paired_comparison(
                left, right, model_seeds=design.model_seeds,
            )
    return results, pending
