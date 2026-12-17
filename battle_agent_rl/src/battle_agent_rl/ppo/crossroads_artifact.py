"""Load the active, verified Crossroads checkpoint."""

import hashlib
import json
from pathlib import Path

from .artifacts import digest, policy_digest
from .playable_artifact import load_model, validate_artifact
from .scenario_manifest import provenance_record
from .scenario_policy import ScenarioPolicy


SCENARIO_ID = "d_day_crossroads"
SCENARIO_VERSION = "1"
LEARNER_SEAT = 1
TURN_LIMIT = 8
CAMPAIGN_DIR = (
    Path(__file__).resolve().parents[3] / "campaigns/ppo/09-crossroads"
)


class CrossroadsArtifact:
    def __init__(self, root=CAMPAIGN_DIR):
        self.root = Path(root)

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
        manifest = validate_artifact(
            selected, identity["checkpoint_sha256"], task=task
        )
        if manifest != trusted:
            raise ValueError("Crossroads manifest changed during validation")
        return manifest

    def load_policy(self, task, bound_digest=None):
        selected, identity, trusted = self._selection(task, bound_digest)
        model, manifest = load_model(
            selected, identity["checkpoint_sha256"], task=task
        )
        if (
            manifest != trusted
            or digest(selected / "checkpoint.zip")
            != identity["checkpoint_sha256"]
        ):
            raise ValueError("Crossroads artifact changed during load")
        if policy_digest(model) != identity["policy_sha256"]:
            raise ValueError("Crossroads policy tensor identity mismatch")
        return ScenarioPolicy(model, task), manifest
