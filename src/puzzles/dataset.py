"""Validate, batch, and import Lichess puzzle CSV records."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import TextIO

import chess
from src.chess.position import InvalidPositionError, parse_fen
from src.database import Database
from src.puzzles.models import (
    Puzzle,
    PuzzleImportError,
    PuzzleImportReport,
)

REQUIRED_COLUMNS = (
    "PuzzleId",
    "FEN",
    "Moves",
    "Rating",
    "RatingDeviation",
    "Popularity",
    "NbPlays",
    "Themes",
    "GameUrl",
    "OpeningTags",
    "DailyDate",
)


class DatasetFormatError(ValueError):
    """Raised when a puzzle CSV does not have the expected structure."""


def parse_puzzle_row(row: dict[str, str], source: str = "lichess") -> Puzzle:
    """Validate and convert one row from a Lichess-shaped puzzle CSV.

    The first UCI move establishes the puzzle position; at least one following
    move must be present as the solution. Every move is replayed from the
    supplied FEN to reject malformed or illegal lines.

    Args:
        row: Mapping of CSV column names to string values.
        source: Dataset label stored with the resulting puzzle.

    Returns:
        A validated puzzle with moves and tags represented as tuples.

    Raises:
        InvalidPositionError: If the FEN is empty, malformed, or invalid.
        ValueError: If required values are missing, numeric values are invalid,
            or any move in the setup/solution line is illegal.
    """
    puzzle_id = (row.get("PuzzleId") or "").strip()
    if not puzzle_id:
        raise ValueError("PuzzleId is required.")

    fen = (row.get("FEN") or "").strip()
    board = parse_fen(fen)
    moves_uci = tuple((row.get("Moves") or "").split())
    if len(moves_uci) < 2:
        raise ValueError(
            "Moves must include a setup move and at least one solution move."
        )

    for move_uci in moves_uci:
        try:
            move = board.parse_uci(move_uci)
        except (chess.InvalidMoveError, chess.IllegalMoveError, ValueError) as exc:
            raise ValueError(
                f"Puzzle move sequence contains invalid or illegal move '{move_uci}'."
            ) from exc
        board.push(move)

    try:
        rating = int(row["Rating"])
        rating_deviation = int(row["RatingDeviation"])
        popularity = int(row["Popularity"])
        number_of_plays = int(row["NbPlays"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(
            "Rating, RatingDeviation, Popularity, and NbPlays must be integers."
        ) from exc

    if min(rating, rating_deviation, number_of_plays) < 0:
        raise ValueError("Rating, RatingDeviation, and NbPlays cannot be negative.")

    return Puzzle(
        puzzle_id=puzzle_id,
        fen=fen,
        moves_uci=moves_uci,
        rating=rating,
        rating_deviation=rating_deviation,
        popularity=popularity,
        number_of_plays=number_of_plays,
        themes=tuple((row.get("Themes") or "").split()),
        opening_tags=tuple((row.get("OpeningTags") or "").split()),
        game_url=(row.get("GameUrl") or "").strip() or None,
        daily_date=(row.get("DailyDate") or "").strip() or None,
        source=source,
    )


def import_puzzle_csv(
    csv_path: str | Path,
    database: Database,
    batch_size: int = 2_000,
    error_report_path: str | Path | None = None,
    sample_error_limit: int = 20,
) -> PuzzleImportReport:
    """Stream a puzzle CSV into the database and summarize rejected rows.

    Validated puzzles are upserted in batches, keeping memory use independent
    of the full dataset size. Invalid data rows are skipped; when requested,
    every rejected row is written to a separate CSV while only a bounded sample
    is retained in the returned report.

    Args:
        csv_path: Input CSV path. It must include all ``REQUIRED_COLUMNS``.
        database: Destination database; its schema must already be initialized.
        batch_size: Number of valid puzzles written per database transaction.
        error_report_path: Optional output path for row-level error details.
            Parent directories are created when needed.
        sample_error_limit: Maximum invalid-row examples included in the report.

    Returns:
        Counts of imported and invalid rows, plus up to
        ``sample_error_limit`` examples.

    Raises:
        ValueError: If ``batch_size`` is below one or
            ``sample_error_limit`` is negative.
        FileNotFoundError: If the input CSV does not exist.
        DatasetFormatError: If the CSV is empty or its header is incomplete.
        DatabaseError: If a database batch cannot be committed.
        OSError: If the input or optional error report cannot be opened or
            written.
    """
    if batch_size < 1:
        raise ValueError("Batch size must be at least one.")
    if sample_error_limit < 0:
        raise ValueError("Sample error limit cannot be negative.")

    source_path = Path(csv_path)
    if not source_path.is_file():
        raise FileNotFoundError(f"Puzzle dataset not found: {source_path}")

    invalid_count = 0
    imported_count = 0
    sample_errors: list[PuzzleImportError] = []
    batch: list[Puzzle] = []
    error_file: TextIO | None = None
    error_writer: csv.writer | None = None

    if error_report_path is not None:
        error_path = Path(error_report_path)
        error_path.parent.mkdir(parents=True, exist_ok=True)
        error_file = error_path.open("w", newline="", encoding="utf-8")
        error_writer = csv.writer(error_file)
        error_writer.writerow(("row_number", "puzzle_id", "error"))

    try:
        with source_path.open("r", newline="", encoding="utf-8-sig") as csv_file:
            reader = csv.DictReader(csv_file)
            if reader.fieldnames is None:
                raise DatasetFormatError(
                    "Puzzle dataset is empty or has no CSV header."
                )
            missing = [
                column for column in REQUIRED_COLUMNS if column not in reader.fieldnames
            ]
            if missing:
                raise DatasetFormatError(
                    f"Puzzle dataset is missing required columns: {', '.join(missing)}"
                )

            for row_number, row in enumerate(reader, start=2):
                try:
                    if None in row:
                        raise ValueError("Row has more values than the CSV header.")
                    puzzle = parse_puzzle_row(row)
                except (InvalidPositionError, TypeError, ValueError) as exc:
                    invalid_count += 1
                    error = PuzzleImportError(
                        row_number=row_number,
                        puzzle_id=(row.get("PuzzleId") or "").strip(),
                        message=str(exc),
                    )
                    if len(sample_errors) < sample_error_limit:
                        sample_errors.append(error)
                    if error_writer is not None:
                        error_writer.writerow(
                            (error.row_number, error.puzzle_id, error.message)
                        )
                    continue

                batch.append(puzzle)
                if len(batch) >= batch_size:
                    _store_batch(database, batch)
                    imported_count += len(batch)
                    batch.clear()

            if batch:
                _store_batch(database, batch)
                imported_count += len(batch)
    finally:
        if error_file is not None:
            error_file.close()

    return PuzzleImportReport(
        imported_count=imported_count,
        invalid_count=invalid_count,
        sample_errors=tuple(sample_errors),
    )


def _store_batch(database: Database, puzzles: list[Puzzle]) -> None:
    """Atomically upsert puzzles and replace their tag rows.

    Args:
        database: Destination database with the puzzle schema initialized.
        puzzles: Non-empty batch of validated puzzles to store.

    Raises:
        DatabaseError: If the puzzle rows or tags cannot be committed.
    """
    puzzle_rows = [
        (
            puzzle.puzzle_id,
            puzzle.fen,
            json.dumps(puzzle.moves_uci),
            puzzle.rating,
            puzzle.rating_deviation,
            puzzle.popularity,
            puzzle.number_of_plays,
            puzzle.game_url,
            puzzle.daily_date,
            puzzle.source,
        )
        for puzzle in puzzles
    ]
    tag_rows = [
        (puzzle.puzzle_id, tag_type, tag)
        for puzzle in puzzles
        for tag_type, tags in (
            ("theme", puzzle.themes),
            ("opening", puzzle.opening_tags),
        )
        for tag in tags
    ]
    with database.connection() as connection:
        connection.executemany(
            """
            INSERT INTO puzzles (
                puzzle_id, fen, moves_uci_json, rating, rating_deviation,
                popularity, number_of_plays, game_url, daily_date, source
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(puzzle_id) DO UPDATE SET
                fen = excluded.fen,
                moves_uci_json = excluded.moves_uci_json,
                rating = excluded.rating,
                rating_deviation = excluded.rating_deviation,
                popularity = excluded.popularity,
                number_of_plays = excluded.number_of_plays,
                game_url = excluded.game_url,
                daily_date = excluded.daily_date,
                source = excluded.source
            """,
            puzzle_rows,
        )
        connection.executemany(
            "DELETE FROM puzzle_tags WHERE puzzle_id = ?",
            ((puzzle.puzzle_id,) for puzzle in puzzles),
        )
        connection.executemany(
            "INSERT INTO puzzle_tags (puzzle_id, tag_type, tag) VALUES (?, ?, ?)",
            tag_rows,
        )
