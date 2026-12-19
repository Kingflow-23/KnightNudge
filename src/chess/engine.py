"""Stockfish analysis and streaming adapters."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import chess
import chess.engine


class StockfishUnavailableError(RuntimeError):
    """Raised when the required Stockfish executable cannot be found."""


class StockfishAnalysisError(RuntimeError):
    """Raised when Stockfish fails while analyzing a position."""


@dataclass(frozen=True)
class EngineLine:
    """One principal variation returned by the engine."""

    best_move_uci: str | None
    centipawns_white: int | None
    mate_in: int | None
    depth: int | None
    principal_variation: tuple[str, ...]

    def to_payload(self, board: chess.Board) -> dict:
        """Convert this line to browser-ready JSON values."""
        line_board = board.copy(stack=True)
        moves_san = []
        for uci in self.principal_variation:
            move = line_board.parse_uci(uci)
            moves_san.append(line_board.san(move))
            line_board.push(move)
        return {
            "best_move_uci": self.best_move_uci,
            "centipawns_white": self.centipawns_white,
            "mate_in": self.mate_in,
            "depth": self.depth,
            "principal_variation": self.principal_variation,
            "moves_san": moves_san,
        }


@dataclass(frozen=True)
class EngineAnalysis:
    """A complete engine result with ranked principal variations."""

    best_move_uci: str | None
    centipawns_white: int | None
    mate_in: int | None
    depth: int | None
    principal_variation: tuple[str, ...]
    lines: tuple[EngineLine, ...]

    def to_payload(self, board: chess.Board) -> dict:
        """Convert the complete engine result to browser-ready JSON values."""
        return {
            "best_move_uci": self.best_move_uci,
            "centipawns_white": self.centipawns_white,
            "mate_in": self.mate_in,
            "depth": self.depth,
            "principal_variation": self.principal_variation,
            "lines": [line.to_payload(board) for line in self.lines],
        }


class StockfishAnalyzer:
    """Run bounded Stockfish analysis for a chess board."""

    def __init__(self, executable: str | Path | None = None) -> None:
        """Configure the executable name or explicit path."""
        self.executable = str(executable) if executable is not None else "stockfish"

    @property
    def executable_path(self) -> str | None:
        """Resolve the configured executable when available."""
        configured_path = Path(self.executable).expanduser()
        if configured_path.is_file():
            return str(configured_path)
        return shutil.which(self.executable)

    @property
    def is_available(self) -> bool:
        """Return whether a usable Stockfish executable can be resolved."""
        return self.executable_path is not None

    def analyze(
        self,
        board: chess.Board,
        time_limit_seconds: float = 1.0,
        multipv: int = 1,
    ) -> EngineAnalysis:
        """Analyze a position for a bounded time and return ranked lines."""
        if time_limit_seconds <= 0:
            raise ValueError("Analysis time limit must be greater than zero.")
        self._validate_multipv(multipv)

        executable_path = self.executable_path
        if executable_path is None:
            raise StockfishUnavailableError(
                f"Stockfish executable '{self.executable}' was not found."
            )

        try:
            with chess.engine.SimpleEngine.popen_uci(executable_path) as engine:
                info = engine.analyse(
                    board.copy(stack=True),
                    chess.engine.Limit(time=time_limit_seconds),
                    multipv=multipv,
                )
        except (OSError, chess.engine.EngineError) as exc:
            raise StockfishAnalysisError(f"Stockfish analysis failed: {exc}") from exc

        infos = info if isinstance(info, list) else [info]
        return self._result_from_infos(infos)

    def stream(
        self,
        board: chess.Board,
        multipv: int = 3,
    ) -> Iterator[EngineAnalysis]:
        """Yield the best line as soon as possible, then complete deeper lines."""
        self._validate_multipv(multipv)
        if not board.legal_moves.count():
            yield EngineAnalysis(None, None, None, None, (), ())
            return

        executable_path = self.executable_path
        if executable_path is None:
            raise StockfishUnavailableError(
                f"Stockfish executable '{self.executable}' was not found."
            )

        try:
            with chess.engine.SimpleEngine.popen_uci(executable_path) as engine:
                analysis = engine.analysis(
                    board.copy(stack=True),
                    multipv=multipv,
                )
                latest_infos = {}
                expected_lines = min(multipv, board.legal_moves.count())
                last_best_depth = 0
                last_complete_depth = 0
                try:
                    for info in analysis:
                        depth = info.get("depth")
                        if depth is None:
                            continue
                        line_number = info.get("multipv", 1)
                        latest_infos[line_number] = info
                        best_depth = latest_infos.get(1, {}).get("depth", 0)
                        if best_depth > last_best_depth:
                            yield self._result_from_infos([latest_infos[1]])
                            last_best_depth = best_depth

                        if (
                            expected_lines > 1
                            and best_depth > last_complete_depth
                            and all(
                                latest_infos.get(number, {}).get("depth") == best_depth
                                for number in range(1, expected_lines + 1)
                            )
                        ):
                            yield self._result_from_infos(
                                [
                                    latest_infos[number]
                                    for number in range(1, expected_lines + 1)
                                ]
                            )
                            last_complete_depth = best_depth
                finally:
                    analysis.stop()
                    analysis.wait()
        except (OSError, chess.engine.EngineError) as exc:
            raise StockfishAnalysisError(f"Stockfish analysis failed: {exc}") from exc

    @staticmethod
    def _validate_multipv(multipv: int) -> None:
        """Reject MultiPV values outside the supported engine range.

        Args:
            multipv: Number of principal variations requested.

        Raises:
            ValueError: If ``multipv`` is not between one and five inclusive.
        """
        if not 1 <= multipv <= 5:
            raise ValueError("MultiPV must be between one and five.")

    @staticmethod
    def _result_from_infos(infos: list[dict]) -> EngineAnalysis:
        """Convert python-chess analysis dictionaries to stable result models.

        Scores are normalized to White's point of view; each principal
        variation is represented as a tuple of UCI moves.

        Args:
            infos: One or more score-bearing MultiPV dictionaries returned by
                ``python-chess``.

        Returns:
            An ``EngineAnalysis`` whose first line is the top-ranked result.

        Raises:
            KeyError: If an analysis record does not contain its required score.
        """
        lines = []
        for info in infos:
            score = info["score"].pov(chess.WHITE)
            principal_variation = tuple(move.uci() for move in info.get("pv", ()))
            lines.append(
                EngineLine(
                    best_move_uci=(
                        principal_variation[0] if principal_variation else None
                    ),
                    centipawns_white=score.score(),
                    mate_in=score.mate(),
                    depth=info.get("depth"),
                    principal_variation=principal_variation,
                )
            )

        best_line = lines[0]
        return EngineAnalysis(
            best_move_uci=best_line.best_move_uci,
            centipawns_white=best_line.centipawns_white,
            mate_in=best_line.mate_in,
            depth=best_line.depth,
            principal_variation=best_line.principal_variation,
            lines=tuple(lines),
        )
