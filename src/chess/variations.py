"""Independent analysis variations derived from a main position."""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import uuid4

import chess
from src.chess.position import BoardMode, MoveActor, Position


@dataclass
class Variation:
    """A named position that can evolve independently."""

    name: str
    starting_fen: str
    variation_id: str = field(default_factory=lambda: str(uuid4()))
    position: Position = field(init=False, repr=False)

    def __post_init__(self) -> None:
        """Initialize the variation's validated position."""
        self.position = Position(self.starting_fen, mode=BoardMode.ANALYSIS)
        self.starting_fen = self.position.fen

    def to_payload(self) -> dict:
        """Convert this variation to its API representation."""
        return {
            "variation_id": self.variation_id,
            "name": self.name,
            "starting_fen": self.starting_fen,
            "fen": self.position.fen,
            "moves_uci": self.position.move_history,
            **self.position.game_status(),
        }


class VariationManager:
    """Creates independent analysis lines from a main position."""

    def __init__(self) -> None:
        """Create an empty variation manager."""
        self._variations: dict[str, Variation] = {}

    def create(self, main_position: Position, name: str = "Variation") -> Variation:
        """Create a variation from the main position's current FEN."""
        variation = Variation(name=name, starting_fen=main_position.fen)
        self._variations[variation.variation_id] = variation
        return variation

    def get(self, variation_id: str) -> Variation:
        """Return a variation by ID."""
        try:
            return self._variations[variation_id]
        except KeyError as exc:
            raise KeyError(f"Unknown variation: {variation_id}") from exc

    def list(self) -> tuple[Variation, ...]:
        """Return all variations in creation order."""
        return tuple(self._variations.values())

    def delete(self, variation_id: str) -> None:
        """Delete a variation by ID."""
        try:
            del self._variations[variation_id]
        except KeyError as exc:
            raise KeyError(f"Unknown variation: {variation_id}") from exc

    def play(self, variation_id: str, move_uci: str) -> chess.Move:
        """Apply a legal move to a variation."""
        return self.get(variation_id).position.apply_uci(
            move_uci,
            actor=MoveActor.LEARNER,
        )
