"""Test saved-session conversations and deletion through authenticated routes."""

import sqlite3

from fastapi.testclient import TestClient

import chess
from src.api.routes import create_app
from src.config import Settings

CUSTOM_FEN = "rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR b KQkq g3 0 2"


def test_new_study_session_resets_the_board_to_starting_position(tmp_path):
    app = create_app(Settings(database_path=tmp_path / "new-session.sqlite3"))
    with TestClient(app) as client:
        client.post(
            "/api/auth/register",
            json={"username": "new-session-owner", "password": "secure-password"},
        )
        active = client.get("/api/sessions/active").json()
        client.put(
            f"/api/sessions/{active['session_id']}/position",
            json={"fen": CUSTOM_FEN},
        )

        new_session = client.post(
            "/api/sessions", json={"fen": chess.STARTING_FEN}
        ).json()

    assert new_session["fen"] == chess.STARTING_FEN
    assert new_session["starting_fen"] == chess.STARTING_FEN
    assert new_session["moves_uci"] == []


def test_loaded_position_is_saved_and_restored_after_login(tmp_path):
    database_path = tmp_path / "position-session.sqlite3"
    app = create_app(Settings(database_path=database_path))
    with TestClient(app) as client:
        client.post(
            "/api/auth/register",
            json={"username": "position-owner", "password": "secure-password"},
        )
        active = client.get("/api/sessions/active").json()

        updated = client.put(
            f"/api/sessions/{active['session_id']}/position",
            json={"fen": CUSTOM_FEN},
        )
        assert updated.status_code == 200
        assert updated.json()["fen"] == CUSTOM_FEN
        assert updated.json()["moves_uci"] == []
        with sqlite3.connect(database_path) as connection:
            stored_position = connection.execute(
                """
                SELECT starting_fen, current_fen, move_history_json
                FROM learning_sessions
                WHERE session_id = ?
                """,
                (active["session_id"],),
            ).fetchone()
        assert stored_position == (CUSTOM_FEN, CUSTOM_FEN, "[]")

        client.post("/api/auth/logout")
        client.post(
            "/api/auth/login",
            json={"username": "position-owner", "password": "secure-password"},
        )
        restored = client.get("/api/sessions/active")

    assert restored.status_code == 200
    assert restored.json()["session_id"] == active["session_id"]
    assert restored.json()["fen"] == CUSTOM_FEN
    assert restored.json()["starting_fen"] == CUSTOM_FEN
    assert restored.json()["moves_uci"] == []


def test_active_session_recovers_when_saved_history_does_not_match_fen(
    tmp_path,
    caplog,
):
    database_path = tmp_path / "recover-session.sqlite3"
    app = create_app(Settings(database_path=database_path))
    with TestClient(app) as client:
        client.post(
            "/api/auth/register",
            json={"username": "recovery-owner", "password": "secure-password"},
        )
        active = client.get("/api/sessions/active").json()
        with sqlite3.connect(database_path) as connection:
            connection.execute(
                """
                UPDATE learning_sessions
                SET current_fen = ?, move_history_json = ?
                WHERE session_id = ?
                """,
                (CUSTOM_FEN, '["e2e4"]', active["session_id"]),
            )

        recovered = client.get("/api/sessions/active")

    assert recovered.status_code == 200
    assert recovered.json()["session_id"] == active["session_id"]
    assert recovered.json()["fen"] == CUSTOM_FEN
    assert recovered.json()["starting_fen"] == CUSTOM_FEN
    assert recovered.json()["moves_uci"] == []
    assert "Recovered saved session" in caplog.text


def test_session_messages_are_saved_and_deleted_with_the_session(tmp_path):
    app = create_app(Settings(database_path=tmp_path / "saved-sessions.sqlite3"))
    with TestClient(app) as owner:
        owner.post(
            "/api/auth/register",
            json={"username": "session-owner", "password": "secure-password"},
        )
        session = owner.post("/api/sessions", json={}).json()

        message = owner.post(
            f"/api/sessions/{session['session_id']}/messages",
            json={"content": "  What does this move threaten?  "},
        )
        assert message.status_code == 200
        assert message.json()["content"] == "What does this move threaten?"
        assert message.json()["role"] == "user"
        assert owner.get(f"/api/sessions/{session['session_id']}/messages").json() == [
            message.json()
        ]

        assert (
            owner.post(
                f"/api/sessions/{session['session_id']}/messages",
                json={"content": "   "},
            ).status_code
            == 422
        )

        with TestClient(app) as stranger:
            stranger.post(
                "/api/auth/register",
                json={"username": "session-guest", "password": "secure-password"},
            )
            assert (
                stranger.delete(f"/api/sessions/{session['session_id']}").status_code
                == 404
            )

        deleted = owner.delete(f"/api/sessions/{session['session_id']}")
        assert deleted.status_code == 200
        assert deleted.json() == {"deleted": True}
        assert owner.get(f"/api/sessions/{session['session_id']}").status_code == 404
        assert owner.get("/api/history").json()["sessions"] == []


def test_active_session_is_resumed_without_duplicates_and_only_completed_sessions_are_saved(
    tmp_path,
):
    app = create_app(Settings(database_path=tmp_path / "session-lifecycle.sqlite3"))
    with TestClient(app) as client:
        client.post(
            "/api/auth/register",
            json={"username": "session-lifecycle", "password": "secure-password"},
        )

        first = client.get("/api/sessions/active").json()
        message = client.post(
            f"/api/sessions/{first['session_id']}/messages",
            json={"content": "Keep this study going."},
        ).json()
        reopened = client.get("/api/sessions/active").json()
        assert reopened["session_id"] == first["session_id"]
        assert client.get(
            f"/api/sessions/{reopened['session_id']}/messages"
        ).json() == [message]
        assert client.get("/api/history").json()["sessions"] == []

        next_session = client.post("/api/sessions", json={}).json()
        assert next_session["session_id"] != first["session_id"]
        assert (
            client.get("/api/sessions/active").json()["session_id"]
            == next_session["session_id"]
        )

        history = client.get("/api/history").json()["sessions"]
        assert [session["session_id"] for session in history] == [first["session_id"]]
        assert history[0]["status"] == "completed"
        assert len(client.get("/api/sessions").json()) == 2


def test_completed_session_can_be_continued_and_remains_owner_scoped(tmp_path):
    app = create_app(Settings(database_path=tmp_path / "resume-session.sqlite3"))
    with TestClient(app) as owner:
        owner.post(
            "/api/auth/register",
            json={"username": "session-resume-owner", "password": "secure-password"},
        )
        first = owner.get("/api/sessions/active").json()
        owner.post(
            f"/api/sessions/{first['session_id']}/messages",
            json={"content": "Continue from this saved thought."},
        )
        second = owner.post("/api/sessions", json={}).json()

        with TestClient(app) as stranger:
            stranger.post(
                "/api/auth/register",
                json={
                    "username": "session-resume-guest",
                    "password": "secure-password",
                },
            )
            assert (
                stranger.post(f"/api/sessions/{first['session_id']}/resume").status_code
                == 404
            )

        resumed = owner.post(f"/api/sessions/{first['session_id']}/resume")
        assert resumed.status_code == 200
        assert resumed.json()["session_id"] == first["session_id"]
        assert resumed.json()["status"] == "active"
        assert (
            owner.get("/api/sessions/active").json()["session_id"]
            == first["session_id"]
        )
        assert (
            owner.get(f"/api/sessions/{first['session_id']}/messages").json()[0][
                "content"
            ]
            == "Continue from this saved thought."
        )

        history = owner.get("/api/history").json()["sessions"]
        assert [session["session_id"] for session in history] == [second["session_id"]]
        assert (
            owner.post(f"/api/sessions/{first['session_id']}/resume").status_code == 404
        )
