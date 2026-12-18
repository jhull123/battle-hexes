"""Load the active, verified Crossroads checkpoint."""

import hashlib
import json
from pathlib import Path
import platform
import sys
from threading import Lock

from .artifacts import compatible_versions, digest, policy_digest
from .scenario_manifest import provenance_record
from .scenario_policy import ScenarioPolicy


SCENARIO_ID = "d_day_crossroads"
SCENARIO_VERSION = "1"
LEARNER_SEAT = 1
TURN_LIMIT = 8
CAMPAIGN_DIR = (
    Path(__file__).resolve().parents[3] / "campaigns/ppo/09-crossroads"
)


def _serving_versions(recorded, current):
    if (sys.platform == "linux" and platform.machine() in ("aarch64", "arm64")
            and isinstance(recorded, dict)
            and recorded.get("torch") == "2.5.1+cpu"
            and current.get("torch") == "2.5.1"):
        current = {**current, "torch": "2.5.1+cpu"}
    return compatible_versions(recorded, current)


class CrossroadsArtifact:
    def __init__(self, root=CAMPAIGN_DIR, *, serving=False):
        self.root = Path(root)
        self._serving = serving
        self._check_versions = (
            _serving_versions if serving else compatible_versions
        )
        self._load_lock = Lock()
        self._loaded = None

    def _selection(self, task, bound_digest):
        if (
            task.scenario_id,
            task.scenario_version,
            task.learner_seat,
            task.spec.turn_limit,
        ) != (SCENARIO_ID, SCENARIO_VERSION, LEARNER_SEAT, TURN_LIMIT):
            raise ValueError(
                "Frozen Crossroads requires scenario v1, seat 1, "
                "and an eight-turn limit"
            )
        try:
            freeze = json.loads((self.root / "freeze.json").read_bytes())
            if freeze["selected_path"] != "selected":
                raise ValueError("Invalid Crossroads selected path")
            selected = self.root / "selected"
            identity = freeze["checkpoint"]
            hashes = [
                identity[key] for key in (
                    "manifest_sha256", "checkpoint_sha256", "policy_sha256"
                )
            ]
            if any(
                not isinstance(value, str) or len(value) != 64
                or any(c not in "0123456789abcdef" for c in value)
                for value in hashes
            ):
                raise ValueError("Invalid Crossroads checkpoint identity")
            raw_manifest = (selected / "manifest.json").read_bytes()
            if (
                hashlib.sha256(raw_manifest).hexdigest()
                != identity["manifest_sha256"]
            ):
                raise ValueError("Crossroads manifest identity mismatch")
            manifest = json.loads(raw_manifest)
            provenance = manifest["provenance"]
        except OSError as error:
            raise ValueError(
                f"Crossroads artifact unavailable: {error}"
            ) from error
        except (
            KeyError, TypeError, UnicodeError, json.JSONDecodeError
        ) as error:
            raise ValueError("Invalid Crossroads bundle metadata") from error
        if (
            bound_digest is not None
            and bound_digest != identity["checkpoint_sha256"]
        ):
            raise ValueError(
                "Game-bound Crossroads checkpoint identity mismatch"
            )
        if provenance != provenance_record(task):
            raise ValueError(
                "Crossroads scenario differs from the evaluated configuration"
            )
        return selected, identity, manifest

    def validate(self, task, bound_digest):
        selected, identity, trusted = self._selection(task, bound_digest)
        return self._validate_selection(task, selected, identity, trusted)

    def _validate_selection(self, task, selected, identity, trusted):
        from .scenario_artifact import validate_artifact

        manifest = validate_artifact(
            selected, task, identity["checkpoint_sha256"],
            check_versions=self._check_versions,
        )
        if manifest != trusted:
            raise ValueError("Crossroads manifest changed during validation")
        return manifest

    def load_policy(self, task, bound_digest=None):
        selected, identity, trusted = self._selection(task, bound_digest)
        if not self._serving:
            policy = self._load_policy(task, selected, identity, trusted)
            return policy, trusted

        # Each game still checks its bound identity and current files. A shared
        # policy serializes prediction because SB3 reuses its distribution.
        key = (identity["manifest_sha256"], identity["checkpoint_sha256"],
               identity["policy_sha256"])
        with self._load_lock:
            manifest = self._validate_selection(
                task, selected, identity, trusted,
            )
            if self._loaded is None or self._loaded[0] != key:
                policy = self._load_policy(task, selected, identity, trusted)
                self._loaded = (key, policy)
            return self._loaded[1], manifest

    def _load_policy(self, task, selected, identity, trusted):
        from .scenario_artifact import load_model

        model, manifest = load_model(
            selected, task, identity["checkpoint_sha256"],
            check_versions=self._check_versions,
        )
        if (
            manifest != trusted
            or digest(selected / "checkpoint.zip")
            != identity["checkpoint_sha256"]
        ):
            raise ValueError("Crossroads artifact changed during load")
        if policy_digest(model) != identity["policy_sha256"]:
            raise ValueError("Crossroads policy tensor identity mismatch")
        return ScenarioPolicy(model, task)
