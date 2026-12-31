"""Read-only training, validation and held-out diagnostics for experiments."""

from statistics import mean

from .metrics import (
    objective_series, summarize_games, verify_objective_samples,
)


_RETURNS = {
    "base_return": "base_reward",
    "shaping_return": "shaping_reward",
    "return": "reward",
}
_ROLLING_METRICS = ("win", "length", "return")
_COMPLETED_OUTCOMES = {"win", "loss", "draw"}


def _completed_episodes(training):
    reward_steps = training.get("reward_steps")
    end_order = 0
    for episode in training["episodes"]:
        start_order = end_order
        end_order += episode["decisions"]
        if episode["outcome"] not in _COMPLETED_OUTCOMES:
            continue
        steps = (
            reward_steps[start_order:end_order]
            if reward_steps is not None else None
        )
        yield {
            "end_order": end_order,
            "win": int(episode["outcome"] == "win"),
            "length": episode["decisions"],
            **{
                metric: sum(step[field] for step in steps)
                if steps is not None else None
                for metric, field in _RETURNS.items()
            },
        }


def _episode_mean(episodes, metric):
    values = [episode[metric] for episode in episodes]
    return mean(values) if values and None not in values else None


def training_diagnostics(training, *, window):
    """Summarize a validated training log, even without reward records."""
    if type(window) is not int or window <= 0:
        raise ValueError("Training window must be a positive episode count")
    episodes = list(_completed_episodes(training))
    rolling = []
    for end in range(window, len(episodes) + 1):
        sample = episodes[end - window:end]
        rolling.append({
            "end_order": sample[-1]["end_order"],
            **{metric: _episode_mean(sample, metric)
               for metric in _ROLLING_METRICS},
        })
    return {
        "episodes": episodes,
        "completed": len(episodes),
        "wins": sum(episode["win"] for episode in episodes),
        "means": {metric: _episode_mean(episodes, metric)
                  for metric in ("length", *_RETURNS)},
        "optimizer_steps": training["optimizer_steps"],
        "candidate_steps": [row["steps"] for row in training["candidates"]],
        "rolling": rolling,
    }


def validation_diagnostics(freezes, *, opponent):
    """Build display rows from verified freezes without selecting a winner."""
    rows = []
    for run_id, freeze in freezes.items():
        for candidate in freeze["validation_ranking"]:
            stats = candidate["statistics"][opponent]
            identity = candidate["checkpoint"]
            rows.append({
                "run_id": run_id,
                "checkpoint": dict(identity),
                **stats,
                "mean_final_margin": (
                    stats["objective_margin_total"] / stats["games"]
                ),
                "selected": identity == freeze["checkpoint"],
            })
    return sorted(rows, key=lambda row: (
        -row["match_points_times_two"], -row["objective_margin_total"],
        row["checkpoint"]["steps"], row["run_id"],
    ))


def held_out_diagnostics(groups, *, scheduled):
    """Summarize verified games in caller-defined groups."""
    return {
        key: summarize_games(games, scheduled[key])
        for key, games in groups.items()
    }


def _verify_objective_horizon(game, horizon, objective_count):
    samples = game["objective_control"]
    cycles = [game["ending_turn"], *(sample["cycle"] for sample in samples)]
    if any(type(cycle) is not int or not 1 <= cycle <= horizon
           for cycle in cycles):
        raise ValueError(
            f"Objective ending or sample outside scenario horizon on "
            f"game seed {game['seed']}"
        )
    verify_objective_samples(game, objective_count)


def objective_diagnostics(games, *, objective_coords, horizon):
    """Report conditional cycle starts and one terminal sample per ending."""
    objective_count = len(objective_coords)
    for game in games:
        _verify_objective_horizon(game, horizon, objective_count)
    cycles = [
        row for row in objective_series(games, horizon=horizon)
        if row["boundary"] == "cycle_start"
    ]
    completed = [game for game in games if game["scores_final"]]
    ending_turns = [game["ending_turn"] for game in completed]
    airborne = (
        mean(sum(game["objective_control"][-1]["airborne_control"])
             for game in completed)
        if completed else None
    )
    return {
        "cycles": cycles,
        "terminal": {
            "games": len(completed),
            "early_endings": sum(turn < horizon for turn in ending_turns),
            "mean_ending_turn": mean(ending_turns) if ending_turns else None,
            "mean_objectives": (
                [objective_count - airborne, airborne]
                if airborne is not None else None
            ),
        },
    }
