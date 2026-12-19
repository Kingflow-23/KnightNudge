"""Test free-play moves against the chess rules layer."""

import pytest
from fastapi.testclient import TestClient

import chess
from src.api.routes import _apply_free_play_move, create_app
from src.chess.position import IllegalMoveError, InvalidPositionError
from src.config import Settings


def test_free_play_returns_the_legal_next_position_and_san():
    result = _apply_free_play_move(chess.STARTING_FEN, "e2e4")

    assert result["move_uci"] == "e2e4"
    assert result["move_san"] == "e4"
    assert chess.Board(result["fen"]).piece_at(chess.E4) == chess.Piece(
        chess.PAWN,
        chess.WHITE,
    )
    assert result["is_check"] is False
    assert result["is_checkmate"] is False
    assert result["is_stalemate"] is False


def test_free_play_reports_check_and_checkmate():
    checking = _apply_free_play_move(chess.STARTING_FEN, "e2e4")
    assert checking["is_check"] is False

    checkmate = _apply_free_play_move(
        "rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR b KQkq g3 0 2",
        "d8h4",
    )
    assert checkmate["is_check"] is True
    assert checkmate["is_checkmate"] is True
    assert checkmate["is_stalemate"] is False


def test_free_play_api_returns_boolean_game_status(tmp_path):
    app = create_app(Settings(database_path=tmp_path / "free-play.sqlite3"))
    with TestClient(app) as client:
        client.post(
            "/api/auth/register",
            json={"username": "free-player", "password": "secure-password"},
        )
        response = client.post(
            "/api/free-play/moves",
            json={
                "fen": "rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR b KQkq g3 0 2",
                "uci": "d8h4",
            },
        )

    assert response.status_code == 200
    assert response.json()["is_check"] is True
    assert response.json()["is_checkmate"] is True


def test_free_play_rejects_illegal_moves_and_invalid_positions():
    with pytest.raises(IllegalMoveError):
        _apply_free_play_move(chess.STARTING_FEN, "e2e5")
    with pytest.raises(InvalidPositionError):
        _apply_free_play_move("not a FEN", "e2e4")
