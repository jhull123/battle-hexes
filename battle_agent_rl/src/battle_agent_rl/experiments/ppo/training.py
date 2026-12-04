"""One masked training run, checkpoint cadence and reset-log validation."""

from collections import Counter
import json
from time import perf_counter

from battle_agent_rl.ppo.artifacts import digest, policy_digest, write_json
from .config import ALGORITHM
from .store import candidate_path
from battle_agent_rl.ppo.multi_unit_train import fit
from battle_agent_rl.ppo.playable_artifact import save_run


class CampaignSnapshots:
    def __init__(self, run):
        self.run = run
        self.steps = set(run.config.checkpoints())
        self.entries = []

    def __call__(self, model, env, recorder):
        steps = model.num_timesteps
        if steps not in self.steps:
            return
        weights = policy_digest(model)
        if (weights == recorder.initial_policy_digest
                or not recorder.optimizer_steps
                or recorder.legal_actions != steps):
            raise RuntimeError("Candidate has no legal post-update weights")
        path = candidate_path(steps)
        config = self.run.config
        directory = self.run.root / path
        manifest = save_run(
            directory, model, seed=config.model_seed, task=self.run.task,
            total_timesteps=config.total_timesteps, n_steps=config.n_steps,
            batch_size=config.batch_size, episode_seeds=env.episode_seeds,
            outcomes=dict(recorder.outcomes), changed=True,
            optimizer_updates=recorder.optimizer_steps,
            opponent_policy=config.opponent_schedule.model_dump(),
        )
        self.entries.append({
            "path": path, "steps": steps, "rollouts": steps // config.n_steps,
            "manifest_sha256": digest(directory / "manifest.json"),
            "checkpoint_sha256": manifest["checkpoint"]["sha256"],
            "policy_sha256": weights,
            "optimizer_steps": recorder.optimizer_steps,
            "reset_count": len(env.episode_seeds),
        })


def train_campaign(run):
    start = perf_counter()
    config = run.config
    writer = CampaignSnapshots(run)
    model, env, recorder, changed = fit(
        config.model_seed, config.total_timesteps, config.n_steps,
        config.batch_size, task=run.task, episode_plan=config.episode,
        after_update=writer, algorithm_kwargs=ALGORITHM,
    )
    record = {
        "plan_sha256": run.plan_sha256, "seconds": perf_counter() - start,
        "initial_policy_sha256": recorder.initial_policy_digest,
        "parameters_changed": changed,
        "optimizer_steps": recorder.optimizer_steps,
        "collected_steps": model.num_timesteps,
        "accepted_orders": recorder.legal_actions,
        "completed_rollouts": model.num_timesteps // config.n_steps,
        "actions": recorder.actions, "episodes": env.episodes,
        "outcomes": dict(recorder.outcomes), "candidates": writer.entries,
    }
    _validate_training(run, record)
    write_json(run.root / "training.json", record)
    return record


def read_training(run):
    path = run.root / "training.json"
    if not path.is_file():
        raise ValueError("Campaign training is not complete")
    record = json.loads(path.read_text(encoding="utf-8"))
    _validate_training(run, record)
    return record


def _validate_resets(config, episodes):
    if not episodes or len(episodes) > config.total_timesteps + 1:
        raise ValueError("Invalid training reset count")
    for ordinal, row in enumerate(episodes):
        seed, opponent, _ = config.episode(ordinal)
        outcome, decisions = row["outcome"], row["decisions"]
        if (row["seed"] != seed or row["opponent"] != opponent
                or type(decisions) is not int or decisions < 0
                or outcome not in (None, "win", "loss", "draw")
                or (outcome is None and ordinal != len(episodes) - 1)
                or (outcome is not None and decisions == 0)):
            raise ValueError("Actual training resets violate the schedule")


def _validate_training(run, record):
    config = run.config
    budget = config.total_timesteps
    episodes, candidates = record["episodes"], record["candidates"]
    _validate_resets(config, episodes)
    outcomes = Counter(e["outcome"] for e in episodes if e["outcome"])
    if (record["plan_sha256"] != run.plan_sha256
            or not record["parameters_changed"]
            or record["optimizer_steps"] < 1
            or record["collected_steps"] != budget
            or record["accepted_orders"] != budget
            or record["completed_rollouts"] != budget // config.n_steps
            or len(record["actions"]) != budget
            or sum(e["decisions"] for e in episodes) != budget
            or outcomes != record["outcomes"]
            or [entry["steps"] for entry in candidates] != config.checkpoints()
            or candidates[-1]["reset_count"] != len(episodes)
            or candidates[-1]["optimizer_steps"] != record["optimizer_steps"]):
        raise ValueError("Training evidence does not match the campaign")
    previous_updates = 0
    for entry in candidates:
        if (entry["path"] != candidate_path(entry["steps"])
                or entry["rollouts"] != entry["steps"] // config.n_steps
                or entry["policy_sha256"] == record["initial_policy_sha256"]
                or entry["optimizer_steps"] <= previous_updates
                or not 1 <= entry["reset_count"] <= len(episodes)):
            raise ValueError("Invalid post-update checkpoint evidence")
        previous_updates = entry["optimizer_steps"]


def check_checkpoint_resets(identity, manifest, record):
    training = manifest["training"]
    episodes = record["episodes"][:identity["reset_count"]]
    if (training["episode_seeds"] != [e["seed"] for e in episodes]
            or training["optimizer_updates"] != identity["optimizer_steps"]):
        raise ValueError("Checkpoint disagrees with actual training resets")
