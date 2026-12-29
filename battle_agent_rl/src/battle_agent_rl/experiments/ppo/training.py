"""One masked training run with post-update checkpoint snapshots."""

from time import perf_counter

from battle_agent_rl.ppo.artifacts import digest, policy_digest, write_json
from battle_agent_rl.ppo.scenario_artifact import save_run
from battle_agent_rl.ppo.scenario_train import fit

from .config import ALGORITHM
from .store import PLAN_FORMAT_VERSION, candidate_path
from .training_evidence import validate_training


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
            episode_resets=env.episode_resets,
            campaign_training_seeds=config.training_seeds,
            training_reward=env.training_reward,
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
    curriculum = config.require_curriculum()
    if run.plan_format_version != PLAN_FORMAT_VERSION:
        raise ValueError("Training requires the current campaign plan format")
    reward = run.training_reward
    writer = CampaignSnapshots(run)
    model, env, recorder, changed = fit(
        config.model_seed, config.total_timesteps, config.n_steps,
        config.batch_size, task=run.task, curriculum=curriculum,
        episode_seed_at=config.training_seed_at,
        after_update=writer, algorithm_kwargs=ALGORITHM,
        objective_control_weight=reward.objective_control_weight,
        objective_security_weight=reward.objective_security_weight,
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
        "training_reward": env.training_reward.record(),
        "reward_steps": recorder.reward_steps,
    }
    validate_training(run, record)
    write_json(run.root / "training.json", record)
    return record
