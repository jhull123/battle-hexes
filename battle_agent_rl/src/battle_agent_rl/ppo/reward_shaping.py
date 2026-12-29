"""Training reward settings and transition accounting, independent of Gym."""

from dataclasses import dataclass
from numbers import Real

from .decision_actions import pending_at_movement_start
from .objective_security import evaluate_objective_security


DEFAULT_GAMMA = 0.99
REWARD_FORMAT_VERSION = 2
_DEFINITIONS = {
    1: "terminal_plus_objective_control_potential",
    2: "terminal_plus_objective_control_and_security_potentials",
}


def unit_interval(value, name):
    if (isinstance(value, bool) or not isinstance(value, Real)
            or not 0 <= value <= 1):
        raise ValueError(f"{name} must be a finite number in [0, 1]")
    return float(value)


@dataclass(frozen=True)
class TrainingReward:
    objective_control_weight: float = 0.0
    gamma: float = DEFAULT_GAMMA
    objective_security_weight: float = 0.0

    def __post_init__(self):
        for name in ("objective_control_weight", "objective_security_weight",
                     "gamma"):
            value = unit_interval(getattr(self, name), name)
            object.__setattr__(self, name, value)

    def record(self):
        return {"version": REWARD_FORMAT_VERSION,
                "definition": _DEFINITIONS[REWARD_FORMAT_VERSION],
                "objective_control_weight": self.objective_control_weight,
                "objective_security_weight": self.objective_security_weight,
                "gamma": self.gamma}

    @classmethod
    def from_record(cls, record, *, expected_version=None):
        version = record.get("version") if isinstance(record, dict) else None
        if (type(version) is not int or version not in _DEFINITIONS
                or (expected_version is not None
                    and version != expected_version)):
            raise ValueError("Invalid training reward descriptor")
        keys = {"version", "definition", "objective_control_weight", "gamma"}
        if version == 2:
            keys.add("objective_security_weight")
        if (record.keys() != keys
                or record["definition"] != _DEFINITIONS[version]):
            raise ValueError("Invalid training reward descriptor")
        return cls(record["objective_control_weight"], record["gamma"],
                   objective_security_weight=record.get(
                       "objective_security_weight", 0.0))


def shaping_term(weight, gamma, before, after):
    return 0.0 if before is None else weight * (gamma * after - before)


def _control_potential(observation, binding):
    control = observation["objective_control"]
    if not control.size:
        return 0.0
    # The other side gets credit for objectives the scoring side does not hold.
    margin = (2 * int(control.sum()) - control.size) / control.size
    return margin if binding.scoring_player is binding.learner else -margin


def _security_potential(transition, env):
    pending = env.pending
    if transition.truncated:
        current_binding = (env.binding
                           if env.game.current_player is env.learner
                           else env.opponent_binding)
        pending = pending_at_movement_start(current_binding)
    return evaluate_objective_security(env.binding, pending).aggregate


@dataclass(frozen=True)
class _Potentials:
    control: float | None = None
    security: float | None = None


class RewardShaper:
    """One environment's potentials at the previous decision boundary."""

    def __init__(self, settings):
        self.settings = settings
        self._before = _Potentials()

    def reset(self, transition, env):
        self._before = _Potentials()
        if not (transition.terminated or transition.truncated):
            self._before = self._sample(transition, env)

    def _sample(self, transition, env):
        control = security = None
        if self.settings.objective_control_weight:
            control = (0.0 if transition.terminated else
                       _control_potential(transition.observation, env.binding))
        if self.settings.objective_security_weight:
            security = (0.0 if transition.terminated else
                        _security_potential(transition, env))
        return _Potentials(control, security)

    def step(self, transition, env, accepted_order, action):
        before, after = self._before, self._sample(transition, env)
        gamma = self.settings.gamma
        control = shaping_term(self.settings.objective_control_weight, gamma,
                               before.control, after.control)
        security = shaping_term(self.settings.objective_security_weight, gamma,
                                before.security, after.security)
        shaping = control + security
        base = float(transition.reward)
        self._before = after
        return {
            "accepted_order": accepted_order, "action": int(action),
            "base_reward": base, "shaping_reward": shaping,
            "reward": base + shaping,
            "phi_before": before.control, "phi_after": after.control,
            "security_phi_before": before.security,
            "security_phi_after": after.security,
            "objective_control_shaping_reward": control,
            "objective_security_shaping_reward": security,
            "terminated": transition.terminated,
            "truncated": transition.truncated,
        }
