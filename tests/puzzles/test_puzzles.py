"""Test puzzle import, filtering, attempts, and solution play."""

import csv
import json
from contextlib import contextmanager

import pytest

import chess
from src.database import DatabaseError
from src.memory.models import LearnerProfile
from src.memory.repository import MemoryRepository
from src.puzzles.dataset import (
    DatasetFormatError,
    import_puzzle_csv,
    parse_puzzle_row,
)
from src.puzzles.game import PuzzleGame
from src.puzzles.models import PuzzleFilters
from src.puzzles.repository import PuzzleRepository

FIELDS = (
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


def make_row(
    puzzle_id="00008",
    fen=chess.STARTING_FEN,
    moves="e2e4 e7e5",
    themes="fork middlegame",
    opening_tags="Sicilian",
):
    return {
        "PuzzleId": puzzle_id,
        "FEN": fen,
        "Moves": moves,
        "Rating": "1500",
        "RatingDeviation": "70",
        "Popularity": "90",
        "NbPlays": "200",
        "Themes": themes,
        "GameUrl": "",
        "OpeningTags": opening_tags,
        "DailyDate": "",
    }


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def test_puzzle_row_keeps_leading_zeroes_and_empty_optional_fields():
    puzzle = parse_puzzle_row(make_row())

    assert puzzle.puzzle_id == "00008"
    assert puzzle.setup_move_uci == "e2e4"
    assert puzzle.solution_moves_uci == ("e7e5",)
    assert puzzle.game_url is None
    assert puzzle.daily_date is None


def test_puzzle_row_accepts_negative_lichess_popularity():
    row = make_row()
    row["Popularity"] = "-47"

    puzzle = parse_puzzle_row(row)

    assert puzzle.popularity == -47


@pytest.mark.parametrize("field", ["Rating", "RatingDeviation", "NbPlays"])
def test_puzzle_row_rejects_negative_rating_metadata(field):
    row = make_row()
    row[field] = "-1"

    with pytest.raises(ValueError, match="cannot be negative"):
        parse_puzzle_row(row)


def test_import_skips_invalid_rows_and_supports_filtering(database, tmp_path):
    csv_path = tmp_path / "puzzles.csv"
    errors_path = tmp_path / "invalid-rows.csv"
    invalid_row = make_row(puzzle_id="badfen", fen="invalid")
    write_csv(csv_path, [make_row(), invalid_row])

    report = import_puzzle_csv(
        csv_path,
        database,
        batch_size=1,
        error_report_path=errors_path,
    )
    repository = PuzzleRepository(database)

    assert report.imported_count == 1
    assert report.invalid_count == 1
    assert report.sample_errors[0].row_number == 3
    assert len(errors_path.read_text(encoding="utf-8").splitlines()) == 2
    assert repository.get("00008").puzzle_id == "00008"
    assert repository.count(PuzzleFilters(theme="fork")) == 1
    assert repository.count(PuzzleFilters(opening_tag="Sicilian")) == 1
    assert repository.random(PuzzleFilters(theme="fork")).puzzle_id == "00008"


def test_sparse_tag_random_selection_seeks_the_tag_index(database, monkeypatch):
    with database.connection() as connection:
        connection.executemany(
            """
            INSERT INTO puzzles (
                puzzle_id, fen, moves_uci_json, rating, rating_deviation,
                popularity, number_of_plays, source
            ) VALUES (?, ?, ?, 1500, 70, 90, 200, 'test')
            """,
            (
                (f"{index:06d}", chess.STARTING_FEN, json.dumps(["e2e4", "e7e5"]))
                for index in range(6000)
            ),
        )
        connection.execute("""
            INSERT INTO puzzle_tags (puzzle_id, tag_type, tag)
            VALUES ('000000', 'theme', 'rare')
            """)

    monkeypatch.setattr(
        "src.puzzles.repository.secrets.randbelow",
        lambda upper_bound: upper_bound // 2,
    )
    original_connection = database.connection

    @contextmanager
    def connection_with_query_budget():
        with original_connection() as connection:
            remaining_callbacks = 50

            def stop_expensive_query():
                nonlocal remaining_callbacks
                remaining_callbacks -= 1
                return int(remaining_callbacks < 0)

            connection.set_progress_handler(stop_expensive_query, 100)
            yield connection

    monkeypatch.setattr(database, "connection", connection_with_query_budget)

    puzzle = PuzzleRepository(database).random(PuzzleFilters(theme="rare"))

    assert puzzle.puzzle_id == "000000"


def test_import_rejects_missing_header_columns(database, tmp_path):
    csv_path = tmp_path / "missing-columns.csv"
    csv_path.write_text("PuzzleId,FEN\n", encoding="utf-8")

    with pytest.raises(DatasetFormatError):
        import_puzzle_csv(csv_path, database)


def test_dataset_parser_rejects_illegal_solution_moves():
    with pytest.raises(ValueError, match="invalid or illegal"):
        parse_puzzle_row(make_row(moves="e2e5 e7e6"))


def test_puzzle_game_applies_setup_move_and_validates_solution():
    puzzle = parse_puzzle_row(make_row(moves="e2e4 e7e5 g1f3 b8c6"))
    game = PuzzleGame(puzzle)
    after_setup = game.board.fen()

    wrong = game.submit_move("d7d5")
    assert not wrong.correct
    assert game.board.fen() == after_setup

    first = game.submit_move("e7e5")
    assert first.correct
    assert first.opponent_move_uci == "g1f3"
    second = game.submit_move("b8c6")
    assert second.correct
    assert second.complete
    assert game.complete


def test_puzzle_game_plays_only_the_next_solution_move_when_requested():
    puzzle = parse_puzzle_row(make_row(moves="e2e4 e7e5 g1f3 b8c6"))
    game = PuzzleGame(puzzle)

    assert game.next_learner_move_uci() == "e7e5"
    move_uci, result = game.play_next_solution_move()

    assert move_uci == "e7e5"
    assert result.correct
    assert result.opponent_move_uci == "g1f3"
    assert not result.complete
    assert game.learner_moves_uci == ("e7e5",)
    assert game.board.piece_at(chess.parse_square("b8")) is not None
    assert game.board.piece_at(chess.parse_square("c6")) is None


def test_puzzle_attempts_persist_moves_and_result(database, tmp_path):
    csv_path = tmp_path / "puzzles.csv"
    write_csv(csv_path, [make_row()])
    import_puzzle_csv(csv_path, database)

    memory = MemoryRepository(database)
    memory.save_profile(LearnerProfile(learner_id="learner-1"))
    puzzles = PuzzleRepository(database)
    attempt_id = puzzles.create_attempt("learner-1", "00008")
    puzzles.record_attempt_move(attempt_id, "e7e5")
    puzzles.finish_attempt(attempt_id, solved=True)
    attempt = puzzles.list_attempts("learner-1")[0]

    assert attempt.attempt_id == attempt_id
    assert attempt.status == "solved"
    assert attempt.moves_uci == ("e7e5",)
    assert attempt.completed_at is not None
    assert memory.get_profile("learner-1").exercise_history == (attempt_id,)


def test_puzzle_attempt_requires_an_existing_learner_profile(database, tmp_path):
    csv_path = tmp_path / "puzzles.csv"
    write_csv(csv_path, [make_row()])
    import_puzzle_csv(csv_path, database)

    with pytest.raises(DatabaseError, match="FOREIGN KEY"):
        PuzzleRepository(database).create_attempt("unknown-learner", "00008")
