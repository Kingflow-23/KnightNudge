"""Persistent learner, session, and conversation domain models."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from enum import Enum
from typing import Any
from uuid import uuid4

import chess
from src.chess.position import BoardMode, Position, PositionSnapshot


def utc_now() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class SessionStatus(str, Enum):
    """Describe whether a learning session is resumable."""

    ACTIVE = "active"
    COMPLETED = "completed"


class MessageRole(str, Enum):
    """Identify the author of a conversation message."""

    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"


@dataclass(frozen=True)
class LearningSession:
    """A persisted chess position and its replayable move history."""

    learner_id: str
    starting_fen: str = chess.STARTING_FEN
    current_fen: str | None = None
    move_history_uci: tuple[str, ...] = ()
    board_mode: BoardMode = BoardMode.ANALYSIS
    session_id: str = field(default_factory=lambda: str(uuid4()))
    status: SessionStatus = SessionStatus.ACTIVE
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        """Validate the learner and saved position history."""
        if not self.learner_id.strip():
            raise ValueError("A learner ID is required for a learning session.")
        if self.current_fen is None:
            object.__setattr__(self, "current_fen", self.starting_fen)
        Position.from_snapshot(
            PositionSnapshot(
                starting_fen=self.starting_fen,
                current_fen=self.current_fen,
                moves_uci=self.move_history_uci,
            )
        )

    def to_position(self) -> Position:
        """Restore this persisted session as a validated chess position."""
        return Position.from_snapshot(
            PositionSnapshot(
                starting_fen=self.starting_fen,
                current_fen=self.current_fen or self.starting_fen,
                moves_uci=self.move_history_uci,
            ),
            mode=self.board_mode,
        )

    def with_position(self, position: Position) -> LearningSession:
        """Return this session updated from a chess position."""
        return replace(
            self,
            starting_fen=position.starting_fen,
            current_fen=position.fen,
            move_history_uci=position.move_history,
            board_mode=position.mode,
            updated_at=utc_now(),
        )

    def to_payload(self) -> dict[str, Any]:
        """Serialize this session for the browser API."""
        position = self.to_position()
        return {
            "session_id": self.session_id,
            "learner_id": self.learner_id,
            "starting_fen": self.starting_fen,
            "fen": self.current_fen,
            "moves_uci": self.move_history_uci,
            "board_mode": self.board_mode.value,
            "status": self.status.value,
            **position.game_status(),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


@dataclass(frozen=True)
class ConversationMessage:
    """A timestamped message associated with a learning session."""

    session_id: str
    role: MessageRole
    content: str
    message_id: str = field(default_factory=lambda: str(uuid4()))
    created_at: datetime = field(default_factory=utc_now)
    metadata: dict[str, Any] | None = None


@dataclass(frozen=True)
class LearnerProfile:
    """Learner-owned profile and progress metadata."""

    learner_id: str
    current_elo: int | None = None
    elo_source: str | None = None
    username: str | None = None
    password_hash: str | None = None
    session_history: tuple[str, ...] = ()
    exercise_history: tuple[str, ...] = ()
    concepts_discussed: tuple[str, ...] = ()
    concepts_demonstrated: tuple[str, ...] = ()
    concepts_considered_understood: tuple[str, ...] = ()
    progress: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        """Validate profile identifiers and rating values."""
        if not self.learner_id.strip():
            raise ValueError("A learner ID is required for a learner profile.")
        if self.current_elo is not None and self.current_elo < 0:
            raise ValueError("Elo rating cannot be negative.")

    def to_payload(self) -> dict[str, Any]:
        """Serialize profile fields intended for the signed-in client."""
        return {
            "learner_id": self.learner_id,
            "username": self.username,
            "current_elo": self.current_elo,
            "elo_source": self.elo_source,
            "session_history": self.session_history,
            "exercise_history": self.exercise_history,
            "concepts_discussed": self.concepts_discussed,
            "concepts_demonstrated": self.concepts_demonstrated,
            "concepts_considered_understood": self.concepts_considered_understood,
            "progress": self.progress,
        }
