"""Shared file and runtime metadata helpers for PPO artifacts."""

import hashlib
import json
from pathlib import Path
import platform

import gymnasium
import numpy
import sb3_contrib
import stable_baselines3
import torch


def versions():
    return dict(
        python=platform.python_version(),
        numpy=numpy.__version__,
        torch=torch.__version__,
        gymnasium=gymnasium.__version__,
        stable_baselines3=stable_baselines3.__version__,
        sb3_contrib=sb3_contrib.__version__,
    )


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
