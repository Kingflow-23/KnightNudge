"""Bounded board highlight values."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import chess


@dataclass(frozen=True)
class BoardHighlights:
    """A bounded set of squares and moves to mark on a chessboard."""

    squares: frozenset[chess.Square] = frozenset()
    moves: tuple[chess.Move, ...] = ()
    limit: int = 4

    def __post_init__(self) -> None:
        """Ensure the highlight count and square indices are valid.

        Raises:
            ValueError: If the limit is below one, the number of marks exceeds
                the limit, or a square index is outside the board.
        """
        if self.limit < 1:
            raise ValueError("Highlight limit must be at least one.")
        if len(self.squares) + len(self.moves) > self.limit:
            raise ValueError(f"Highlights exceed the configured limit of {self.limit}.")
        if any(not 0 <= square < 64 for square in self.squares):
            raise ValueError("A highlighted square is outside the chessboard.")

    def to_payload(self) -> dict:
        """Serialize highlights using browser-friendly square and UCI values."""
        return {
            "squares": tuple(chess.square_name(square) for square in self.squares),
            "moves": tuple(move.uci() for move in self.moves),
            "limit": self.limit,
        }

    @classmethod
    def from_values(
        cls,
        squares: Iterable[chess.Square] = (),
        moves: Iterable[chess.Move | str] = (),
        limit: int = 4,
    ) -> BoardHighlights:
        """Create highlights from chess squares and moves or UCI strings."""
        parsed_moves: list[chess.Move] = []
        for move in moves:
            if isinstance(move, chess.Move):
                parsed_moves.append(move)
            else:
                try:
                    parsed_moves.append(chess.Move.from_uci(move))
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"Invalid highlighted move: {move}") from exc
        return cls(frozenset(squares), tuple(parsed_moves), limit)
