"""Validate recorded reward components at the raw Gym reward boundary."""

from dataclasses import dataclass
from math import isclose

from battle_agent_rl.ppo.reward_shaping import shaping_term


@dataclass(frozen=True)
class _ComponentFields:
    before: str
    after: str
    contribution: str


@dataclass(frozen=True)
class _Potentials:
    control: float | None = None
    security: float | None = None


_CONTROL_FIELDS = _ComponentFields(
    "phi_before", "phi_after", "objective_control_shaping_reward")
_SECURITY_FIELDS = _ComponentFields(
    "security_phi_before", "security_phi_after",
    "objective_security_shaping_reward")
_FORMAT_2_ONLY_FIELDS = {
    _CONTROL_FIELDS.contribution,
    _SECURITY_FIELDS.before,
    _SECURITY_FIELDS.after,
    _SECURITY_FIELDS.contribution,
}


def validate_reward_evidence(run, record):
    if run.training_reward is None:
        if {"training_reward", "reward_steps"}.intersection(record):
            raise ValueError("Unexpected reward evidence for unversioned plan")
        return
    run.validate_reward_descriptor(record.get("training_reward"))
    steps = record.get("reward_steps")
    if not isinstance(steps, list) or len(steps) != record["collected_steps"]:
        raise ValueError("Training log needs a reward row per accepted order")
    actions = record["actions"]
    progress = 0
    for episode in record["episodes"]:
        end = progress + episode["decisions"]
        outcome = episode["outcome"]
        previous = _Potentials()
        for index in range(progress, end):
            terminal = outcome is not None and index + 1 == end
            base = {"win": 1, "loss": -1}.get(outcome, 0) if terminal else 0
            row = steps[index]
            _check_alignment(row, index + 1, actions[index], terminal, base)
            previous = _check_components(run, row, terminal, previous)
        progress = end


def _bounded_number(value, lower, upper):
    return type(value) in (int, float) and lower <= value <= upper


def _matches(actual, expected, limit):
    return (_bounded_number(actual, -limit, limit)
            and isclose(actual, expected, rel_tol=0.0, abs_tol=1e-12))


def _check_alignment(row, order, action, terminal, base):
    if (not isinstance(row, dict)
            or type(row.get("accepted_order")) is not int
            or row["accepted_order"] != order
            or type(action) is not int
            or type(row.get("action")) is not int
            or row["action"] != action
            or row.get("terminated") is not terminal
            or row.get("truncated") is not False
            or not _bounded_number(row.get("base_reward"), -1, 1)
            or row["base_reward"] != base):
        raise ValueError(f"Misaligned reward row at order {order}")


def _check_components(run, row, terminal, previous):
    order = row["accepted_order"]
    format_1 = run.plan_format_version == 1
    if format_1 and _FORMAT_2_ONLY_FIELDS.intersection(row):
        raise ValueError(f"Unexpected reward components at order {order}")
    settings = run.training_reward
    control, control_after = _component(
        row, _CONTROL_FIELDS, settings.objective_control_weight,
        settings.gamma, terminal, previous.control, lower=-1,
    )
    if format_1:
        shaping, security_after = control, None
    else:
        security, security_after = _component(
            row, _SECURITY_FIELDS, settings.objective_security_weight,
            settings.gamma, terminal, previous.security, lower=0,
        )
        _check_term(row, _CONTROL_FIELDS.contribution, control, 2,
                    settings.objective_control_weight)
        _check_term(row, _SECURITY_FIELDS.contribution, security, 1,
                    settings.objective_security_weight)
        shaping = (row[_CONTROL_FIELDS.contribution]
                   + row[_SECURITY_FIELDS.contribution])
    limit = 2 if format_1 else 3
    recorded_shaping = row.get("shaping_reward")
    total_shaping = shaping if format_1 else recorded_shaping
    if (not _matches(recorded_shaping, shaping, limit)
            or not _matches(row.get("reward"),
                            row["base_reward"] + total_shaping, limit + 1)):
        raise ValueError(f"Invalid reward arithmetic at order {order}")
    return _Potentials(control=control_after, security=security_after)


def _component(row, fields, weight, gamma, terminal, previous, *, lower):
    order = row["accepted_order"]
    if fields.before not in row or fields.after not in row:
        raise ValueError(f"Missing reward potentials at order {order}")
    before, after = row[fields.before], row[fields.after]
    if not weight:
        if before is not None or after is not None:
            raise ValueError(f"Unexpected reward potentials at order {order}")
    elif (not _bounded_number(before, lower, 1)
          or not _bounded_number(after, lower, 1)
          or (terminal and after != 0)
          or (previous is not None and not _matches(before, previous, 1))):
        raise ValueError(f"Invalid reward potentials at order {order}")
    return shaping_term(weight, gamma, before, after), after


def _check_term(row, key, expected, limit, weight):
    actual = row.get(key)
    if not _matches(actual, expected, limit) or (not weight and actual != 0):
        raise ValueError(f"Invalid reward component at order "
                         f'{row["accepted_order"]}: {key}')
