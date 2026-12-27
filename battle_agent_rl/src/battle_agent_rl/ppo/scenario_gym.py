"""Thin optional Gymnasium boundary over the scenario environment."""

from numbers import Real

import gymnasium as gym

from .scenario_controllers import SCRIPTED_LIVE
from .scenario_environment import ScenarioEnvironment


class MaskedScenarioEnv(gym.Env):
    metadata = {"render_modes": []}

    def __init__(self, task, cycle_limit=None, opponent_policy="random",
                 training_seed=0, *, episode_seed_at=None, curriculum=None,
                 objective_control_gamma: float | None = None):
        super().__init__()
        if objective_control_gamma is not None:
            if (isinstance(objective_control_gamma, bool)
                    or not isinstance(objective_control_gamma, Real)
                    or not 0 <= objective_control_gamma <= 1):
                raise ValueError("objective_control_gamma must be in [0, 1]")
            objective_control_gamma = float(objective_control_gamma)
        self._objective_control_gamma = objective_control_gamma
        self._objective_potential = 0.0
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

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        self._objective_potential = 0.0
        if seed is not None:
            self.action_space.seed(seed)
        episode_seed = self._game_seed(seed)
        result = (self.game_env.reset(episode_seed)
                  if self._curriculum is None
                  else self._reset_curriculum(episode_seed))
        self.episode_seeds.append(episode_seed)
        # Gym reset has no ending flags. Do not let a rollout collector predict
        # on an episode that core already completed during the opening turn.
        if result.terminated or result.truncated:
            raise RuntimeError("Reset ended before a learner decision")
        if self._objective_control_gamma is not None:
            self._objective_potential = self._potential(result.observation)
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
        reward = float(result.reward)
        gamma = self._objective_control_gamma
        if gamma is not None:
            # A cutoff retains the live board for SB3's value bootstrap.
            next_potential = (0.0 if result.terminated
                              else self._potential(result.observation))
            reward += gamma * next_potential - self._objective_potential
            self._objective_potential = next_potential
        return (result.observation, reward, result.terminated,
                result.truncated, dict(result.info))

    def _potential(self, observation):
        control = observation["objective_control"]
        if not control.size:
            return 0.0
        # The configured scoring side gets occupied objectives; the other
        # side gets the rest. The score tracker may not have caught up yet.
        scoring_margin = (2 * int(control.sum()) - control.size) / control.size
        binding = self.game_env.binding
        return (scoring_margin if binding.scoring_player is binding.learner
                else -scoring_margin)

    def action_masks(self):
        return self.game_env.action_masks()
