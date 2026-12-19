"""Data models for puzzle ingestion, filtering, and attempts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4


@dataclass(frozen=True)
class Puzzle:
    """A validated puzzle record and its complete alternating move line.

    ``moves_uci`` begins with the move that establishes the puzzle position.
    The learner's first solution move follows it; later entries alternate
    between learner moves and the puzzle's expected opponent responses.
    ``fen`` is the position before the setup move is played.
    """

    puzzle_id: str
    fen: str
    moves_uci: tuple[str, ...]
    rating: int
    rating_deviation: int
    popularity: int
    number_of_plays: int
    themes: tuple[str, ...] = ()
    opening_tags: tuple[str, ...] = ()
    game_url: str | None = None
    daily_date: str | None = None
    source: str = "lichess"

    @property
    def setup_move_uci(self) -> str:
        """Return the move that establishes the puzzle position."""
        return self.moves_uci[0]

    @property
    def solution_moves_uci(self) -> tuple[str, ...]:
        """Return the learner and opponent solution sequence."""
        return self.moves_uci[1:]


@dataclass(frozen=True)
class PuzzleFilters:
    """Optional filters for selecting puzzles."""

    minimum_rating: int | None = None
    maximum_rating: int | None = None
    theme: str | None = None
    opening_tag: str | None = None

    def __post_init__(self) -> None:
        """Validate rating bounds."""
        if self.minimum_rating is not None and self.minimum_rating < 0:
            raise ValueError("Minimum rating cannot be negative.")
        if self.maximum_rating is not None and self.maximum_rating < 0:
            raise ValueError("Maximum rating cannot be negative.")
        if (
            self.minimum_rating is not None
            and self.maximum_rating is not None
            and self.minimum_rating > self.maximum_rating
        ):
            raise ValueError("Minimum rating cannot exceed maximum rating.")


@dataclass(frozen=True)
class PuzzleImportError:
    """A rejected puzzle row and its validation message."""

    row_number: int
    puzzle_id: str
    message: str


@dataclass(frozen=True)
class PuzzleImportReport:
    """Summary and sample errors from a puzzle import."""

    imported_count: int
    invalid_count: int
    sample_errors: tuple[PuzzleImportError, ...]


@dataclass(frozen=True)
class PuzzleAttempt:
    """A learner's persisted attempt at a puzzle.

    ``moves_uci`` contains submitted learner moves in order, including legal
    incorrect attempts. ``completed_at`` is ``None`` while status is
    ``in_progress`` and is populated when the attempt becomes ``solved`` or
    ``failed``.
    """

    attempt_id: str
    learner_id: str
    puzzle_id: str
    started_at: datetime
    completed_at: datetime | None
    status: str
    moves_uci: tuple[str, ...]


@dataclass(frozen=True)
class PuzzleMoveResult:
    """Outcome of submitting one puzzle move."""

    correct: bool
    complete: bool
    opponent_move_uci: str | None = None


def new_attempt_id() -> str:
    """Create a unique puzzle attempt identifier."""
    return str(uuid4())
