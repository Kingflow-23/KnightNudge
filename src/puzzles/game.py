"""Stateful validation of learner moves against a puzzle solution."""

from __future__ import annotations

import chess
from src.chess.position import IllegalMoveError, InvalidPositionError, parse_fen
from src.puzzles.models import Puzzle, PuzzleMoveResult


class PuzzleGame:
    """Validate learner moves against a puzzle's alternating solution line.

    The game applies the puzzle's initial setup move before accepting learner
    input. A correct learner move advances the line and automatically applies
    the next stored opponent response. Incorrect legal moves are reported but
    do not change the board or solution index.
    """

    def __init__(self, puzzle: Puzzle) -> None:
        """Create a game at the position established by the setup move.

        Args:
            puzzle: Puzzle with a legal setup move and at least one learner
                solution move.

        Raises:
            ValueError: If the puzzle does not contain a learner solution move.
            InvalidPositionError: If its FEN or setup move is invalid.
        """
        if not puzzle.solution_moves_uci:
            raise ValueError("Puzzle has no learner solution moves.")
        self.puzzle = puzzle
        self._board = parse_fen(puzzle.fen)
        self._solution_index = 0
        self._learner_moves: list[str] = []
        self._complete = False
        self._push_expected_setup_move()

    @property
    def board(self) -> chess.Board:
        """Return a copy of the current puzzle board."""
        return self._board.copy(stack=True)

    @property
    def complete(self) -> bool:
        """Return whether the learner completed the solution."""
        return self._complete

    @property
    def learner_moves_uci(self) -> tuple[str, ...]:
        """Return every legal learner move attempted, including mistakes.

        Malformed or illegal submissions raise before being appended.
        """
        return tuple(self._learner_moves)

    def to_payload(
        self,
        puzzle: Puzzle,
        attempt_id: str,
        status: str,
    ) -> dict:
        """Serialize a puzzle attempt without exposing the solution."""
        board = self.board
        return {
            "attempt_id": attempt_id,
            "status": status,
            "puzzle": {
                "puzzle_id": puzzle.puzzle_id,
                "fen": puzzle.fen,
                "rating": puzzle.rating,
                "themes": puzzle.themes,
                "opening_tags": puzzle.opening_tags,
                "game_url": puzzle.game_url,
            },
            "board_fen": board.fen(en_passant="fen"),
            "learner_moves_uci": self.learner_moves_uci,
            "complete": self.complete,
            "is_check": board.is_check(),
            "is_checkmate": board.is_checkmate(),
            "is_stalemate": board.is_stalemate(),
        }

    def submit_move(self, move_uci: str) -> PuzzleMoveResult:
        """Submit one learner move and advance the line only when it is correct.

        A legal but incorrect move is recorded in ``learner_moves_uci`` and
        returns ``correct=False`` without changing the board. Malformed or
        illegal UCI moves raise an error instead. For each correct learner
        move, the next opponent response is applied automatically when present.

        Args:
            move_uci: The learner's move in UCI notation.

        Returns:
            The correctness and completion state, plus any automatic opponent
            response in UCI notation.

        Raises:
            ValueError: If the puzzle is already complete.
            IllegalMoveError: If the submitted UCI move is malformed or illegal
                in the current position.
            InvalidPositionError: If stored puzzle solution data is invalid.
        """
        if self._complete:
            raise ValueError("This puzzle is already complete.")

        try:
            move = self._board.parse_uci(move_uci.strip())
        except (AttributeError, TypeError, ValueError) as exc:
            raise IllegalMoveError(
                f"Invalid or illegal UCI move '{move_uci}'."
            ) from exc

        expected = self.puzzle.moves_uci[self._solution_index]
        self._learner_moves.append(move.uci())
        if move.uci() != expected:
            return PuzzleMoveResult(correct=False, complete=False)

        self._board.push(move)
        self._solution_index += 1
        opponent_move = None
        if self._solution_index < len(self.puzzle.moves_uci):
            opponent_move = self._push_expected_opponent_move()

        self._complete = self._solution_index == len(self.puzzle.moves_uci)
        return PuzzleMoveResult(
            correct=True,
            complete=self._complete,
            opponent_move_uci=opponent_move,
        )

    def play_next_solution_move(self) -> tuple[str, PuzzleMoveResult]:
        """Play only the next expected learner move in the solution line.

        Returns:
            The played move in UCI notation and its normal move result.

        Raises:
            ValueError: If the puzzle is already complete.
        """
        if self._complete:
            raise ValueError("This puzzle is already complete.")
        move_uci = self.puzzle.moves_uci[self._solution_index]
        return move_uci, self.submit_move(move_uci)

    def next_learner_move_uci(self) -> str:
        """Return the next learner move without changing the puzzle board."""
        if self._complete:
            raise ValueError("This puzzle is already complete.")
        if self._solution_index >= len(self.puzzle.moves_uci):
            raise ValueError("This puzzle has no remaining learner move.")
        return self.puzzle.moves_uci[self._solution_index]

    def _push_expected_setup_move(self) -> None:
        """Apply the puzzle's first stored move before learner input.

        Raises:
            InvalidPositionError: If the setup move is illegal for the puzzle
                FEN.
        """
        try:
            setup_move = self._board.parse_uci(self.puzzle.setup_move_uci)
        except ValueError as exc:
            raise InvalidPositionError(
                f"Puzzle {self.puzzle.puzzle_id} has an illegal setup move."
            ) from exc
        self._board.push(setup_move)
        self._solution_index = 1

    def _push_expected_opponent_move(self) -> str:
        """Apply the next stored opponent response and return it in UCI.

        Raises:
            InvalidPositionError: If the stored response is illegal in the
                current puzzle position.
        """
        move_uci = self.puzzle.moves_uci[self._solution_index]
        try:
            move = self._board.parse_uci(move_uci)
        except ValueError as exc:
            raise InvalidPositionError(
                f"Puzzle {self.puzzle.puzzle_id} has an illegal response move."
            ) from exc
        self._board.push(move)
        self._solution_index += 1
        return move.uci()
