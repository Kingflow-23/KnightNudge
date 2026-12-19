"""Test Stockfish discovery and engine behavior with mocked processes."""

from unittest.mock import MagicMock, patch

import pytest

import chess
import chess.engine
from src.chess.engine import (
    StockfishAnalysisError,
    StockfishAnalyzer,
    StockfishUnavailableError,
)


def test_missing_stockfish_is_reported_as_unavailable(tmp_path):
    analyzer = StockfishAnalyzer(tmp_path / "missing-stockfish")

    assert not analyzer.is_available
    with pytest.raises(StockfishUnavailableError):
        analyzer.analyze(chess.Board())


def test_stockfish_result_is_structured_and_engine_is_closed(tmp_path):
    executable = tmp_path / "stockfish.exe"
    executable.write_text("", encoding="utf-8")
    engine = MagicMock()
    engine.analyse.return_value = {
        "score": chess.engine.PovScore(chess.engine.Cp(35), chess.WHITE),
        "pv": [chess.Move.from_uci("e2e4")],
        "depth": 12,
    }
    engine_context = MagicMock()
    engine_context.__enter__.return_value = engine

    with patch(
        "chess.engine.SimpleEngine.popen_uci",
        return_value=engine_context,
    ):
        result = StockfishAnalyzer(executable).analyze(chess.Board())

    assert result.best_move_uci == "e2e4"
    assert result.centipawns_white == 35
    assert result.depth == 12
    assert result.lines[0].principal_variation == ("e2e4",)
    engine_context.__exit__.assert_called_once()


def test_stockfish_returns_multiple_principal_variations(tmp_path):
    executable = tmp_path / "stockfish.exe"
    executable.write_text("", encoding="utf-8")
    engine = MagicMock()
    engine.analyse.return_value = [
        {
            "score": chess.engine.PovScore(chess.engine.Cp(35), chess.WHITE),
            "pv": [chess.Move.from_uci("e2e4"), chess.Move.from_uci("e7e5")],
            "depth": 12,
        },
        {
            "score": chess.engine.PovScore(chess.engine.Cp(12), chess.WHITE),
            "pv": [chess.Move.from_uci("d2d4"), chess.Move.from_uci("d7d5")],
            "depth": 12,
        },
    ]
    engine_context = MagicMock()
    engine_context.__enter__.return_value = engine

    with patch(
        "chess.engine.SimpleEngine.popen_uci",
        return_value=engine_context,
    ):
        result = StockfishAnalyzer(executable).analyze(chess.Board(), multipv=2)

    assert [line.best_move_uci for line in result.lines] == ["e2e4", "d2d4"]
    assert [line.centipawns_white for line in result.lines] == [35, 12]
    engine.analyse.assert_called_once()
    assert engine.analyse.call_args.kwargs["multipv"] == 2


def test_stockfish_stream_yields_best_move_before_complete_multi_pv_depths(tmp_path):
    executable = tmp_path / "stockfish.exe"
    executable.write_text("", encoding="utf-8")
    infos = [
        {
            "multipv": 1,
            "score": chess.engine.PovScore(chess.engine.Cp(35), chess.WHITE),
            "pv": [chess.Move.from_uci("e2e4")],
            "depth": 3,
        },
        {
            "multipv": 2,
            "score": chess.engine.PovScore(chess.engine.Cp(12), chess.WHITE),
            "pv": [chess.Move.from_uci("d2d4")],
            "depth": 3,
        },
    ]
    analysis = MagicMock()
    analysis.__iter__.return_value = iter(infos)
    engine = MagicMock()
    engine.analysis.return_value = analysis
    engine_context = MagicMock()
    engine_context.__enter__.return_value = engine

    with patch(
        "chess.engine.SimpleEngine.popen_uci",
        return_value=engine_context,
    ):
        results = list(StockfishAnalyzer(executable).stream(chess.Board(), multipv=2))

    assert len(results) == 2
    assert [line.best_move_uci for line in results[0].lines] == ["e2e4"]
    assert [line.best_move_uci for line in results[1].lines] == ["e2e4", "d2d4"]
    analysis.stop.assert_called_once()
    analysis.wait.assert_called_once()


def test_stockfish_stream_handles_positions_without_legal_moves(tmp_path):
    board = chess.Board("7k/6Q1/5K2/8/8/8/8/8 b - - 0 1")
    assert board.is_checkmate()

    result = list(StockfishAnalyzer(tmp_path / "missing-stockfish").stream(board))

    assert len(result) == 1
    assert result[0].best_move_uci is None
    assert result[0].lines == ()


def test_stockfish_engine_errors_are_reported(tmp_path):
    executable = tmp_path / "stockfish.exe"
    executable.write_text("", encoding="utf-8")
    engine = MagicMock()
    engine.analyse.side_effect = chess.engine.EngineError("engine failed")
    engine_context = MagicMock()
    engine_context.__enter__.return_value = engine

    with (
        patch(
            "chess.engine.SimpleEngine.popen_uci",
            return_value=engine_context,
        ),
        pytest.raises(StockfishAnalysisError, match="engine failed"),
    ):
        StockfishAnalyzer(executable).analyze(chess.Board())
