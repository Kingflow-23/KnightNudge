"""Interactive board editing with validation at export time."""

from __future__ import annotations

import chess
from src.chess.position import InvalidPositionError, parse_fen


class PositionEditor:
    """Edits board placement and position metadata before validating a FEN."""

    def __init__(self, fen: str = chess.STARTING_FEN) -> None:
        """Initialize an editor from a valid position."""
        self._board = parse_fen(fen)

    def place_piece(self, square: str, piece_symbol: str) -> None:
        """Place a piece on a square."""
        square_index = _parse_square(square)
        try:
            piece = chess.Piece.from_symbol(piece_symbol)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Unknown chess piece symbol: {piece_symbol}") from exc
        self._board.set_piece_at(square_index, piece)

    def remove_piece(self, square: str) -> None:
        """Remove any piece from a square."""
        self._board.remove_piece_at(_parse_square(square))

    def set_side_to_move(self, side: str) -> None:
        """Set the side to move."""
        normalized = side.strip().lower()
        if normalized not in {"white", "black"}:
            raise ValueError("Side to move must be 'white' or 'black'.")
        self._board.turn = normalized == "white"

    def set_castling_rights(self, castling_fen: str) -> None:
        """Set castling rights from their FEN representation."""
        try:
            self._board.set_castling_fen(castling_fen)
        except ValueError as exc:
            raise ValueError(f"Invalid castling rights: {castling_fen}") from exc

    def set_en_passant_square(self, square: str | None) -> None:
        """Set or clear the en-passant target square."""
        self._board.ep_square = _parse_square(square) if square else None

    def export_fen(self) -> str:
        """Validate the edited position and export it as FEN."""
        if not self._board.is_valid():
            raise InvalidPositionError(
                "The edited board is not a valid chess position."
            )
        return self._board.fen(en_passant="fen")

    def preview_board(self) -> chess.Board:
        """Return a copy of the board without validating it."""
        return self._board.copy(stack=False)


def _parse_square(square: str) -> chess.Square:
    """Parse a case-insensitive algebraic square name.

    Args:
        square: Two-character square such as ``"e4"``.

    Returns:
        The corresponding ``python-chess`` square index.

    Raises:
        ValueError: If the value is not a valid algebraic square name.
    """
    try:
        return chess.parse_square(square.strip().lower())
    except (AttributeError, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid chess square: {square}") from exc
