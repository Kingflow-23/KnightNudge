"""Command-line importer for the Lichess puzzle dataset."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.database import Database
from src.puzzles.dataset import import_puzzle_csv


def main() -> int:
    """Import a puzzle CSV and return a process exit status."""
    parser = argparse.ArgumentParser(
        description="Validate and import a Lichess puzzle CSV into SQLite."
    )
    parser.add_argument("csv_path", type=Path, help="Path to the puzzle CSV file")
    parser.add_argument(
        "--database",
        type=Path,
        default=Path("data/knightnudge.sqlite3"),
        help="SQLite database path (default: data/knightnudge.sqlite3)",
    )
    parser.add_argument(
        "--errors",
        type=Path,
        help="Optional CSV path for row-level import errors",
    )
    args = parser.parse_args()

    database = Database(args.database)
    database.initialize()
    report = import_puzzle_csv(args.csv_path, database, error_report_path=args.errors)
    print(
        f"Imported {report.imported_count} puzzles; "
        f"skipped {report.invalid_count} invalid rows."
    )
    for error in report.sample_errors:
        print(
            f"Row {error.row_number} (PuzzleId={error.puzzle_id or 'missing'}): "
            f"{error.message}"
        )
    if report.invalid_count and args.errors is None:
        print("Pass --errors PATH to save every invalid row to a report.")
    return 1 if report.invalid_count else 0


if __name__ == "__main__":
    raise SystemExit(main())
