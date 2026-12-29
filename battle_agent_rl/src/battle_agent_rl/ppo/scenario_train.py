"""Bounded scenario masked-PPO trainer."""

import argparse
from collections import Counter
from pathlib import Path

from sb3_contrib import MaskablePPO
from stable_baselines3.common.callbacks import BaseCallback

from .artifacts import policy_digest, write_json
from .episode_schedule import (
    DEFAULT_CURRICULUM, DEFAULT_EPSILON_DECAY_STEPS, DEFAULT_EPSILON_END,
    DEFAULT_EPSILON_START, OpponentCurriculum,
)
from .scenario_artifact import save_run
from .reward_shaping import DEFAULT_GAMMA, TrainingReward
from .scenario_gym import MaskedScenarioEnv
from .scenario_manifest import POLICY_KWARGS, interface_record
from .snapshot_ppo import SnapshotPPO


class Recorder(BaseCallback):
    def __init__(self, *, capture_actions=False):
        super().__init__()
        self.outcomes = Counter()
        self.legal_actions = 0
        self.actions = [] if capture_actions else None
        self.reward_steps = []
        self.optimizer_steps = 0

    def _on_step(self):
        env = self.training_env.envs[0].unwrapped
        # SB3 has already stepped: adapters report acceptance by the preceding
        # mask and read-only converter, before core execution.
        if env.last_action_legal:
            self.legal_actions += 1
            step = env.last_reward_step
            self.reward_steps.append(step)
            if self.actions is not None:
                self.actions.append(step["action"])
        for info in self.locals["infos"]:
            if info.get("outcome") is not None:
                self.outcomes[info["outcome"]] += 1
        return True


def _learn(model, recorder, total_timesteps):
    recorder.initial_policy_digest = policy_digest(model)

    def count_step(_optimizer, _args, _kwargs):
        recorder.optimizer_steps += 1

    hook = model.policy.optimizer.register_step_post_hook(count_step)
    try:
        model.learn(total_timesteps=total_timesteps, callback=recorder)
    finally:
        hook.remove()
    changed = recorder.initial_policy_digest != policy_digest(model)
    if (not changed or recorder.optimizer_steps < 1
            or recorder.legal_actions != model.num_timesteps):
        raise RuntimeError(
            "PPO training did not produce legal updated weights")
    return changed


def fit(seed, total_timesteps, n_steps, batch_size, *, task,
        cycle_limit=None, curriculum=None, episode_seed_at=None,
        after_update=None, algorithm_kwargs=None,
        objective_control_weight=0.0, objective_security_weight=0.0):
    """Run the existing single CPU trainer with optional campaign hooks."""
    if curriculum is None:
        curriculum = DEFAULT_CURRICULUM
    kwargs = dict(algorithm_kwargs or {})
    reward = TrainingReward(
        objective_control_weight, kwargs.pop("gamma", DEFAULT_GAMMA),
        objective_security_weight=objective_security_weight,
    )
    env = MaskedScenarioEnv(task, cycle_limit, training_seed=seed,
                            episode_seed_at=episode_seed_at,
                            curriculum=curriculum, training_reward=reward)
    algorithm = SnapshotPPO if after_update is not None else MaskablePPO
    model = algorithm("MultiInputPolicy", env, seed=seed, device="cpu",
                      n_steps=n_steps, batch_size=batch_size, verbose=0,
                      policy_kwargs=POLICY_KWARGS, gamma=reward.gamma,
                      **kwargs)
    model.scenario_interface = interface_record(task)
    recorder = Recorder(capture_actions=episode_seed_at is not None)
    if after_update is not None:
        model.snapshot_hook = lambda m: after_update(m, env, recorder)
    try:
        changed = _learn(model, recorder, total_timesteps)
    finally:
        if after_update is not None:
            model.snapshot_hook = None
    return model, env, recorder, changed


def _validate_training_config(seed, total_timesteps, n_steps, batch_size,
                              run_dir):
    if type(seed) is not int or type(total_timesteps) is not int \
            or total_timesteps < 1 or type(n_steps) is not int \
            or type(batch_size) is not int or n_steps < 2 \
            or not 1 < batch_size <= n_steps:
        raise ValueError("Require integer seed, positive timesteps and "
                         "1 < batch_size <= n_steps")
    if Path(run_dir).exists():
        raise ValueError("Run directory already exists")


def train(seed, total_timesteps, n_steps, batch_size, run_dir, *, task,
          cycle_limit=None, epsilon_start=DEFAULT_EPSILON_START,
          epsilon_end=DEFAULT_EPSILON_END,
          epsilon_decay_steps=DEFAULT_EPSILON_DECAY_STEPS,
          objective_control_weight=0.0, objective_security_weight=0.0):
    _validate_training_config(seed, total_timesteps, n_steps, batch_size,
                              run_dir)
    curriculum = OpponentCurriculum(
        scripted_opening=DEFAULT_CURRICULUM.scripted_opening,
        epsilon_start=epsilon_start, epsilon_end=epsilon_end,
        epsilon_decay_steps=epsilon_decay_steps,
    )
    model, env, recorder, changed = fit(
        seed, total_timesteps, n_steps, batch_size, task=task,
        cycle_limit=cycle_limit, curriculum=curriculum,
        objective_control_weight=objective_control_weight,
        objective_security_weight=objective_security_weight,
    )
    manifest = _save_training(
        run_dir, model, env, recorder, task=task, seed=seed,
        total_timesteps=total_timesteps, n_steps=n_steps,
        batch_size=batch_size,
        changed=changed, cycle_limit=cycle_limit, curriculum=curriculum,
    )
    return model, manifest


def _save_training(run_dir, model, env, recorder, *, task, seed,
                   total_timesteps, n_steps, batch_size, changed, cycle_limit,
                   curriculum):
    optimizer_steps = recorder.optimizer_steps
    manifest = save_run(run_dir, model, seed=seed,
                        total_timesteps=total_timesteps, n_steps=n_steps,
                        batch_size=batch_size, episode_seeds=env.episode_seeds,
                        outcomes=dict(recorder.outcomes), changed=changed,
                        optimizer_updates=optimizer_steps, task=task,
                        cycle_limit=cycle_limit,
                        opponent_policy=curriculum.model_dump(),
                        episode_resets=env.episode_resets,
                        training_reward=env.training_reward)
    write_json(Path(run_dir) / "training.json", {
        "collected_steps": model.num_timesteps,
        "training_reward": env.training_reward.record(),
        "reward_steps": recorder.reward_steps,
    })
    print(f"manifest={run_dir}/manifest.json steps={model.num_timesteps} "
          f"optimizer_updates={optimizer_steps} epochs={model._n_updates} "
          f"legal={recorder.legal_actions} "
          f"outcomes={dict(recorder.outcomes)}")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--total-timesteps", type=int, default=64)
    parser.add_argument("--n-steps", type=int, default=16)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--run-dir", required=True)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--scenario-dir")
    parser.add_argument("--learner-seat", type=int, choices=(0, 1),
                        required=True)
    parser.add_argument("--cycle-limit", type=int)
    parser.add_argument("--objective-control-weight", type=float, default=0.0,
                        help="objective-control shaping weight (default: 0)")
    parser.add_argument("--objective-security-weight", type=float, default=0.0,
                        help="objective-security shaping weight (default: 0)")
    parser.add_argument("--epsilon-start", type=float,
                        default=argparse.SUPPRESS,
                        help="initial scripted movement epsilon (default: 0)")
    parser.add_argument("--epsilon-end", type=float, default=argparse.SUPPRESS,
                        help="final scripted movement epsilon (default: 0)")
    parser.add_argument("--epsilon-decay-steps", type=int,
                        default=argparse.SUPPRESS,
                        help="decay length in accepted orders (default: 1)")
    args = vars(parser.parse_args())
    scenario = args.pop("scenario")
    scenario_dir = args.pop("scenario_dir")
    seat = args.pop("learner_seat")
    from .scenario_task import ScenarioTask
    args["task"] = ScenarioTask.load(
        scenario, learner_seat=seat,
        scenario_dir=Path(scenario_dir) if scenario_dir else None)
    try:
        train(**args)
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
