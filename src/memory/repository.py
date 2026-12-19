"""SQLite-backed learner memory persistence."""

from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime
from typing import Any
from uuid import uuid4

from src.chess.position import BoardMode, InvalidPositionError, Position
from src.database import Database
from src.memory.models import (
    ConversationMessage,
    LearnerProfile,
    LearningSession,
    MessageRole,
    SessionStatus,
    utc_now,
)

logger = logging.getLogger(__name__)


class UsernameUnavailableError(ValueError):
    """Raised when an account username is already in use."""


class MemoryRepository:
    """Persist learner accounts, sessions, messages, and profiles."""

    def __init__(self, database: Database) -> None:
        """Bind the repository to a database."""
        self.database = database

    def save_session(self, session: LearningSession) -> None:
        """Insert or update a learning session."""
        with self.database.connection() as connection:
            _save_session(connection, session)

    def get_or_create_active_session(
        self,
        learner_id: str,
    ) -> LearningSession:
        """Return the current active session or create one."""
        with self.database.connection() as connection:
            row = connection.execute(
                """
                SELECT * FROM learning_sessions
                WHERE learner_id = ? AND status = 'active'
                ORDER BY updated_at DESC, created_at DESC, session_id DESC
                LIMIT 1
                """,
                (learner_id,),
            ).fetchone()
            if row is not None:
                return _load_session(connection, row)

            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """
                SELECT * FROM learning_sessions
                WHERE learner_id = ? AND status = 'active'
                ORDER BY updated_at DESC, created_at DESC, session_id DESC
                LIMIT 1
                """,
                (learner_id,),
            ).fetchone()
            if row is not None:
                connection.rollback()
                return _load_session(connection, row)

            session = LearningSession(learner_id=learner_id)
            _save_session(connection, session)
            return session

    def start_session(self, session: LearningSession) -> LearningSession:
        """Complete the current active session and persist a new one."""
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                UPDATE learning_sessions
                SET status = 'completed', updated_at = ?
                WHERE learner_id = ? AND status = 'active'
                """,
                (session.updated_at.isoformat(), session.learner_id),
            )
            _save_session(connection, session)
        return session

    def resume_session(
        self,
        session_id: str,
        learner_id: str,
    ) -> LearningSession | None:
        """Reactivate one of the learner's completed sessions.

        The learner's current active session is completed in the same
        transaction, so the partial unique index never sees two active
        sessions and the selected history entry cannot be activated by another
        learner.

        Args:
            session_id: Identifier of the completed session to continue.
            learner_id: Learner who owns both the current and selected session.

        Returns:
            The reactivated session, or ``None`` if it is not a completed
            session owned by ``learner_id``.
        """
        now = utc_now().isoformat()
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """
                SELECT session_id FROM learning_sessions
                WHERE session_id = ? AND learner_id = ? AND status = 'completed'
                """,
                (session_id, learner_id),
            ).fetchone()
            if row is None:
                return None

            connection.execute(
                """
                UPDATE learning_sessions
                SET status = 'completed', updated_at = ?
                WHERE learner_id = ? AND status = 'active'
                """,
                (now, learner_id),
            )
            connection.execute(
                """
                UPDATE learning_sessions
                SET status = 'active', updated_at = ?
                WHERE session_id = ? AND learner_id = ? AND status = 'completed'
                """,
                (now, session_id, learner_id),
            )
            resumed = connection.execute(
                "SELECT * FROM learning_sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            if resumed is None:
                raise RuntimeError("Resumed learning session could not be reloaded.")
            session = _load_session(connection, resumed)
        return session

    def get_session(self, session_id: str) -> LearningSession | None:
        """Return a session by ID."""
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT * FROM learning_sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            return _load_session(connection, row) if row is not None else None

    def delete_session(self, session_id: str, learner_id: str) -> bool:
        """Delete a learner-owned session and cascade its messages."""
        with self.database.connection() as connection:
            cursor = connection.execute(
                """
                DELETE FROM learning_sessions
                WHERE session_id = ? AND learner_id = ?
                """,
                (session_id, learner_id),
            )
        return cursor.rowcount > 0

    def list_sessions(
        self,
        learner_id: str,
        limit: int = 50,
    ) -> tuple[LearningSession, ...]:
        """Return recent sessions for a learner."""
        if limit < 1:
            raise ValueError("Session list limit must be at least one.")
        with self.database.connection() as connection:
            rows = connection.execute(
                """
                SELECT * FROM learning_sessions
                WHERE learner_id = ?
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (learner_id, limit),
            ).fetchall()
            return tuple(_load_session(connection, row) for row in rows)

    def list_completed_sessions(
        self,
        learner_id: str,
        limit: int = 50,
    ) -> tuple[LearningSession, ...]:
        """Return recent completed sessions for a learner."""
        if limit < 1:
            raise ValueError("Session list limit must be at least one.")
        with self.database.connection() as connection:
            rows = connection.execute(
                """
                SELECT * FROM learning_sessions
                WHERE learner_id = ? AND status = 'completed'
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (learner_id, limit),
            ).fetchall()
            return tuple(_load_session(connection, row) for row in rows)

    def save_message(self, message: ConversationMessage) -> None:
        """Persist a conversation message."""
        metadata = (
            json.dumps(message.metadata, ensure_ascii=False)
            if message.metadata is not None
            else None
        )
        with self.database.connection() as connection:
            connection.execute(
                """
                INSERT INTO conversation_messages (
                    message_id, session_id, role, content, created_at, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    message.message_id,
                    message.session_id,
                    message.role.value,
                    message.content,
                    message.created_at.isoformat(),
                    metadata,
                ),
            )

    def list_messages(self, session_id: str) -> tuple[ConversationMessage, ...]:
        """Return a session's messages in chronological order."""
        with self.database.connection() as connection:
            rows = connection.execute(
                """
                SELECT * FROM conversation_messages
                WHERE session_id = ?
                ORDER BY created_at, message_id
                """,
                (session_id,),
            ).fetchall()
        return tuple(_message_from_row(row) for row in rows)

    def save_profile(self, profile: LearnerProfile) -> None:
        """Insert or update a learner profile."""
        with self.database.connection() as connection:
            _save_profile(connection, profile)

    def register_account(self, username: str, password_hash: str) -> str:
        """Create a separate account."""
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute(
                "SELECT 1 FROM learner_profiles WHERE username = ?",
                (username,),
            ).fetchone():
                raise UsernameUnavailableError("Username is already in use.")

            learner_id = str(uuid4())
            _save_profile(
                connection,
                LearnerProfile(
                    learner_id=learner_id,
                    username=username,
                    password_hash=password_hash,
                ),
            )
        return learner_id

    def get_profile_by_username(self, username: str) -> LearnerProfile | None:
        """Return a profile by normalized username."""
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT learner_id FROM learner_profiles WHERE username = ?",
                (username,),
            ).fetchone()
        return self.get_profile(row["learner_id"]) if row is not None else None

    def create_auth_session(
        self,
        learner_id: str,
        token_hash: str,
        expires_at: datetime,
    ) -> None:
        """Create an expiring authentication session."""
        now = utc_now()
        with self.database.connection() as connection:
            connection.execute(
                "DELETE FROM auth_sessions WHERE expires_at <= ?",
                (now.isoformat(),),
            )
            connection.execute(
                """
                INSERT INTO auth_sessions (token_hash, learner_id, created_at, expires_at)
                VALUES (?, ?, ?, ?)
                """,
                (token_hash, learner_id, now.isoformat(), expires_at.isoformat()),
            )

    def find_learner_id_for_auth_session(self, token_hash: str) -> str | None:
        """Resolve a valid authentication token to its learner."""
        with self.database.connection() as connection:
            row = connection.execute(
                """
                SELECT learner_id FROM auth_sessions
                WHERE token_hash = ? AND expires_at > ?
                """,
                (token_hash, utc_now().isoformat()),
            ).fetchone()
        return row["learner_id"] if row is not None else None

    def revoke_auth_session(self, token_hash: str) -> None:
        """Revoke one authentication session."""
        with self.database.connection() as connection:
            connection.execute(
                "DELETE FROM auth_sessions WHERE token_hash = ?",
                (token_hash,),
            )

    def get_profile(self, learner_id: str) -> LearnerProfile | None:
        """Return a profile with completed-session and puzzle history."""
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT * FROM learner_profiles WHERE learner_id = ?",
                (learner_id,),
            ).fetchone()
            if row is None:
                return None
            session_rows = connection.execute(
                """
                SELECT session_id FROM learning_sessions
                WHERE learner_id = ? AND status = 'completed'
                ORDER BY updated_at DESC
                """,
                (learner_id,),
            ).fetchall()
            exercise_rows = connection.execute(
                """
                SELECT attempt_id FROM puzzle_attempts
                WHERE learner_id = ? ORDER BY started_at DESC
                """,
                (learner_id,),
            ).fetchall()
        return _profile_from_row(
            row,
            session_history=tuple(item["session_id"] for item in session_rows),
            exercise_history=tuple(item["attempt_id"] for item in exercise_rows),
        )


def _load_session(
    connection: sqlite3.Connection,
    row: sqlite3.Row,
) -> LearningSession:
    """Reconstruct a saved session, recovering snapshots with stale history.

    Args:
        connection: Open connection used to persist a repaired snapshot.
        row: Record selected from ``learning_sessions``.

    Returns:
        A domain session with enum values, timestamps, and move history restored.

    Raises:
        ValueError: If stored enum, timestamp, or position-history data is
            invalid and the current position cannot be recovered.
    """
    board_mode = BoardMode(row["board_mode"])
    move_history_uci = tuple(json.loads(row["move_history_json"]))
    try:
        return LearningSession(
            learner_id=row["learner_id"],
            starting_fen=row["starting_fen"],
            current_fen=row["current_fen"],
            move_history_uci=move_history_uci,
            board_mode=board_mode,
            session_id=row["session_id"],
            status=SessionStatus(row["status"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )
    except InvalidPositionError:
        position = Position(row["current_fen"], mode=board_mode)
        recovered = LearningSession(
            learner_id=row["learner_id"],
            starting_fen=position.fen,
            current_fen=position.fen,
            board_mode=board_mode,
            session_id=row["session_id"],
            status=SessionStatus(row["status"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )
        _save_session(connection, recovered)
        logger.warning(
            "Recovered saved session %s from its current FEN because its move "
            "history did not match.",
            recovered.session_id,
        )
        return recovered


def _save_session(
    connection: sqlite3.Connection,
    session: LearningSession,
) -> None:
    """Insert a session or update its mutable persisted state.

    On conflict, identity, ownership, and creation time remain unchanged; the
    position snapshot, mode, status, and update timestamp are refreshed.

    Args:
        connection: Open SQLite connection participating in the caller's
            transaction.
        session: Validated session to persist.
    """
    connection.execute(
        """
        INSERT INTO learning_sessions (
            session_id, learner_id, created_at, updated_at, starting_fen,
            current_fen, move_history_json, board_mode, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(session_id) DO UPDATE SET
            updated_at = excluded.updated_at,
            starting_fen = excluded.starting_fen,
            current_fen = excluded.current_fen,
            move_history_json = excluded.move_history_json,
            board_mode = excluded.board_mode,
            status = excluded.status
        """,
        (
            session.session_id,
            session.learner_id,
            session.created_at.isoformat(),
            session.updated_at.isoformat(),
            session.starting_fen,
            session.current_fen,
            json.dumps(session.move_history_uci),
            session.board_mode.value,
            session.status.value,
        ),
    )


def _message_from_row(row: sqlite3.Row) -> ConversationMessage:
    """Reconstruct a conversation message from its database row.

    Args:
        row: Record selected from ``conversation_messages``.

    Returns:
        A message with its role enum, timestamp, and optional JSON metadata
        restored.

    Raises:
        ValueError: If stored role, timestamp, or metadata is malformed.
    """
    metadata: dict[str, Any] | None = (
        json.loads(row["metadata_json"]) if row["metadata_json"] is not None else None
    )
    return ConversationMessage(
        session_id=row["session_id"],
        role=MessageRole(row["role"]),
        content=row["content"],
        message_id=row["message_id"],
        created_at=datetime.fromisoformat(row["created_at"]),
        metadata=metadata,
    )


def _profile_from_row(
    row: sqlite3.Row,
    session_history: tuple[str, ...] = (),
    exercise_history: tuple[str, ...] = (),
) -> LearnerProfile:
    """Reconstruct a learner profile and attach separately queried history.

    Args:
        row: Record selected from ``learner_profiles``.
        session_history: Completed session identifiers in repository order.
        exercise_history: Puzzle attempt identifiers in repository order.

    Returns:
        The domain profile with JSON fields decoded and histories attached.

    Raises:
        ValueError: If a stored timestamp or JSON field is malformed.
    """
    return LearnerProfile(
        learner_id=row["learner_id"],
        current_elo=row["current_elo"],
        elo_source=row["elo_source"],
        username=row["username"],
        password_hash=row["password_hash"],
        session_history=session_history,
        exercise_history=exercise_history,
        concepts_discussed=tuple(json.loads(row["concepts_discussed_json"])),
        concepts_demonstrated=tuple(json.loads(row["concepts_demonstrated_json"])),
        concepts_considered_understood=tuple(
            json.loads(row["concepts_considered_understood_json"])
        ),
        progress=json.loads(row["progress_json"]),
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


def _save_profile(connection: sqlite3.Connection, profile: LearnerProfile) -> None:
    """Insert or update a learner profile within the caller's transaction.

    Existing account credentials are retained when the replacement profile
    leaves either credential field as ``None``.

    Args:
        connection: Open SQLite connection participating in the caller's
            transaction.
        profile: Profile to persist.
    """
    connection.execute(
        """
        INSERT INTO learner_profiles (
            learner_id, created_at, updated_at, current_elo, elo_source,
            username, password_hash, concepts_discussed_json,
            concepts_demonstrated_json, concepts_considered_understood_json,
            progress_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(learner_id) DO UPDATE SET
            updated_at = excluded.updated_at,
            current_elo = excluded.current_elo,
            elo_source = excluded.elo_source,
            username = COALESCE(excluded.username, learner_profiles.username),
            password_hash = COALESCE(
                excluded.password_hash, learner_profiles.password_hash
            ),
            concepts_discussed_json = excluded.concepts_discussed_json,
            concepts_demonstrated_json = excluded.concepts_demonstrated_json,
            concepts_considered_understood_json =
                excluded.concepts_considered_understood_json,
            progress_json = excluded.progress_json
        """,
        (
            profile.learner_id,
            profile.created_at.isoformat(),
            profile.updated_at.isoformat(),
            profile.current_elo,
            profile.elo_source,
            profile.username,
            profile.password_hash,
            json.dumps(profile.concepts_discussed),
            json.dumps(profile.concepts_demonstrated),
            json.dumps(profile.concepts_considered_understood),
            json.dumps(profile.progress, ensure_ascii=False),
        ),
    )
