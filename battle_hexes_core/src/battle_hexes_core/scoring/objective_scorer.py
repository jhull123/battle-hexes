import logging

from battle_hexes_core.combat.combat import Combat
from battle_hexes_core.combat.combatresult import CombatResult
from battle_hexes_core.combat.combatresults import CombatResults
from battle_hexes_core.game.game import Game
from battle_hexes_core.game.objective_state import live_objective_state
from battle_hexes_core.scoring.objective_control import (
    objective_control_scoring_seats,
)

logger = logging.getLogger(__name__)


class ObjectiveScorer:
    """Award points for objectives held at the end of movement."""

    def recalculate_scenario_victory(self, game: Game) -> int | None:
        """Recalculate scenario-driven victory scoring when configured."""
        points = self._award_scenario_objective_control(game)
        game.update_game_status()
        return points

    def award_hold_objectives(self, game: Game) -> int:
        """Award points for the active scenario scoring method."""
        scenario_points = self._award_scenario_objective_control(game)
        if scenario_points is not None:
            game.update_game_status()
            return scenario_points

        current_player = game.get_current_player()
        score_tracker = game.get_score_tracker()
        eligible_unit_ids = {
            unit.get_id()
            for unit in game.get_board().get_units_for_player(current_player)
        } - self._get_engaged_unit_ids(game)
        held_objectives = self._get_held_objectives(game, eligible_unit_ids)
        total_points = sum(objective.points for objective in held_objectives)

        if total_points:
            score_tracker.add_points(current_player, total_points)
            self._log_awarded_points(
                current_player.name, total_points, held_objectives
            )

        game.update_game_status()
        return total_points

    def award_hold_objectives_after_combat(
        self, game: Game, combat_results: CombatResults
    ) -> int:
        """Award points for surviving attackers on objectives."""
        scenario_points = self._award_scenario_objective_control(game)
        if scenario_points is not None:
            game.update_game_status()
            return scenario_points

        current_player = game.get_current_player()
        score_tracker = game.get_score_tracker()
        eligible_attacker_ids = self._get_eligible_attacker_ids(
            combat_results, current_player
        )
        held_objectives = self._get_held_objectives(
            game, eligible_attacker_ids
        )
        total_points = sum(objective.points for objective in held_objectives)
        if total_points:
            score_tracker.add_points(current_player, total_points)
            self._log_awarded_points(
                current_player.name, total_points, held_objectives
            )
        game.update_game_status()
        return total_points

    def _award_scenario_objective_control(self, game: Game) -> int | None:
        """Apply objective-control scoring when configured in metadata."""
        scoring_seats = objective_control_scoring_seats(game)
        if not scoring_seats:
            return None

        scoring_seat = scoring_seats[0]  # Preserve the first matching seat.
        scoring_player = game.get_players()[scoring_seat]
        objectives = live_objective_state(game)
        occupied_count = sum(
            scoring_seat in state.occupying_seats for state in objectives
        )
        opponent_score = len(objectives) - occupied_count

        score_tracker = game.get_score_tracker()
        score_tracker.set_score(scoring_player, occupied_count)
        for player in game.get_players():
            if player is not scoring_player:
                score_tracker.set_score(player, opponent_score)

        return occupied_count

    def _get_eligible_attacker_ids(
        self, combat_results: CombatResults, current_player
    ) -> set[str]:
        """Return attacker IDs that remain eligible after combat."""
        eligible_attacker_ids = set()
        for battle in combat_results.get_battles():
            participants = battle.get_battle_participants()
            if participants is None:
                continue
            if battle.get_combat_result() == CombatResult.ATTACKER_RETREAT_2:
                continue
            attackers, _ = participants
            for attacker in attackers:
                if current_player.owns(attacker):
                    eligible_attacker_ids.add(attacker.get_id())
        return eligible_attacker_ids

    def _get_engaged_unit_ids(self, game: Game) -> set[str]:
        """Return IDs of units engaged in combat."""
        return {
            unit.get_id()
            for attackers, defenders in Combat(game).find_combat()
            for unit in attackers + defenders
        }

    def _get_held_objectives(
        self, game: Game, eligible_unit_ids: set[str]
    ) -> list:
        """Return hold objectives occupied by eligible units."""
        return [
            state.objective for state in live_objective_state(game)
            if state.objective.type == "hold"
            and not eligible_unit_ids.isdisjoint(state.occupying_unit_ids)
        ]

    def _log_awarded_points(
        self, player_name: str, total_points: int, held_objectives: list
    ) -> None:
        """Log awarded points for held objectives."""
        logger.info(
            "Awarded %s points to %s for holding objectives at %s.",
            total_points,
            player_name,
            [objective.coords for objective in held_objectives],
        )
