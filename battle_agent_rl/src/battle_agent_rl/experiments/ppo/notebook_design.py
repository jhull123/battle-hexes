"""Resolve the run matrix and contrasts for a notebook weight comparison."""

from dataclasses import asdict, dataclass
from itertools import combinations
import re

from .config import CampaignConfig


def valid_run_id(value):
    return isinstance(value, str) and re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._-]*", value,
    ) is not None


@dataclass(frozen=True)
class Contrast:
    left_arm: str
    left_step: int
    right_arm: str
    right_step: int


@dataclass(frozen=True)
class WeightComparison:
    experiment_id: str
    configs: dict
    arms: dict
    model_seeds: tuple
    run_ids: dict
    steps: tuple
    contrasts: tuple

    def protocol(self):
        """Return the resolved protocol in its persisted JSON shape."""
        campaign = next(iter(self.configs.values())).protocol
        return {
            "experiment_id": self.experiment_id,
            "algorithm": campaign["algorithm"],
            "policy": campaign["policy"],
            "evaluation": {
                "opponent": "scripted-live", "epsilon": 0.0,
                "horizon": "full scenario", "validation": "scripted-only",
            },
            "runs": {
                run_id: {
                    "arm": arm, "config": self.configs[run_id].model_dump(),
                }
                for (arm, _), run_id in self.run_ids.items()
            },
            "fixed_steps": list(self.steps),
            "contrasts": [asdict(contrast) for contrast in self.contrasts],
        }

    def game_counts(self):
        return {
            "validation": sum(
                len(config.checkpoints()) * len(config.validation_seeds)
                for config in self.configs.values()
            ),
            "selected": sum(len(config.held_out_seeds)
                            for config in self.configs.values()),
            "fixed": sum(len(self.steps) * len(config.held_out_seeds)
                         for config in self.configs.values()),
        }


def _check_pools(model_seeds, training_pools):
    if (not model_seeds or len(set(model_seeds)) != len(model_seeds)
            or set(training_pools) != set(model_seeds)):
        raise ValueError("Declare one training pool per distinct model seed")
    used = set()
    for seed in model_seeds:
        pool = set(training_pools[seed])
        if used & pool:
            raise ValueError(f"Training pools overlap at model seed {seed}")
        used.update(pool)


def _arm_contrasts(arms, reference, extra_pairs, steps):
    if reference not in arms:
        raise ValueError("The reference arm must be configured")
    contrasts = [Contrast(arm, step, reference, step)
                 for arm in arms if arm != reference for step in steps]
    for (left, right), subset in extra_pairs.items():
        if left not in arms or right not in arms or left == right:
            raise ValueError(f"Invalid contrast arms: {left!r}, {right!r}")
        requested = steps if subset is None else tuple(subset)
        if (not requested or any(type(step) is not int for step in requested)
                or len(set(requested)) != len(requested)
                or not set(requested) <= set(steps)):
            raise ValueError(f"Invalid comparison steps: {left} minus {right}")
        contrasts.extend(Contrast(left, step, right, step)
                         for step in sorted(requested))
    return tuple(dict.fromkeys(contrasts))


def resolve_weight_comparison(experiment_id, template, *, arms, model_seeds,
                              training_pools, training, validation_seeds,
                              held_out_seeds, fixed_steps, reference,
                              extra_pairs):
    """Resolve the comparison from a pinned campaign and research inputs."""
    if not valid_run_id(experiment_id) or not arms or not all(
            valid_run_id(arm) for arm in arms):
        raise ValueError("Use nonempty, path-safe experiment and arm IDs")
    model_seeds = tuple(model_seeds)
    pools = {seed: list(pool) for seed, pool in training_pools.items()}
    _check_pools(model_seeds, pools)
    configs, run_ids = {}, {}
    validation_seeds = list(validation_seeds)
    held_out_seeds = list(held_out_seeds)
    for arm, weight in arms.items():
        for seed in model_seeds:
            run_id = f"{experiment_id}-{arm}-{seed}"
            configs[run_id] = CampaignConfig.model_validate({
                **template, **training, "model_seed": seed,
                "training_seeds": pools[seed],
                "validation_seeds": validation_seeds,
                "held_out_seeds": held_out_seeds,
                "objective_control_weight": weight,
            })
            run_ids[arm, seed] = run_id
    steps = tuple(fixed_steps)
    if (not steps or any(type(step) is not int for step in steps)
            or len(set(steps)) != len(steps)
            or any(not set(steps) <= set(config.checkpoints())
                   for config in configs.values())):
        raise ValueError("Fixed steps must be distinct planned checkpoints")
    steps = tuple(sorted(steps))
    contrasts = _arm_contrasts(arms, reference, extra_pairs, steps) + tuple(
        Contrast(arm, later, arm, earlier)
        for arm in arms for earlier, later in combinations(steps, 2)
    )
    return WeightComparison(experiment_id, configs, dict(arms), model_seeds,
                            run_ids, steps, contrasts)
