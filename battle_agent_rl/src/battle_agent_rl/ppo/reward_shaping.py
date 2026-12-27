"""Training reward settings and transition accounting, independent of Gym."""

from dataclasses import dataclass
from numbers import Real


DEFAULT_GAMMA = 0.99
_DEFINITION = "terminal_plus_objective_control_potential"


def unit_interval(value, name):
    if (isinstance(value, bool) or not isinstance(value, Real)
            or not 0 <= value <= 1):
        raise ValueError(f"{name} must be a finite number in [0, 1]")
    return float(value)


@dataclass(frozen=True)
class TrainingReward:
    objective_control_weight: float = 0.0
    gamma: float = DEFAULT_GAMMA

    def __post_init__(self):
        for name in ("objective_control_weight", "gamma"):
            value = unit_interval(getattr(self, name), name)
            object.__setattr__(self, name, value)

    def record(self):
        return {"version": 1, "definition": _DEFINITION,
                "objective_control_weight": self.objective_control_weight,
                "gamma": self.gamma}

    @classmethod
    def from_record(cls, record):
        if (not isinstance(record, dict)
                or record.keys() != {
                    "version", "definition", "objective_control_weight",
                    "gamma"}
                or type(record["version"]) is not int
                or record["version"] != 1
                or record["definition"] != _DEFINITION):
            raise ValueError("Invalid training reward descriptor")
        return cls(record["objective_control_weight"], record["gamma"])

    def shaping_term(self, before, after):
        return self.objective_control_weight * (self.gamma * after - before)


def _potential(observation, binding):
    control = observation["objective_control"]
    if not control.size:
        return 0.0
    # The other side gets credit for objectives the scoring side does not hold.
    margin = (2 * int(control.sum()) - control.size) / control.size
    return margin if binding.scoring_player is binding.learner else -margin


class RewardShaper:
    """One environment's potential at the previous decision boundary."""

    def __init__(self, settings):
        self.settings = settings
        self._before = None

    def reset(self, transition, binding):
        self._before = None
        if (self.settings.objective_control_weight
                and not (transition.terminated or transition.truncated)):
            self._before = _potential(transition.observation, binding)

    def step(self, transition, binding, accepted_order, action):
        before = self._before
        after, shaping = None, 0.0
        base = float(transition.reward)
        if before is not None:
            # A cutoff retains the live board for SB3's value bootstrap.
            after = (0.0 if transition.terminated
                     else _potential(transition.observation, binding))
            shaping = self.settings.shaping_term(before, after)
        self._before = after
        return {
            "accepted_order": accepted_order, "action": int(action),
            "base_reward": base, "shaping_reward": shaping,
            "reward": base if before is None else base + shaping,
            "phi_before": before, "phi_after": after,
            "terminated": transition.terminated,
            "truncated": transition.truncated,
        }
