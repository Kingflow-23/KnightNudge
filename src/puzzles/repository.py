"""SQLite-backed puzzle and attempt persistence."""

from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime

from src.database import Database
from src.memory.models import utc_now
from src.puzzles.models import (
    Puzzle,
    PuzzleAttempt,
    PuzzleFilters,
    new_attempt_id,
)


class PuzzleRepository:
    """Persist puzzles and learner puzzle attempts in the application database.

    Puzzle records and their tags are populated by the dataset importer. Attempt
    records are created and updated as learners work through a solution line.
    """

    def __init__(self, database: Database) -> None:
        """Bind the repository to its SQLite database.

        Args:
            database: Initialized or initializable application database.
        """
        self.database = database

    def count(self, filters: PuzzleFilters | None = None) -> int:
        """Count stored puzzles that satisfy every supplied filter.

        Args:
            filters: Optional rating, theme, and opening-tag constraints. When
                omitted, all stored puzzles are counted.

        Returns:
            The number of matching puzzle records.
        """
        filter_options = filters or PuzzleFilters()
        with self.database.connection() as connection:
            tagged_filter = _tagged_filter_sql(filter_options)
            if tagged_filter is None:
                where_sql, parameters = _filter_sql(filter_options)
                query = f"SELECT COUNT(*) AS count FROM puzzles p {where_sql}"
            else:
                conditions_sql, parameters = tagged_filter
                query = f"""
                    SELECT COUNT(*) AS count
                    FROM puzzle_tags pt
                    JOIN puzzles p ON p.puzzle_id = pt.puzzle_id
                    WHERE {conditions_sql}
                    """
            row = connection.execute(query, parameters).fetchone()
        return int(row["count"])

    def available_tags(self) -> dict[str, tuple[str, ...]]:
        """Return the distinct theme and opening tags present in the dataset."""
        with self.database.connection() as connection:
            rows = connection.execute("""
                SELECT DISTINCT tag_type, tag
                FROM puzzle_tags
                ORDER BY tag_type, tag
                """).fetchall()
        tags: dict[str, list[str]] = {"theme": [], "opening": []}
        for row in rows:
            tags[row["tag_type"]].append(row["tag"])
        return {tag_type: tuple(values) for tag_type, values in tags.items()}

    def get(self, puzzle_id: str) -> Puzzle | None:
        """Load a puzzle and its tags by identifier.

        Args:
            puzzle_id: Dataset identifier of the puzzle to retrieve.

        Returns:
            The matching puzzle, or ``None`` if the identifier is not stored.
        """
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT * FROM puzzles WHERE puzzle_id = ?",
                (puzzle_id,),
            ).fetchone()
            return _puzzle_from_row(connection, row) if row is not None else None

    def list(
        self,
        filters: PuzzleFilters | None = None,
        limit: int = 50,
    ) -> tuple[Puzzle, ...]:
        """List matching puzzles in ascending rating and ID order.

        Args:
            filters: Optional rating, theme, and opening-tag constraints.
            limit: Maximum number of puzzles to return; must be positive.

        Returns:
            A deterministic tuple containing at most ``limit`` puzzles.

        Raises:
            ValueError: If ``limit`` is less than one.
        """
        if limit < 1:
            raise ValueError("Puzzle list limit must be at least one.")
        where_sql, parameters = _filter_sql(filters or PuzzleFilters())
        with self.database.connection() as connection:
            rows = connection.execute(
                f"""
                SELECT p.* FROM puzzles p
                {where_sql}
                ORDER BY p.rating, p.puzzle_id
                LIMIT ?
                """,
                (*parameters, limit),
            ).fetchall()
            return tuple(_puzzle_from_row(connection, row) for row in rows)

    def random(self, filters: PuzzleFilters | None = None) -> Puzzle | None:
        """Select a matching puzzle from a randomized pivot.

        Untagged filters scan puzzles in row-ID order. Tag-filtered queries
        pivot from a random puzzle ID and seek through the tag index, avoiding
        a scan of the full puzzle table for sparse tags. Both paths wrap to
        earlier candidates when needed; neither guarantees a statistically
        uniform selection.

        Args:
            filters: Optional rating, theme, and opening-tag constraints.

        Returns:
            A matching puzzle, or ``None`` when no puzzle satisfies the filters.
        """
        filter_options = filters or PuzzleFilters()
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT MAX(rowid) AS max_rowid FROM puzzles"
            ).fetchone()
            maximum_rowid = row["max_rowid"] if row is not None else None
            if maximum_rowid is None:
                return None

            start_rowid = secrets.randbelow(maximum_rowid) + 1
            if filter_options.theme or filter_options.opening_tag:
                pivot = connection.execute(
                    """
                    SELECT puzzle_id FROM puzzles
                    WHERE rowid >= ?
                    ORDER BY rowid
                    LIMIT 1
                    """,
                    (start_rowid,),
                ).fetchone()
                if pivot is None:
                    pivot = connection.execute(
                        "SELECT puzzle_id FROM puzzles ORDER BY rowid LIMIT 1"
                    ).fetchone()
                if pivot is None:
                    return None
                return _random_tagged_puzzle(connection, filter_options, pivot)

            where_sql, parameters = _filter_sql(filter_options)
            for comparison in (">=", "<"):
                candidate = connection.execute(
                    f"""
                    SELECT p.* FROM puzzles p
                    {where_sql} AND p.rowid {comparison} ?
                    ORDER BY p.rowid
                    LIMIT 1
                    """,
                    (*parameters, start_rowid),
                ).fetchone()
                if candidate is not None:
                    return _puzzle_from_row(connection, candidate)
            return None

    def create_attempt(self, learner_id: str, puzzle_id: str) -> str:
        """Create an empty in-progress attempt for a learner and puzzle.

        Args:
            learner_id: Identifier of the learner who owns the attempt.
            puzzle_id: Identifier of the puzzle being attempted.

        Returns:
            The newly generated attempt identifier.

        Raises:
            DatabaseError: If the learner or puzzle does not exist or storage
                fails.
        """
        attempt_id = new_attempt_id()
        now = utc_now().isoformat()
        with self.database.connection() as connection:
            connection.execute(
                """
                INSERT INTO puzzle_attempts (
                    attempt_id, learner_id, puzzle_id, started_at,
                    completed_at, status, moves_uci_json
                ) VALUES (?, ?, ?, ?, NULL, 'in_progress', '[]')
                """,
                (attempt_id, learner_id, puzzle_id, now),
            )
        return attempt_id

    def record_attempt_move(
        self,
        attempt_id: str,
        move_uci: str,
        solved: bool | None = None,
    ) -> None:
        """Append one submitted move to an in-progress attempt.

        This method records the supplied UCI string without validating chess
        legality or puzzle correctness; callers must validate moves before
        persisting them. Incorrect submissions are still part of the attempt
        history. When ``solved`` is provided, the move and terminal attempt
        status are persisted atomically.

        Args:
            attempt_id: Identifier of the attempt to update.
            move_uci: UCI-formatted move submitted by the learner.
            solved: ``True`` to finish as solved, ``False`` to finish as failed,
                or ``None`` to leave the attempt in progress.

        Raises:
            KeyError: If no attempt with ``attempt_id`` exists.
            ValueError: If the attempt has already been completed.
            DatabaseError: If reading or updating the record fails.
        """
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """
                SELECT moves_uci_json, status FROM puzzle_attempts
                WHERE attempt_id = ?
                """,
                (attempt_id,),
            ).fetchone()
            if row is None:
                raise KeyError(f"Unknown puzzle attempt: {attempt_id}")
            if row["status"] != "in_progress":
                raise ValueError("Cannot add moves to a completed puzzle attempt.")
            moves = json.loads(row["moves_uci_json"])
            moves.append(move_uci)
            if solved is None:
                connection.execute(
                    """
                    UPDATE puzzle_attempts SET moves_uci_json = ?
                    WHERE attempt_id = ? AND status = 'in_progress'
                    """,
                    (json.dumps(moves), attempt_id),
                )
            else:
                connection.execute(
                    """
                    UPDATE puzzle_attempts
                    SET moves_uci_json = ?, status = ?, completed_at = ?
                    WHERE attempt_id = ? AND status = 'in_progress'
                    """,
                    (
                        json.dumps(moves),
                        "solved" if solved else "failed",
                        utc_now().isoformat(),
                        attempt_id,
                    ),
                )

    def finish_attempt(self, attempt_id: str, solved: bool) -> None:
        """Finish an in-progress attempt as solved or failed.

        Completion is terminal: only a record currently marked
        ``in_progress`` can be changed.

        Args:
            attempt_id: Identifier of the attempt to finish.
            solved: ``True`` for a successful solution; otherwise mark it failed.

        Raises:
            KeyError: If the attempt does not exist or is already complete.
            DatabaseError: If the update fails.
        """
        status = "solved" if solved else "failed"
        with self.database.connection() as connection:
            cursor = connection.execute(
                """
                UPDATE puzzle_attempts
                SET status = ?, completed_at = ?
                WHERE attempt_id = ? AND status = 'in_progress'
                """,
                (status, utc_now().isoformat(), attempt_id),
            )
            if cursor.rowcount != 1:
                raise KeyError(f"Unknown or completed puzzle attempt: {attempt_id}")

    def list_attempts(
        self,
        learner_id: str,
        limit: int = 50,
    ) -> tuple[PuzzleAttempt, ...]:
        """Return a learner's newest attempts first.

        Args:
            learner_id: Owner whose attempt records should be listed.
            limit: Maximum number of records to return; must be positive.

        Returns:
            Attempts ordered by their start timestamp, newest first.

        Raises:
            ValueError: If ``limit`` is less than one.
        """
        if limit < 1:
            raise ValueError("Attempt list limit must be at least one.")
        with self.database.connection() as connection:
            rows = connection.execute(
                """
                SELECT * FROM puzzle_attempts
                WHERE learner_id = ?
                ORDER BY started_at DESC
                LIMIT ?
                """,
                (learner_id, limit),
            ).fetchall()
        return tuple(_attempt_from_row(row) for row in rows)

    def get_attempt(self, attempt_id: str) -> PuzzleAttempt | None:
        """Load an attempt by identifier.

        Args:
            attempt_id: Identifier of the attempt to retrieve.

        Returns:
            The matching attempt, or ``None`` if it is not stored.
        """
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT * FROM puzzle_attempts WHERE attempt_id = ?",
                (attempt_id,),
            ).fetchone()
        return _attempt_from_row(row) if row is not None else None


def _filter_sql(filters: PuzzleFilters) -> tuple[str, tuple[object, ...]]:
    """Build parameterized SQL predicates for puzzle filters.

    Values are always returned separately from the SQL fragment and bound by
    the caller, so user-supplied filter values are not interpolated into SQL.

    Args:
        filters: Constraints to apply to rating and puzzle-tag columns.

    Returns:
        A ``WHERE`` clause fragment and its positional parameter values.
    """
    conditions, parameters = _rating_conditions(filters)
    for tag_type, tag in (
        ("theme", filters.theme),
        ("opening", filters.opening_tag),
    ):
        if tag:
            _append_tag_condition(conditions, parameters, tag_type, tag)
    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else "WHERE 1 = 1"
    return where_sql, tuple(parameters)


def _rating_conditions(
    filters: PuzzleFilters,
) -> tuple[list[str], list[object]]:
    """Build the shared rating predicates and their bound values."""
    conditions: list[str] = []
    parameters: list[object] = []
    if filters.minimum_rating is not None:
        conditions.append("p.rating >= ?")
        parameters.append(filters.minimum_rating)
    if filters.maximum_rating is not None:
        conditions.append("p.rating <= ?")
        parameters.append(filters.maximum_rating)
    return conditions, parameters


def _tagged_filter_sql(
    filters: PuzzleFilters,
) -> tuple[str, tuple[object, ...]] | None:
    """Build predicates for the selected tag and any additional filters."""
    if filters.theme:
        tag_type, tag = "theme", filters.theme
        other_tag_type, other_tag = "opening", filters.opening_tag
    elif filters.opening_tag:
        tag_type, tag = "opening", filters.opening_tag
        other_tag_type, other_tag = "theme", filters.theme
    else:
        return None

    conditions = ["pt.tag_type = ?", "pt.tag = ?"]
    parameters: list[object] = [tag_type, tag]
    rating_conditions, rating_parameters = _rating_conditions(filters)
    conditions.extend(rating_conditions)
    parameters.extend(rating_parameters)
    if other_tag:
        _append_tag_condition(
            conditions,
            parameters,
            other_tag_type,
            other_tag,
            alias="other_tag",
        )
    return " AND ".join(conditions), tuple(parameters)


def _append_tag_condition(
    conditions: list[str],
    parameters: list[object],
    tag_type: str,
    tag: str,
    alias: str = "pt",
) -> None:
    """Append one correlated tag predicate and its bound values."""
    conditions.append(f"""
        EXISTS (
            SELECT 1 FROM puzzle_tags {alias}
            WHERE {alias}.puzzle_id = p.puzzle_id
              AND {alias}.tag_type = ?
              AND {alias}.tag = ?
        )
        """)
    parameters.extend((tag_type, tag))


def _random_tagged_puzzle(
    connection: sqlite3.Connection,
    filters: PuzzleFilters,
    pivot: sqlite3.Row,
) -> Puzzle | None:
    """Select a tag-filtered puzzle by seeking through the tag index.

    The pivot comes from a random puzzle row. Searching tag-index entries from
    that puzzle ID avoids probing every puzzle row when a tag is sparse.
    """
    tagged_filter = _tagged_filter_sql(filters)
    if tagged_filter is None:
        return None
    conditions_sql, parameters = tagged_filter

    for comparison in (">=", "<"):
        row = connection.execute(
            f"""
            SELECT p.* FROM puzzle_tags pt
            JOIN puzzles p ON p.puzzle_id = pt.puzzle_id
            WHERE {conditions_sql}
              AND pt.puzzle_id {comparison} ?
            ORDER BY pt.puzzle_id
            LIMIT 1
            """,
            (*parameters, pivot["puzzle_id"]),
        ).fetchone()
        if row is not None:
            return _puzzle_from_row(connection, row)
    return None


def _puzzle_from_row(
    connection: sqlite3.Connection,
    row: sqlite3.Row,
) -> Puzzle:
    """Convert a puzzle database row and its tag rows into a domain object.

    Args:
        connection: Open connection used to read the puzzle's tags.
        row: Row selected from the ``puzzles`` table.

    Returns:
        A ``Puzzle`` whose move sequence and tags are immutable tuples.
    """
    tags = connection.execute(
        "SELECT tag_type, tag FROM puzzle_tags WHERE puzzle_id = ?",
        (row["puzzle_id"],),
    ).fetchall()
    themes = tuple(item["tag"] for item in tags if item["tag_type"] == "theme")
    opening_tags = tuple(item["tag"] for item in tags if item["tag_type"] == "opening")
    return Puzzle(
        puzzle_id=row["puzzle_id"],
        fen=row["fen"],
        moves_uci=tuple(json.loads(row["moves_uci_json"])),
        rating=row["rating"],
        rating_deviation=row["rating_deviation"],
        popularity=row["popularity"],
        number_of_plays=row["number_of_plays"],
        themes=themes,
        opening_tags=opening_tags,
        game_url=row["game_url"],
        daily_date=row["daily_date"],
        source=row["source"],
    )


def _attempt_from_row(row: sqlite3.Row) -> PuzzleAttempt:
    """Convert a stored puzzle-attempt row into its domain representation.

    Args:
        row: Row selected from the ``puzzle_attempts`` table.

    Returns:
        An attempt with ISO timestamps parsed into ``datetime`` objects and
        the stored UCI move sequence converted to a tuple.
    """
    return PuzzleAttempt(
        attempt_id=row["attempt_id"],
        learner_id=row["learner_id"],
        puzzle_id=row["puzzle_id"],
        started_at=datetime.fromisoformat(row["started_at"]),
        completed_at=(
            datetime.fromisoformat(row["completed_at"]) if row["completed_at"] else None
        ),
        status=row["status"],
        moves_uci=tuple(json.loads(row["moves_uci_json"])),
    )
