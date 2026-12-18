"""Exercise the local driver and real frozen policy through the v1 codec."""

from collections import deque
import json
import shutil
from zipfile import ZipFile

import numpy as np
import pytest
import torch

from battle_agent_rl.ppo import crossroads_artifact, scenario_artifact
from battle_agent_rl.ppo.artifacts import digest
from battle_agent_rl.ppo.crossroads_artifact import CAMPAIGN_DIR
from battle_agent_rl.ppo.decision_actions import action_mask
from battle_agent_rl.ppo.decision_controller import choose_action
from battle_agent_rl.ppo.scenario_environment import ScenarioEnvironment
from battle_agent_rl.ppo.scenario_human import console_orders
from battle_agent_rl.ppo.scenario_task import ScenarioTask
from battle_hexes_api.crossroads_local import LocalCrossroads, play, play_next
from battle_hexes_api.persistence.errors import SavedGameIncompatibleError


@pytest.fixture(autouse=True, scope="module")
def single_thread():
    previous = torch.get_num_threads()
    torch.set_num_threads(1)
    yield
    torch.set_num_threads(previous)


@pytest.fixture
def local():
    return LocalCrossroads()


def _typed_hold(binding, pending):
    action = choose_action(binding, pending, "hold", None)
    return _typed_order(binding, pending, action)


def _typed_order(binding, pending, action):
    return console_orders(
        binding, pending, read=lambda _: str(action), output=lambda _: None
    )


def _enter_wehrmacht(session, human=_typed_hold):
    while session.game.current_player is session.airborne.learner:
        play_next(session, human)


def _compare_continuations(local, control):
    snapshot = local.save(control)
    resumed = local.resume(snapshot)
    assert resumed.game is not control.game
    assert resumed.pending == control.pending
    assert resumed.rng.getstate() == control.rng.getstate()
    assert local.save(resumed) == snapshot
    combat = []
    while not control.completed:
        expected = play_next(control, _typed_hold)
        actual = play_next(resumed, _typed_hold)
        assert (actual.order, actual.events, actual.state) == (
            expected.order,
            expected.events,
            expected.state,
        )
        combat.extend(actual.events["combats"])
        assert resumed.pending == control.pending
        assert resumed.rng.getstate() == control.rng.getstate()
        if expected.observation is not None:
            assert actual.observation.keys() == expected.observation.keys()
            for key, values in expected.observation.items():
                np.testing.assert_array_equal(
                    actual.observation[key], values, strict=True
                )
            np.testing.assert_array_equal(
                actual.mask, expected.mask, strict=True
            )
    assert local.save(resumed) == local.save(control)
    checkpoint = json.loads((CAMPAIGN_DIR / "freeze.json").read_bytes())[
        "checkpoint"
    ]
    assert (
        resumed.policy_sha256
        == control.policy_sha256
        == checkpoint["policy_sha256"]
    )
    assert resumed.state()["turn"] == 8
    assert resumed.state()["core_reason"] == "objective_control"
    return combat


def test_resume_mid_airborne_after_hold(local):
    session = local.create(190000)
    order = play_next(session, _typed_hold).order
    unit = session.game.board.get_unit_by_id(order["unit_id"])
    assert unit.current_turn_movement_points_remaining == unit.move
    restored = local.resume(local.save(session))
    assert restored.pending and unit.id not in restored.pending
    assert not action_mask(restored.airborne, restored.pending)[
        order["action"]
    ]
    _compare_continuations(local, session)


def test_resume_mid_wehrmacht_after_frozen_hold(local):
    session = local.create(190000)
    _enter_wehrmacht(session)
    while session.ppo_movement:
        session.play_ppo_order()
    _enter_wehrmacht(session)
    order = session.play_ppo_order().order
    unit = session.game.board.get_unit_by_id(order["unit_id"])
    assert len(order["path"]) == 1
    assert unit.current_turn_movement_points_remaining == unit.move
    assert session.pending and order["unit_id"] not in session.pending
    _compare_continuations(local, session)


def test_resume_after_human_defensive_fire_draw_and_through_combat(local):
    session = local.create(190000)
    # Explicit Airborne orders from the first two turns of the seeded audit.
    # Human submissions require no game RNG for choosing those orders.
    orders = deque([154, 493, 879, 1190, 1494, 1825, 85, 458])

    def human(binding, pending):
        return _typed_order(binding, pending, orders.popleft())

    while orders:
        before = session.rng.getstate()
        result = play_next(session, human)
    assert session.pending and result.order["unit_id"] not in session.pending
    (shot,) = result.events["defensive_fire"]
    assert shot["player_name"] == "Player 1"
    assert session.rng.getstate() != before
    combat = _compare_continuations(local, session)
    assert (
        sum(
            e["turn_number"] == 2 and e["player_name"] == "Player 1"
            for e in combat
        )
        == 1
    )


def test_console_retry_and_abort_leave_game_unchanged(local):
    session = local.create(0)
    before = local.save(session)
    answers = iter(["invalid", "1944"])

    def read(_):
        assert local.save(session) == before
        try:
            return next(answers)
        except StopIteration:
            raise EOFError from None

    def human(binding, pending):
        return console_orders(
            binding, pending, read=read, output=lambda _: None
        )

    with pytest.raises(EOFError):
        play(session, human)
    assert local.save(session) == before
    with pytest.raises(RuntimeError):
        session.play_ppo_order()
    assert local.save(session) == before


@pytest.mark.parametrize(
    "mutation",
    [
        {"pending_unit_ids": ["A / Inf. Zug"]},
        {"pending_unit_ids": ["Airborne Inf. A", "Airborne Inf. A"]},
        {"pending_unit_ids": ["Airborne Inf. B", "Airborne Inf. A"]},
        {"rng_state": [3, [42], None]},
        {"rng_state": [3, [], "invalid Gaussian cache"]},
        {"checkpoint_digest": "0" * 64},
        {"contract": "old-contract"},
    ],
)
def test_reject_malformed_extension(local, mutation):
    session = local.create(0)
    snapshot = local.save(session)
    document = json.loads(snapshot)
    document["ppo_state"].update(mutation)
    with pytest.raises(SavedGameIncompatibleError):
        local.resume(json.dumps(document).encode())
    assert local.save(session) == snapshot


def test_reject_pending_unit_that_spent_movement(local):
    session = local.create(0)
    result = session.submit_airborne_order(154)
    document = json.loads(local.save(session))
    document["ppo_state"]["pending_unit_ids"].insert(
        0, result.order["unit_id"]
    )
    with pytest.raises(SavedGameIncompatibleError):
        local.resume(json.dumps(document).encode())


def test_missing_or_replaced_archive_cannot_resume(local, tmp_path):
    snapshot = local.save(local.create(0))
    shutil.copyfile(CAMPAIGN_DIR / "freeze.json", tmp_path / "freeze.json")
    shutil.copytree(CAMPAIGN_DIR / "selected", tmp_path / "selected")
    other = LocalCrossroads(tmp_path)
    assert other.resume(snapshot).pending
    archive = tmp_path / "selected/checkpoint.zip"
    archive.unlink()
    with pytest.raises(
        SavedGameIncompatibleError, match="ppo_artifact_unavailable"
    ):
        other.resume(snapshot)
    archive.write_bytes(b"substituted archive")
    with pytest.raises(
        SavedGameIncompatibleError, match="ppo_artifact_unavailable"
    ):
        other.resume(snapshot)
    with pytest.raises(ValueError, match="Checkpoint digest mismatch"):
        other.create(0)


def test_serving_reuses_loaded_policy_but_checks_the_archive(tmp_path):
    shutil.copyfile(CAMPAIGN_DIR / "freeze.json", tmp_path / "freeze.json")
    shutil.copytree(CAMPAIGN_DIR / "selected", tmp_path / "selected")
    local = LocalCrossroads(tmp_path, serving=True)
    policy, manifest = local.artifact.load_policy(local.task)
    checkpoint = manifest["checkpoint"]["sha256"]
    loaded, _ = local.artifact.load_policy(local.task, checkpoint)
    assert loaded is policy
    (tmp_path / "selected/checkpoint.zip").write_bytes(b"invalid archive")
    with pytest.raises(ValueError, match="Checkpoint digest mismatch"):
        local.artifact.load_policy(local.task, checkpoint)


def test_same_space_fire_edit_fails_on_create_and_resume(local, tmp_path):
    snapshot = local.save(local.create(0))
    payload = local.task.scenario.model_dump(mode="json")
    payload["defensive_fire"]["base_probability"] *= 0.5
    (tmp_path / "d_day_crossroads.json").write_text(json.dumps(payload))
    edited = LocalCrossroads(scenario_dir=tmp_path)
    assert edited.task.spec == local.task.spec
    with pytest.raises(ValueError, match="evaluated configuration"):
        edited.create(0)
    with pytest.raises(
        SavedGameIncompatibleError, match="ppo_artifact_unavailable"
    ):
        edited.resume(snapshot)


@pytest.mark.parametrize(
    "edits,seat",
    [
        ({}, 0),
        ({"id": "other"}, 1),
        ({"version": "2"}, 1),
        ({"turn_limit": 9}, 1),
    ],
)
def test_reject_wrong_task(local, edits, seat):
    task = ScenarioTask(local.task.scenario.model_copy(update=edits), seat)
    with pytest.raises(ValueError, match="requires scenario"):
        local.artifact.load_policy(task)


def test_reject_wrong_artifact_runtime(local, monkeypatch):
    wrong = {**scenario_artifact.versions(), "sb3_contrib": "2.7.0"}
    monkeypatch.setattr(scenario_artifact, "versions", lambda: wrong)
    with pytest.raises(
        ValueError, match="Incompatible scenario PPO artifact"
    ):
        local.create(0)


def test_replace_active_bundle_starts_new_games_but_rejects_old_saves(
    local, tmp_path
):
    previous = local.create(0)
    snapshot = local.save(previous)
    shutil.copytree(CAMPAIGN_DIR / "selected", tmp_path / "selected")
    archive = tmp_path / "selected/checkpoint.zip"
    # Repackage a valid model to change the archive identity without training.
    with ZipFile(archive, "a") as model_zip:
        model_zip.comment = b"replacement archive"
    manifest_path = archive.with_name("manifest.json")
    manifest = json.loads(manifest_path.read_bytes())
    manifest["checkpoint"]["sha256"] = digest(archive)
    manifest_path.write_text(json.dumps(manifest))
    freeze = json.loads((CAMPAIGN_DIR / "freeze.json").read_bytes())
    freeze["checkpoint"]["checkpoint_sha256"] = digest(archive)
    freeze["checkpoint"]["manifest_sha256"] = digest(manifest_path)
    freeze_path = tmp_path / "freeze.json"
    freeze_path.write_text(json.dumps(freeze))

    replacement = LocalCrossroads(tmp_path)
    new_game = replacement.create(0)
    assert new_game.checkpoint_digest != previous.checkpoint_digest
    assert replacement.resume(replacement.save(new_game)).pending
    with pytest.raises(
        SavedGameIncompatibleError, match="ppo_artifact_unavailable"
    ):
        replacement.resume(snapshot)

    freeze["selected_path"] = "../selected"
    freeze_path.write_text(json.dumps(freeze))
    with pytest.raises(ValueError, match="Invalid Crossroads selected path"):
        replacement.create(0)


def test_reject_manifest_mismatching_active_freeze(tmp_path):
    shutil.copyfile(CAMPAIGN_DIR / "freeze.json", tmp_path / "freeze.json")
    (tmp_path / "selected").mkdir()
    path = "selected/manifest.json"
    (tmp_path / path).write_bytes((CAMPAIGN_DIR / path).read_bytes() + b"\n")
    with pytest.raises(ValueError, match="manifest identity mismatch"):
        LocalCrossroads(tmp_path).create(0)


def test_reject_loaded_weights_mismatching_freeze(local, monkeypatch):
    monkeypatch.setattr(
        crossroads_artifact, "policy_digest", lambda _: "0" * 64
    )
    with pytest.raises(ValueError, match="tensor identity mismatch"):
        local.create(0)


def _hold_prediction(inputs, *, action_masks, deterministic):
    assert deterministic
    slot = int(np.flatnonzero(inputs["pending"])[0])
    action = slot * 324 + int(np.flatnonzero(inputs["positions"][slot])[0])
    assert action_masks[action]
    return action, None


def test_invalid_prediction_does_not_consume_live_order_or_rng(
    local, monkeypatch
):
    session = local.create(0)
    _enter_wehrmacht(session)
    checkpoint = local.save(session)
    with monkeypatch.context() as invalid:
        invalid.setattr(
            session._policy.model, "predict", lambda *a, **k: (-1, None)
        )
        with pytest.raises(ValueError, match="illegal action"):
            session.play_ppo_order()
    assert local.save(session) == checkpoint
    assert session.play_ppo_order().order["unit_id"] not in session.pending


def test_next_ppo_prediction_reads_resolved_retreat(local, monkeypatch):
    session = local.create(
        1
    )  # First game draw is below the fire probability.
    german = session.game.board.get_unit_by_id("A / Inf. Zug")
    german.set_coords(3, 0)
    session.airborne.learner_slots[0].set_coords(2, 2)
    _enter_wehrmacht(session)
    for coords in ((3, 0), (2, 1)):
        session.game.board.get_hex(*coords).set_terrain(None)
    monkeypatch.setattr(
        session._policy.model, "predict", lambda *a, **k: (37, None)
    )
    first = session.play_ppo_order()
    (shot,) = first.events["defensive_fire"]
    assert shot["outcome"] == "retreated"
    assert german.get_coords() != (2, 1)
    assert "A / Inf. Zug" not in session.pending
    row, column = german.get_coords()
    monkeypatch.setattr(session._policy.model, "predict", _hold_prediction)
    second = session.play_ppo_order()
    assert second.observation["positions"][0, row * 18 + column] == 1
    assert second.observation["fire_flags"][0, 2] == 1
    assert not second.mask[:324].any()


def test_arrivals_retry_on_cycle_wrap(local, monkeypatch):
    session = local.create(0)
    monkeypatch.setattr(session._policy.model, "predict", _hold_prediction)
    blocker = session.game.board.get_unit_by_id("A / Inf. Zug")
    blocker.set_coords(0, 16)
    while session.game.turn_number < 3:
        update = play_next(session, _typed_hold)
    assert update.events["reinforcements"][0]["outcome"] == "blocked"
    _enter_wehrmacht(session)
    decision = session.play_ppo_order()
    assert decision.observation["reinforcement"].tolist() == [[3, 0, 16, 0]]
    assert not decision.mask[972:].any()
    while session.game.turn_number < 4:
        update = play_next(session, _typed_hold)
    assert update.events["reinforcements"][0]["outcome"] == "blocked"
    _enter_wehrmacht(session)
    decision = session.play_ppo_order()
    assert decision.observation["reinforcement"].tolist() == [[3, 0, 16, 1]]
    assert not decision.mask[972:].any()
    blocker.set_coords(3, 15)
    while session.game.turn_number < 5:
        update = play_next(session, _typed_hold)
    assert update.events["reinforcements"][0]["outcome"] == "arrived"
    assert update.state["actor"] == "Player 1"
    _enter_wehrmacht(session)
    assert session.play_ppo_order().observation["pending"].tolist() == [1] * 5


def test_empty_movement_and_early_airborne_completion_never_predict(
    local, monkeypatch
):
    session = local.create(0)

    def unexpected(*args, **kwargs):
        pytest.fail("PPO predicted without an active order")

    monkeypatch.setattr(session._policy.model, "predict", unexpected)
    board = session.game.board
    board.remove_units(board.get_units_for_player(session.game.players[1]))
    _enter_wehrmacht(session)
    assert (
        not session.pending and not session.completed
    )  # Reserves still due.
    restored = local.resume(local.save(session))
    assert restored.state() == session.state()  # No advance on hydration.
    update = play_next(session, unexpected)
    assert update.order is None and update.state["turn"] == 2
    assert update.state["actor"] == "Player 1"
    (group,) = session.game.reinforcements_deployer.groups
    group.entered = True  # Controlled state: no surviving German reserves.
    for unit, coords in zip(
        session.airborne.learner_slots, session.task.spec.objective_coords
    ):
        unit.set_coords(*coords)
    update = play_next(session, _typed_hold)
    assert update.state["core_status"] == "completed"
    assert update.state["core_reason"] == "unit_elimination"
    assert update.state["winner"] == "Player 1"
    assert not update.events["combats"] and not session.pending
    with pytest.raises(RuntimeError):
        session.play_ppo_order()


@pytest.mark.parametrize(
    "cap,outcome,horizon", [(2, "cutoff", [6]), (8, "win", [1])]
)
def test_evaluation_cap_preserves_core_status_and_horizon(
    local, cap, outcome, horizon
):
    env = ScenarioEnvironment(
        local.task, cycle_limit=cap, opponent_policy="hold"
    )
    policy, _ = local.artifact.load_policy(local.task)
    transition = env.reset(190000)
    while not env.done:
        transition = env.step(
            policy.predict(
                transition.observation, transition.legal_action_mask
            )
        )
    assert transition.info["outcome"] == outcome
    assert transition.truncated == (cap == 2)
    assert transition.terminated == (cap == 8)
    assert transition.info["core_status"] == (
        "in_progress" if cap == 2 else "completed"
    )
    assert transition.observation["remaining_cycles"].tolist() == horizon
