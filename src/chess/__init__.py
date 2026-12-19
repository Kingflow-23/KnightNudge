"""Chess position, variation, highlighting, and engine utilities."""

from src.chess.editor import PositionEditor
from src.chess.position import (
    BoardInteractionError,
    BoardMode,
    IllegalMoveError,
    InvalidPositionError,
    MoveActor,
    Position,
    PositionSnapshot,
    parse_fen,
)

__all__ = [
    "BoardInteractionError",
    "BoardMode",
    "IllegalMoveError",
    "InvalidPositionError",
    "MoveActor",
    "Position",
    "PositionEditor",
    "PositionSnapshot",
    "parse_fen",
]
