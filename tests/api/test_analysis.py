"""Test serialization of Stockfish principal variations for the browser UI."""

import chess
from src.chess.engine import EngineAnalysis, EngineLine


def test_analysis_payload_includes_san_for_each_engine_line():
    result = EngineAnalysis(
        best_move_uci="e2e4",
        centipawns_white=35,
        mate_in=None,
        depth=12,
        principal_variation=("e2e4", "e7e5"),
        lines=(
            EngineLine(
                best_move_uci="e2e4",
                centipawns_white=35,
                mate_in=None,
                depth=12,
                principal_variation=("e2e4", "e7e5"),
            ),
            EngineLine(
                best_move_uci="d2d4",
                centipawns_white=12,
                mate_in=None,
                depth=12,
                principal_variation=("d2d4", "d7d5"),
            ),
        ),
    )

    payload = result.to_payload(chess.Board())

    assert payload["lines"][0]["moves_san"] == ["e4", "e5"]
    assert payload["lines"][1]["moves_san"] == ["d4", "d5"]
    assert payload["best_move_uci"] == "e2e4"
