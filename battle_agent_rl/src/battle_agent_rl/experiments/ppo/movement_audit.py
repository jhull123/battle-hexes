"""Capture movement boundaries and review the predeclared phases."""

from itertools import product

from battle_agent_rl.ppo.decision_observation import objective_control

from .curriculum_plan import run_id


def movement_boundary(binding, boundary):
    return {
        "boundary": boundary, "cycle": binding.game.turn_number,
        "airborne_control": objective_control(binding),
        "positions": {unit.id: unit.get_coords() for unit in binding.slots},
    }


def tactical_review(games, seeds, model_seeds, arms, objective_coords):
    """Review each paired policy independently before comparing phases."""
    indexed = {(entry["game"]["seed"], entry["game"]["policy_id"]): entry
               for entry in games}
    pairs = []
    for seed, model_seed in product(seeds, model_seeds):
        policies = {
            arm: _review_policy(indexed[seed, run_id(arm, model_seed)],
                                objective_coords)
            for arm in arms
        }
        left, right = policies.values()
        pairs.append({
            "seed": seed, "model_seed": model_seed, "policies": policies,
            "matching_phase_records": {
                phase: left[phase] == right[phase]
                for phase in ("opening", "first_response")
            },
        })
    return {"descriptive_only": True, "pairs": pairs}


def _review_policy(entry, objective_coords):
    game = entry["game"]
    sample = next((row for row in game["objective_control"]
                   if row["boundary"] == "cycle_start"
                   and any(row["airborne_control"])), None)
    opening = _review_phase(entry, 1)
    if sample is None:
        response = {"absent": "no qualifying cycle"}
    else:
        response = _review_phase(entry, sample["cycle"])
        response["airborne_occupied_at_cycle_start"] = [
            coords for coords, occupied in
            zip(objective_coords, sample["airborne_control"], strict=True)
            if occupied
        ]
    return {"policy_id": game["policy_id"], "opening": opening,
            "first_response": response}


def _review_phase(entry, cycle):
    game, trace = entry["game"], entry["trace"]
    boundary = {row["boundary"]: row for row in trace["learner_movement"]
                if row["cycle"] == cycle}
    if not boundary:
        return {"cycle": cycle, "absent": "core ended before movement"}
    transitions = trace["transitions"]
    orders = [order for step in transitions for order in step["orders"]
              if order["turn_number"] == cycle and order["role"] == "learner"]
    player = game["seats"][game["evaluated_seat"]]["player"]
    events = {
        key: [event for step in transitions for event in step[key]
              if event["turn_number"] == cycle
              and event["player_name"] == player]
        for key in ("defensive_fire", "combats")
    }
    # The following cycle start or terminal sample also reflects intervening
    # combat. Report it separately from the movement-end snapshot.
    after_turn = next(
        (row for row in game["objective_control"]
         if row["cycle"] > cycle or row["boundary"] == "terminal"), None,
    )
    return {"cycle": cycle, **boundary, "orders": orders, **events,
            "control_after_turn": after_turn}
