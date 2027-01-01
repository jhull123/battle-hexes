"""Read-only training, validation and held-out diagnostics for experiments."""

from bisect import bisect_left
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
_PROVENANCE_FIELDS = (
    "git_commit", "git_dirty", "architecture", "versions", "dependencies",
    "torch_build", "torch_threads", "torch_interop_threads",
    "torch_deterministic", "environment",
)


def provenance_diagnostics(records):
    """Describe saved source/runtime differences without gating analysis."""
    reference_run, reference = next(
        ((name, records[name]["train"]) for name in sorted(records)
         if isinstance(records[name].get("train"), dict)),
        (None, None),
    )
    stages = []
    for name, run in records.items():
        for stage, runtime in run.items():
            available = isinstance(runtime, dict)
            runtime = runtime if available else {}
            changes = [
                key for key in _PROVENANCE_FIELDS
                if runtime.get(key) != reference.get(key)
            ] if available and reference is not None else []
            stages.append({
                "run": name, "stage": stage,
                "source revision": runtime.get("git_commit"),
                "working tree modified": runtime.get("git_dirty"),
                "provenance available": available,
                "differences": changes,
            })
    return {"reference_run": reference_run, "stages": stages}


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


def _interpolated_window(curve, end_orders, order):
    right = bisect_left(end_orders, order)
    if order == end_orders[right]:
        return curve[right]
    left = right - 1
    span = end_orders[right] - end_orders[left]
    fraction = (order - end_orders[left]) / span
    return {
        metric: (curve[left][metric] + fraction
                 * (curve[right][metric] - curve[left][metric]))
        if None not in (curve[left][metric], curve[right][metric]) else None
        for metric in _ROLLING_METRICS
    }


def mean_training_curve(curves, *, orders):
    """Average rolling windows equally across seeds on a shared order grid."""
    if not curves or any(not curve for curve in curves):
        return []
    end_orders = [[row["end_order"] for row in curve] for curve in curves]
    start = max(points[0] for points in end_orders)
    stop = min(points[-1] for points in end_orders)
    result = []
    for order in orders:
        if not start <= order <= stop:
            continue
        windows = [_interpolated_window(curve, points, order)
                   for curve, points in zip(curves, end_orders, strict=True)]
        result.append({
            "end_order": order,
            **{metric: _episode_mean(windows, metric)
               for metric in _ROLLING_METRICS},
        })
    return result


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


def objective_diagnostics(games, *, objective_coords, horizon):
    """Report conditional cycle starts and one terminal sample per ending."""
    objective_count = len(objective_coords)
    for game in games:
        verify_objective_samples(game, objective_count, horizon=horizon)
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
