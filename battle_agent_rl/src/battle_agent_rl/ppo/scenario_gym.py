"""Thin optional Gymnasium boundary over the scenario environment."""

import gymnasium as gym

from .scenario_controllers import SCRIPTED_LIVE
from .scenario_environment import ScenarioEnvironment


class MaskedScenarioEnv(gym.Env):
    metadata = {"render_modes": []}

    def __init__(self, task, cycle_limit=None, opponent_policy="random",
                 training_seed=0, *, episode_plan=None, curriculum=None):
        super().__init__()
        if episode_plan is not None and curriculum is not None:
            raise ValueError("Choose an episode plan or a curriculum")
        self.game_env = ScenarioEnvironment(task, cycle_limit, opponent_policy)
        self.observation_space = task.observation_space()
        self.action_space = task.action_space()
        self._next_seed = training_seed
        self._episode_plan = episode_plan
        self._curriculum = curriculum
        self.accepted_orders = 0
        self.episode_resets = []
        self.episode_seeds = []
        self.episodes = []
        self.last_action_legal = False

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        if seed is not None:
            self.action_space.seed(seed)
        episode_seed, result = self._reset_game(seed)
        self.episode_seeds.append(episode_seed)
        # Gym reset has no ending flags. Do not let a rollout collector predict
        # on an episode that core already completed during the opening turn.
        if result.terminated or result.truncated:
            raise RuntimeError("Reset ended before a learner decision")
        return result.observation, {
            **result.info, "episode_seed": episode_seed}

    def _reset_game(self, seed):
        if self._episode_plan is None:
            if seed is not None:
                self._next_seed = seed
            episode_seed = self._next_seed
            self._next_seed += 1
            if self._curriculum is None:
                return episode_seed, self.game_env.reset(episode_seed)
            return episode_seed, self._reset_curriculum(episode_seed)
        episode_seed, opponent, opening = self._episode_plan(
            len(self.episode_seeds))
        result = self.game_env.reset(
            episode_seed, opponent_policy=opponent, scripted_opening=opening,
        )
        self.episodes.append({
            "seed": episode_seed, "opponent": opponent, "decisions": 0,
            "outcome": result.info["outcome"],
            "scripted_openings": result.info.get("scripted_openings", []),
            "opening_orders": result.info["orders"],
        })
        return episode_seed, result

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
        self.episode_resets.append(record.model_dump())
        return result

    def step(self, action):
        # The structural environment validates before any mutation. Record
        # legality after acceptance, not by unsafe array indexing.
        result = self.game_env.step(action)
        self.last_action_legal = True
        # The vector wrapper can reset immediately after this step returns.
        self.accepted_orders += 1
        if self._episode_plan is not None:
            self.episodes[-1].update(
                decisions=result.info["decision_count"],
                outcome=result.info["outcome"],
            )
        return (result.observation, float(result.reward), result.terminated,
                result.truncated, dict(result.info))

    def action_masks(self):
        return self.game_env.action_masks()
