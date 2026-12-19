"""Validated chess positions with controlled move history."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from io import StringIO

import chess.pgn

import chess


class InvalidPositionError(ValueError):
    """Raised when a FEN does not describe a valid chess position."""


class IllegalMoveError(ValueError):
    """Raised when a move is malformed or illegal in the current position."""


class BoardInteractionError(RuntimeError):
    """Raised when a caller attempts an action disallowed by the board mode."""


class BoardMode(str, Enum):
    """Define how a learner may interact with a board."""

    POSITION_EDITOR = "position_editor"
    PUZZLE = "puzzle"
    ANALYSIS = "analysis"
    TUTOR_CONTROLLED = "tutor_controlled"


class MoveActor(str, Enum):
    """Identify the actor responsible for a position change."""

    LEARNER = "learner"
    TUTOR = "tutor"
    SYSTEM = "system"


@dataclass(frozen=True)
class PositionSnapshot:
    """Capture the immutable state needed to restore a position."""

    starting_fen: str
    current_fen: str
    moves_uci: tuple[str, ...]


def parse_fen(fen: str) -> chess.Board:
    """Parse a FEN and reject positions that fail python-chess validity checks.

    Args:
        fen: FEN string to parse; surrounding whitespace is ignored.

    Returns:
        A new mutable ``python-chess`` board for the position.

    Raises:
        InvalidPositionError: If the input is empty, cannot be parsed, or
            describes an invalid chess position.
    """
    if not isinstance(fen, str) or not fen.strip():
        raise InvalidPositionError("FEN must be a non-empty string.")

    try:
        board = chess.Board(fen.strip())
    except (TypeError, ValueError) as exc:
        raise InvalidPositionError(f"Could not parse FEN: {exc}") from exc

    if not board.is_valid():
        raise InvalidPositionError("FEN does not describe a valid chess position.")
    return board


class Position:
    """A validated chess position with a replayable move history."""

    def __init__(
        self,
        fen: str = chess.STARTING_FEN,
        mode: BoardMode = BoardMode.ANALYSIS,
    ) -> None:
        """Create a position from a valid FEN and interaction mode.

        The supplied FEN becomes both the current position and the reset point;
        subsequent moves are tracked in UCI notation.

        Args:
            fen: Valid starting position. Defaults to the standard initial
                chess position.
            mode: Interaction policy used to authorize later changes.

        Raises:
            InvalidPositionError: If ``fen`` is not a valid chess position.
        """
        self._board = parse_fen(fen)
        self._starting_fen = self._board.fen(en_passant="fen")
        self.mode = mode

    @classmethod
    def from_snapshot(
        cls,
        snapshot: PositionSnapshot,
        mode: BoardMode = BoardMode.ANALYSIS,
    ) -> Position:
        """Restore a position and verify its saved move history.

        The saved UCI moves are replayed from ``starting_fen``. Restoration
        fails if a move is illegal or the resulting position does not match
        ``current_fen``.

        Args:
            snapshot: Starting FEN, expected current FEN, and moves to replay.
            mode: Interaction policy for the restored position.

        Returns:
            A position reconstructed from the snapshot.

        Raises:
            InvalidPositionError: If either FEN is invalid, a move is illegal,
                or the replayed state differs from the saved current state.
        """
        position = cls(snapshot.starting_fen, mode=mode)
        for move_uci in snapshot.moves_uci:
            position.apply_uci(move_uci, actor=MoveActor.SYSTEM)
        if position.fen != parse_fen(snapshot.current_fen).fen(en_passant="fen"):
            raise InvalidPositionError(
                "Saved move history does not match the saved current position."
            )
        return position

    @classmethod
    def from_pgn(
        cls,
        pgn_text: str,
        mode: BoardMode = BoardMode.ANALYSIS,
    ) -> Position:
        """Create a position from the main line of a PGN."""
        game = chess.pgn.read_game(StringIO(pgn_text))
        if game is None:
            raise InvalidPositionError("PGN does not contain a chess game.")
        if game.errors:
            raise InvalidPositionError(f"PGN contains errors: {game.errors[0]}")

        starting_fen = game.board().fen(en_passant="fen")
        position = cls(starting_fen, mode=mode)
        for move in game.mainline_moves():
            position.apply_uci(move.uci(), actor=MoveActor.SYSTEM)
        return position

    @property
    def board(self) -> chess.Board:
        """Return a defensive copy of the current board and its move stack.

        Mutating the returned board does not change this ``Position``.
        """
        return self._board.copy(stack=True)

    @property
    def fen(self) -> str:
        """Return the current position in FEN format."""
        return self._board.fen(en_passant="fen")

    @property
    def starting_fen(self) -> str:
        """Return the FEN from which this position started."""
        return self._starting_fen

    @property
    def move_history(self) -> tuple[str, ...]:
        """Return all moves from the starting position in UCI format."""
        return tuple(move.uci() for move in self._board.move_stack)

    def game_status(self) -> dict[str, bool]:
        """Return check, checkmate, and stalemate flags for this position."""
        return {
            "is_check": self._board.is_check(),
            "is_checkmate": self._board.is_checkmate(),
            "is_stalemate": self._board.is_stalemate(),
        }

    def snapshot(self) -> PositionSnapshot:
        """Return the state needed to persist and restore this position."""
        return PositionSnapshot(
            starting_fen=self._starting_fen,
            current_fen=self.fen,
            moves_uci=self.move_history,
        )

    def to_pgn(self) -> str:
        """Return the move history as a PGN game."""
        game = chess.pgn.Game()
        if self._starting_fen != chess.STARTING_FEN:
            game.setup(chess.Board(self._starting_fen))
        node = game
        for move in self._board.move_stack:
            node = node.add_variation(move)
        return str(game)

    def load_fen(
        self,
        fen: str,
        actor: MoveActor = MoveActor.LEARNER,
    ) -> None:
        """Replace the current position and clear its previous move history.

        Args:
            fen: Valid FEN that becomes the new reset point.
            actor: Identity used to enforce the board's interaction mode.

        Raises:
            BoardInteractionError: If ``actor`` is not allowed to edit the
                current board.
            InvalidPositionError: If ``fen`` is not a valid chess position.
        """
        self._check_control(actor)
        board = parse_fen(fen)
        self._board = board
        self._starting_fen = board.fen(en_passant="fen")

    def apply_uci(
        self,
        move_uci: str,
        actor: MoveActor = MoveActor.LEARNER,
    ) -> chess.Move:
        """Validate, apply, and return a move in UCI notation.

        Args:
            move_uci: UCI move to apply in the current position.
            actor: Identity used to enforce the board's interaction mode.

        Returns:
            The parsed move that was pushed onto the board.

        Raises:
            BoardInteractionError: If ``actor`` is not allowed to change the
                current board.
            IllegalMoveError: If the move is malformed or illegal.
        """
        self._check_control(actor)
        try:
            move = self._board.parse_uci(move_uci.strip())
        except (AttributeError, TypeError, ValueError) as exc:
            raise IllegalMoveError(
                f"Invalid or illegal UCI move '{move_uci}'."
            ) from exc
        self._board.push(move)
        return move

    def undo(self, actor: MoveActor = MoveActor.LEARNER) -> chess.Move | None:
        """Remove and return the most recent move, if any.

        Args:
            actor: Identity used to enforce the board's interaction mode.

        Returns:
            The undone move, or ``None`` when the position has no move history.

        Raises:
            BoardInteractionError: If ``actor`` is not allowed to change the
                current board.
        """
        self._check_control(actor)
        if not self._board.move_stack:
            return None
        return self._board.pop()

    def reset(self, actor: MoveActor = MoveActor.LEARNER) -> None:
        """Restore the position to its starting FEN."""
        self._check_control(actor)
        self._board = parse_fen(self._starting_fen)

    def _check_control(self, actor: MoveActor) -> None:
        """Enforce the tutor-controlled board's learner interaction rule.

        Args:
            actor: Actor attempting to change the position.

        Raises:
            BoardInteractionError: If a learner attempts to change a
                tutor-controlled main board.
        """
        if self.mode is BoardMode.TUTOR_CONTROLLED and actor is MoveActor.LEARNER:
            raise BoardInteractionError(
                "The learner cannot change the tutor-controlled main board directly."
            )
