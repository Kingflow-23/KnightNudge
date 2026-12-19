"""Test puzzle filter counts and selection through the authenticated API."""

import csv

from fastapi.testclient import TestClient

import chess
from src.api.routes import create_app
from src.config import Settings
from src.puzzles.dataset import import_puzzle_csv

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


def _puzzle_row(
    puzzle_id: str,
    rating: int,
    themes: str,
    opening_tags: str,
) -> dict[str, str]:
    return {
        "PuzzleId": puzzle_id,
        "FEN": chess.STARTING_FEN,
        "Moves": "e2e4 e7e5",
        "Rating": str(rating),
        "RatingDeviation": "70",
        "Popularity": "90",
        "NbPlays": "200",
        "Themes": themes,
        "GameUrl": "",
        "OpeningTags": opening_tags,
        "DailyDate": "",
    }


def test_puzzle_count_and_random_selection_use_the_same_filters(tmp_path):
    app = create_app(Settings(database_path=tmp_path / "puzzle-filters.sqlite3"))
    csv_path = tmp_path / "puzzles.csv"
    rows = [
        _puzzle_row("fork-low", 1000, "fork middlegame", "Sicilian"),
        _puzzle_row("fork-high", 1500, "fork middlegame", "French"),
        _puzzle_row("pin-mid", 1200, "pin middlegame", "Sicilian"),
        _puzzle_row("fork-outside", 2200, "fork middlegame", "Sicilian"),
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    import_puzzle_csv(csv_path, app.state.services.database)

    with TestClient(app) as client:
        registration = client.post(
            "/api/auth/register",
            json={"username": "puzzle-filters", "password": "secure-password"},
        )
        assert registration.status_code == 200

        tags = client.get("/api/puzzles/tags")
        assert tags.status_code == 200
        assert tags.json() == {
            "themes": ["fork", "middlegame", "pin"],
            "opening_tags": ["French", "Sicilian"],
        }

        filters = {
            "minimum_rating": 800,
            "maximum_rating": 1600,
            "theme": "fork",
        }
        count = client.get("/api/puzzles/count", params=filters)
        assert count.status_code == 200
        assert count.json() == {"count": 2}

        with_opening = client.get(
            "/api/puzzles/count",
            params={**filters, "opening_tag": "Sicilian"},
        )
        assert with_opening.json() == {"count": 1}
        no_matches = client.get("/api/puzzles/count", params={"theme": "dork"})
        assert no_matches.json() == {"count": 0}

        selected = client.get("/api/puzzles/random", params=filters)
        assert selected.status_code == 200
        assert 800 <= selected.json()["puzzle"]["rating"] <= 1600
        assert "fork" in selected.json()["puzzle"]["themes"]

        selected_with_opening = client.get(
            "/api/puzzles/random",
            params={**filters, "opening_tag": "Sicilian"},
        )
        assert selected_with_opening.status_code == 200
        assert "Sicilian" in selected_with_opening.json()["puzzle"]["opening_tags"]

        invalid_range = client.get(
            "/api/puzzles/count",
            params={"minimum_rating": 1600, "maximum_rating": 800},
        )
        assert invalid_range.status_code == 422


def test_first_incorrect_legal_move_fails_attempt_and_is_saved_in_history(tmp_path):
    app = create_app(Settings(database_path=tmp_path / "failed-attempt.sqlite3"))
    csv_path = tmp_path / "puzzles.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerow(_puzzle_row("one-mistake", 1000, "fork", ""))
    import_puzzle_csv(csv_path, app.state.services.database)

    with TestClient(app) as client:
        registration = client.post(
            "/api/auth/register",
            json={"username": "failed-attempt", "password": "secure-password"},
        )
        assert registration.status_code == 200
        attempt = client.get("/api/puzzles/random").json()

        wrong_move = client.post(
            f"/api/puzzles/attempts/{attempt['attempt_id']}/moves",
            json={"uci": "d7d5"},
        )
        assert wrong_move.status_code == 200
        assert wrong_move.json()["correct"] is False
        assert wrong_move.json()["status"] == "failed"
        assert wrong_move.json()["complete"] is False
        assert (
            client.post(
                f"/api/puzzles/attempts/{attempt['attempt_id']}/moves",
                json={"uci": "e7e5"},
            ).status_code
            == 409
        )

        history = client.get("/api/history").json()["puzzle_attempts"]
        assert len(history) == 1
        assert history[0]["status"] == "failed"
        assert history[0]["moves_uci"] == ["d7d5"]
        assert history[0]["completed_at"] is not None

        retry = client.post(f"/api/puzzles/attempts/{attempt['attempt_id']}/retry")
        assert retry.status_code == 200
        assert retry.json()["status"] == "in_progress"
        assert retry.json()["puzzle"]["puzzle_id"] == "one-mistake"
        assert retry.json()["attempt_id"] != attempt["attempt_id"]
        assert (
            client.post(
                f"/api/puzzles/attempts/{retry.json()['attempt_id']}/retry"
            ).status_code
            == 409
        )


def test_show_correct_move_advances_only_one_learner_move(tmp_path):
    app = create_app(Settings(database_path=tmp_path / "puzzle-reveal.sqlite3"))
    csv_path = tmp_path / "puzzles.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()
        row = _puzzle_row("two-moves", 1000, "fork", "")
        row["Moves"] = "e2e4 e7e5 g1f3 b8c6"
        writer.writerow(row)
    import_puzzle_csv(csv_path, app.state.services.database)

    with TestClient(app) as client:
        registration = client.post(
            "/api/auth/register",
            json={"username": "puzzle-reveal", "password": "secure-password"},
        )
        assert registration.status_code == 200
        attempt = client.get("/api/puzzles/random").json()

        hint = client.get(f"/api/puzzles/attempts/{attempt['attempt_id']}/hint")
        assert hint.status_code == 200
        assert hint.json()["hint_move_uci"] == "e7e5"

        revealed = client.post(
            f"/api/puzzles/attempts/{attempt['attempt_id']}/show-correct-move"
        )

        assert revealed.status_code == 200
        payload = revealed.json()
        assert payload["revealed_move_uci"] == "e7e5"
        assert payload["opponent_move_uci"] == "g1f3"
        assert payload["status"] == "in_progress"
        assert payload["complete"] is False
        assert payload["learner_moves_uci"] == ["e7e5"]
        assert "moves_uci" not in payload["puzzle"]

        completed = client.post(
            f"/api/puzzles/attempts/{attempt['attempt_id']}/show-correct-move"
        )
        assert completed.status_code == 200
        assert completed.json()["revealed_move_uci"] == "b8c6"
        assert completed.json()["status"] == "solved"
