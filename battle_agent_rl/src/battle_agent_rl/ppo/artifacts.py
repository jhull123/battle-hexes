"""Shared file and runtime metadata helpers for PPO artifacts."""

import hashlib
import json
import logging
from pathlib import Path
import platform
import re


def versions():
    import gymnasium
    import numpy
    import sb3_contrib
    import stable_baselines3
    import torch

    return dict(
        python=platform.python_version(),
        numpy=numpy.__version__,
        torch=torch.__version__,
        gymnasium=gymnasium.__version__,
        stable_baselines3=stable_baselines3.__version__,
        sb3_contrib=sb3_contrib.__version__,
    )


def compatible_versions(recorded, current):
    if not isinstance(recorded, dict) or recorded.keys() != current.keys():
        return False
    if any(recorded[name] != value for name, value in current.items()
           if name != "python"):
        return False
    pattern = r"(\d+)\.(\d+)\.\d+"
    trained = re.fullmatch(pattern, recorded["python"])
    serving = re.fullmatch(pattern, current["python"])
    if not trained or not serving or trained.groups() != serving.groups():
        return False
    if recorded["python"] != current["python"]:
        logging.getLogger(__name__).warning(
            "PPO artifact trained on Python %s; serving on Python %s "
            "(same major/minor, different patch version)",
            recorded["python"], current["python"],
        )
    return True


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def policy_digest(model):
    """Hash policy tensors independently of checkpoint serialization."""
    result = hashlib.sha256()
    for name, tensor in sorted(model.policy.named_parameters()):
        values = tensor.detach().cpu().contiguous().numpy()
        header = json.dumps([name, values.dtype.str, values.shape],
                            separators=(",", ":"))
        result.update(header.encode() + b"\n")
        result.update(values.tobytes())
    return result.hexdigest()
