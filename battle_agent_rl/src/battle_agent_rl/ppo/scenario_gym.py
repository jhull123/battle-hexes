"""Thin optional Gymnasium boundary over the scenario environment."""

import gymnasium as gym

from .reward_shaping import RewardShaper, TrainingReward, unit_interval
from .scenario_controllers import SCRIPTED_LIVE
from .scenario_environment import ScenarioEnvironment


class MaskedScenarioEnv(gym.Env):
    metadata = {"render_modes": []}

    def __init__(self, task, cycle_limit=None, opponent_policy="random",
                 training_seed=0, *, episode_seed_at=None, curriculum=None,
                 objective_control_gamma: float | None = None,
                 training_reward: TrainingReward | None = None):
        super().__init__()
        if objective_control_gamma is not None:
            if training_reward is not None:
                raise ValueError("Specify only one training reward setting")
            training_reward = TrainingReward(1.0, unit_interval(
                objective_control_gamma, "objective_control_gamma"))
        self.training_reward = training_reward or TrainingReward()
        self._reward_shaper = RewardShaper(self.training_reward)
        self.game_env = ScenarioEnvironment(task, cycle_limit, opponent_policy)
        self.observation_space = task.observation_space()
        self.action_space = task.action_space()
        self._next_seed = training_seed
        self._episode_seed_at = episode_seed_at
        self._curriculum = curriculum
        self.accepted_orders = 0
        self.episode_resets = []
        self.episode_seeds = []
        self.episodes = []
        self.last_action_legal = False
        self.last_reward_step = None

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        if seed is not None:
            self.action_space.seed(seed)
        episode_seed = self._game_seed(seed)
        result = (self.game_env.reset(episode_seed)
                  if self._curriculum is None
                  else self._reset_curriculum(episode_seed))
        self.episode_seeds.append(episode_seed)
        self._reward_shaper.reset(result, self.game_env.binding)
        # Gym reset has no ending flags. Do not let a rollout collector predict
        # on an episode that core already completed during the opening turn.
        if result.terminated or result.truncated:
            raise RuntimeError("Reset ended before a learner decision")
        return result.observation, {
            **result.info, "episode_seed": episode_seed}

    def _game_seed(self, seed):
        if self._episode_seed_at is not None:
            return self._episode_seed_at(len(self.episode_seeds))
        if seed is not None:
            self._next_seed = seed
        episode_seed = self._next_seed
        self._next_seed += 1
        return episode_seed

    def _reset_curriculum(self, seed):
        curriculum = self._curriculum
        record = curriculum.reset_record(
            seed, 1 - self.game_env.task.learner_seat, self.accepted_orders,
        )
        result = self.game_env.reset(
            seed, opponent_policy=SCRIPTED_LIVE,
            opponent_epsilon=record.epsilon,
            scripted_opening=curriculum.scripted_opening.controller_settings(),
        )
        reset = record.model_dump()
        self.episode_resets.append(reset)
        if self._episode_seed_at is not None:
            self.episodes.append({
                **reset, "decisions": 0, "outcome": result.info["outcome"],
                "scripted_openings": result.info["scripted_openings"],
                "opening_orders": result.info["orders"],
            })
        return result

    def step(self, action):
        # The structural environment validates before any mutation. Record
        # legality after acceptance, not by unsafe array indexing.
        result = self.game_env.step(action)
        self.last_action_legal = True
        # The vector wrapper can reset immediately after this step returns.
        self.accepted_orders += 1
        if self.episodes:
            self.episodes[-1].update(
                decisions=result.info["decision_count"],
                outcome=result.info["outcome"],
            )
        # Keep the raw adapter result available after an automatic reset.
        self.last_reward_step = self._reward_shaper.step(
            result, self.game_env.binding, self.accepted_orders, action)
        return (result.observation, self.last_reward_step["reward"],
                result.terminated, result.truncated, dict(result.info))

    def action_masks(self):
        return self.game_env.action_masks()
