"""Validation reuse must retain integrity and compatibility guarantees."""

import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

import pytest

from battle_agent_rl.ppo import scenario_artifact as artifacts
from battle_agent_rl.ppo.scenario_task import ScenarioTask


@pytest.fixture
def artifact(tmp_path, monkeypatch):
    source = Path(__file__).parents[2] / (
        "campaigns/ppo/09-crossroads/selected/manifest.json"
    )
    manifest = json.loads(source.read_text())
    archive = tmp_path / "checkpoint.zip"
    archive.write_bytes(b"checkpoint contents")
    manifest["checkpoint"]["sha256"] = hashlib.sha256(
        archive.read_bytes()).hexdigest()
    manifest["versions"] = artifacts.versions()
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    hashes = []
    original = artifacts.digest

    def digest(path):
        hashes.append(path)
        return original(path)

    monkeypatch.setattr(artifacts, "digest", digest)
    task = ScenarioTask.load("d_day_crossroads", learner_seat=1)
    validate = partial(artifacts.validate_artifact, tmp_path, task)
    return tmp_path, manifest, hashes, validate


def test_concurrent_validation_reuses_hash_and_checks_every_game(artifact):
    _, manifest, hashes, validate = artifact
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = [future.result() for future in
                   [pool.submit(validate) for _ in range(8)]]
    assert len(hashes) == 1
    results[0]["checkpoint"]["sha256"] = "0" * 64
    assert validate() == manifest
    with pytest.raises(ValueError, match="digest mismatch"):
        validate("0" * 64)
    assert validate(manifest["checkpoint"]["sha256"]) == manifest
    assert len(hashes) == 1


@pytest.mark.parametrize("filename", ["manifest.json", "checkpoint.zip"])
def test_atomic_replacement_revalidates_even_with_same_bytes(
        artifact, filename):
    run_dir, _, hashes, validate = artifact
    validate()
    path = run_dir / filename
    replacement = run_dir / "replacement"
    replacement.write_bytes(path.read_bytes())
    replacement.replace(path)
    validate()
    assert len(hashes) == 2


def test_same_size_write_with_restored_mtime_is_rejected(artifact):
    run_dir, _, hashes, validate = artifact
    validate()
    path = run_dir / "checkpoint.zip"
    before = path.stat()
    path.write_bytes(b"X" * before.st_size)
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    with pytest.raises(ValueError, match="digest mismatch"):
        validate()
    with pytest.raises(ValueError, match="digest mismatch"):
        validate()
    assert len(hashes) == 3  # Failed validations are never cached.


@pytest.mark.parametrize("filename", ["manifest.json", "checkpoint.zip"])
def test_missing_files_are_rejected_after_success(artifact, filename):
    run_dir, _, _, validate = artifact
    validate()
    (run_dir / filename).unlink()
    with pytest.raises(ValueError, match="Missing"):
        validate()


@pytest.mark.parametrize("content", ["{", None])
def test_changed_manifest_is_revalidated(artifact, content):
    run_dir, manifest, _, validate = artifact
    validate()
    manifest["contract"] = "incompatible"
    (run_dir / "manifest.json").write_text(
        content if content is not None else json.dumps(manifest))
    with pytest.raises(ValueError):
        validate()


def test_change_during_hash_is_not_cached(artifact, monkeypatch):
    _, _, _, validate = artifact
    original = artifacts.digest

    def changing_digest(path):
        result = original(path)
        with path.open("ab") as archive:
            archive.write(b"changed")
        return result

    monkeypatch.setattr(artifacts, "digest", changing_digest)
    with pytest.raises(ValueError, match="changed during validation"):
        validate()
    monkeypatch.setattr(artifacts, "digest", original)
    with pytest.raises(ValueError, match="digest mismatch"):
        validate()
