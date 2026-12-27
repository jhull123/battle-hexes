"""Resolve scenario metadata for objective-control scoring."""

from battle_hexes_core.game.game import Game


def objective_control_scoring_seats(game: Game) -> tuple[int, ...]:
    """Return matching seats in core order; callers decide on ambiguity."""
    victory = getattr(game, "victory", None)
    if victory is None or victory.method != "objective_control":
        return ()
    return tuple(
        seat for seat, player in enumerate(game.get_players())
        if any(victory.scoring_side in (faction.id, faction.name)
               for faction in player.factions)
    )
