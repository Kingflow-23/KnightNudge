"""Test check-state metadata on every interactive board payload."""

from src.chess.variations import Variation
from src.memory.models import LearningSession
from src.puzzles.game import PuzzleGame
from src.puzzles.models import Puzzle

CHECKMATE_FEN = "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 0 2"


def test_session_and_variation_payloads_include_game_status():
    session = LearningSession(
        learner_id="learner-1",
        starting_fen=CHECKMATE_FEN,
    )
    variation = Variation(name="Line", starting_fen=CHECKMATE_FEN)

    session_payload = session.to_payload()
    variation_payload = variation.to_payload()

    assert session_payload["is_check"] is True
    assert session_payload["is_checkmate"] is True
    assert variation_payload["is_check"] is True
    assert variation_payload["is_checkmate"] is True


def test_puzzle_payload_includes_game_status():
    puzzle = Puzzle(
        puzzle_id="checkmate",
        fen="rnbqkbnr/pppp1ppp/8/4p3/8/5P2/PPPPP1PP/RNBQKBNR w KQkq - 0 2",
        moves_uci=("g2g4", "d8h4"),
        rating=1000,
        rating_deviation=50,
        popularity=90,
        number_of_plays=10,
    )
    game = PuzzleGame(puzzle)
    game.submit_move("d8h4")

    payload = game.to_payload(puzzle, "attempt-1", "solved")

    assert payload["is_check"] is True
    assert payload["is_checkmate"] is True
    assert payload["is_stalemate"] is False
