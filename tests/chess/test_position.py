"""Test validated positions, editing, move history, and variations."""

import pytest

import chess
from src.chess.editor import PositionEditor
from src.chess.highlights import BoardHighlights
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
from src.chess.variations import VariationManager


def test_fen_validation_and_legal_move_history():
    position = Position()
    position.apply_uci("e2e4")
    position.apply_uci("e7e5")

    assert position.move_history == ("e2e4", "e7e5")
    assert position.board.turn is chess.WHITE

    with pytest.raises(IllegalMoveError):
        position.apply_uci("e2e5")
    with pytest.raises(InvalidPositionError):
        parse_fen("not a FEN")


def test_undo_reset_and_snapshot_restore():
    position = Position()
    initial_fen = position.fen
    position.apply_uci("g1f3")
    snapshot = position.snapshot()

    restored = Position.from_snapshot(snapshot)
    assert restored.fen == position.fen
    assert restored.move_history == ("g1f3",)
    assert restored.undo() == chess.Move.from_uci("g1f3")
    restored.reset()
    assert restored.fen == initial_fen
    assert restored.undo() is None


def test_pgn_round_trip_preserves_nonempty_move_history():
    position = Position()
    position.apply_uci("e2e4")
    position.apply_uci("e7e5")

    restored = Position.from_pgn(position.to_pgn())

    assert restored.fen == position.fen
    assert restored.move_history == position.move_history


def test_tutor_controlled_position_rejects_learner_changes():
    position = Position(mode=BoardMode.TUTOR_CONTROLLED)

    with pytest.raises(BoardInteractionError):
        position.apply_uci("e2e4")
    position.apply_uci("e2e4", actor=MoveActor.TUTOR)
    assert position.move_history == ("e2e4",)


def test_variation_moves_do_not_change_main_position():
    main_position = Position()
    manager = VariationManager()
    variation = manager.create(main_position, name="Test line")
    manager.play(variation.variation_id, "e2e4")

    assert main_position.move_history == ()
    assert variation.position.move_history == ("e2e4",)
    assert manager.get(variation.variation_id).name == "Test line"


def test_position_editor_and_highlight_limit():
    editor = PositionEditor()
    editor.remove_piece("a1")
    with pytest.raises(InvalidPositionError):
        editor.export_fen()
    editor.place_piece("a1", "R")
    editor.set_side_to_move("black")
    editor.set_castling_rights("-")
    assert chess.Board(editor.export_fen()).turn is chess.BLACK

    highlights = BoardHighlights.from_values(
        squares=(chess.E4,),
        moves=("e2e4",),
        limit=2,
    )
    assert len(highlights.squares) == 1
    assert highlights.moves == (chess.Move.from_uci("e2e4"),)
    with pytest.raises(ValueError):
        BoardHighlights.from_values(
            squares=(chess.E4, chess.D4),
            moves=("e2e4",),
            limit=2,
        )


def test_snapshot_rejects_mismatched_fen():
    snapshot = PositionSnapshot(
        starting_fen=chess.STARTING_FEN,
        current_fen=chess.STARTING_FEN,
        moves_uci=("e2e4",),
    )
    with pytest.raises(InvalidPositionError):
        Position.from_snapshot(snapshot)
