"""SQLite schema, migrations, and connection management."""

from __future__ import annotations

import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS learning_sessions (
    session_id TEXT PRIMARY KEY,
    learner_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    starting_fen TEXT NOT NULL,
    current_fen TEXT NOT NULL,
    move_history_json TEXT NOT NULL,
    board_mode TEXT NOT NULL DEFAULT 'analysis',
    status TEXT NOT NULL CHECK (status IN ('active', 'completed'))
);

CREATE INDEX IF NOT EXISTS idx_sessions_learner_updated
    ON learning_sessions (learner_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS conversation_messages (
    message_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES learning_sessions(session_id)
        ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system', 'tool')),
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    metadata_json TEXT
);

CREATE INDEX IF NOT EXISTS idx_messages_session_created
    ON conversation_messages (session_id, created_at);

CREATE TABLE IF NOT EXISTS learner_profiles (
    learner_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    current_elo INTEGER,
    elo_source TEXT,
    username TEXT,
    password_hash TEXT,
    concepts_discussed_json TEXT NOT NULL,
    concepts_demonstrated_json TEXT NOT NULL,
    concepts_considered_understood_json TEXT NOT NULL,
    progress_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS auth_sessions (
    token_hash TEXT PRIMARY KEY,
    learner_id TEXT NOT NULL REFERENCES learner_profiles(learner_id)
        ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_auth_sessions_expiration
    ON auth_sessions (expires_at);

CREATE TABLE IF NOT EXISTS puzzles (
    puzzle_id TEXT PRIMARY KEY,
    fen TEXT NOT NULL,
    moves_uci_json TEXT NOT NULL,
    rating INTEGER NOT NULL,
    rating_deviation INTEGER NOT NULL,
    popularity INTEGER NOT NULL,
    number_of_plays INTEGER NOT NULL,
    game_url TEXT,
    daily_date TEXT,
    source TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_puzzles_rating ON puzzles (rating);

CREATE TABLE IF NOT EXISTS puzzle_tags (
    puzzle_id TEXT NOT NULL REFERENCES puzzles(puzzle_id) ON DELETE CASCADE,
    tag_type TEXT NOT NULL CHECK (tag_type IN ('theme', 'opening')),
    tag TEXT NOT NULL,
    PRIMARY KEY (puzzle_id, tag_type, tag)
);

CREATE INDEX IF NOT EXISTS idx_puzzle_tags_filter
    ON puzzle_tags (tag_type, tag, puzzle_id);

CREATE TABLE IF NOT EXISTS puzzle_attempts (
    attempt_id TEXT PRIMARY KEY,
    learner_id TEXT NOT NULL REFERENCES learner_profiles(learner_id),
    puzzle_id TEXT NOT NULL REFERENCES puzzles(puzzle_id),
    started_at TEXT NOT NULL,
    completed_at TEXT,
    status TEXT NOT NULL CHECK (status IN ('in_progress', 'solved', 'failed')),
    moves_uci_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_attempts_learner_started
    ON puzzle_attempts (learner_id, started_at DESC);
"""


class DatabaseError(RuntimeError):
    """Raised when a database operation fails."""


class Database:
    """Own file-backed SQLite initialization and connection lifecycle."""

    def __init__(self, path: str | Path) -> None:
        """Configure a file-backed database path without opening a connection.

        Args:
            path: SQLite file path. Relative paths are resolved from the
                process's current working directory when a connection opens.

        Raises:
            ValueError: If ``path`` is ``":memory:"``; each operation opens a
                fresh connection, so an in-memory database would not be shared.
        """
        self.path = str(path)
        if self.path == ":memory:":
            raise ValueError(
                "Use a file-backed database so independent connections share state."
            )

    def initialize(self) -> None:
        """Create missing tables and apply the supported schema migrations.

        Initialization is safe to call repeatedly. It creates the parent
        directory, adds ``learning_sessions.board_mode`` and
        ``learner_profiles.username``/``password_hash`` when absent, resolves
        duplicate active sessions by retaining the most recently updated one,
        and adds uniqueness constraints for active sessions and usernames.

        Raises:
            DatabaseError: If schema creation or a migration fails.
            OSError: If the database's parent directory cannot be created.
        """
        Path(self.path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as connection:
            connection.executescript(SCHEMA)
            session_columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(learning_sessions)"
                ).fetchall()
            }
            if "board_mode" not in session_columns:
                connection.execute("""
                    ALTER TABLE learning_sessions
                    ADD COLUMN board_mode TEXT NOT NULL DEFAULT 'analysis'
                    """)
            profile_columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(learner_profiles)"
                ).fetchall()
            }
            if "username" not in profile_columns:
                connection.execute(
                    "ALTER TABLE learner_profiles ADD COLUMN username TEXT"
                )
            if "password_hash" not in profile_columns:
                connection.execute(
                    "ALTER TABLE learner_profiles ADD COLUMN password_hash TEXT"
                )
            connection.execute("""
                WITH ranked_active_sessions AS (
                    SELECT session_id,
                           ROW_NUMBER() OVER (
                               PARTITION BY learner_id
                               ORDER BY updated_at DESC, created_at DESC, session_id DESC
                           ) AS active_rank
                    FROM learning_sessions
                    WHERE status = 'active'
                )
                UPDATE learning_sessions
                SET status = 'completed'
                WHERE session_id IN (
                    SELECT session_id
                    FROM ranked_active_sessions
                    WHERE active_rank > 1
                )
                """)
            connection.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS idx_sessions_one_active
                ON learning_sessions (learner_id)
                WHERE status = 'active'
                """)
            connection.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS idx_profiles_username
                ON learner_profiles (username)
                """)

    @contextmanager
    def connection(self) -> Generator[sqlite3.Connection, None, None]:
        """Yield a fresh connection and manage its transaction lifecycle.

        Foreign-key enforcement and ``sqlite3.Row`` access are enabled for each
        connection. The transaction is committed when the caller exits normally,
        rolled back when an exception escapes, and the connection is always
        closed.

        Yields:
            An open SQLite connection for one unit of work.

        Raises:
            DatabaseError: If SQLite cannot open the file or a SQLite operation
                fails. Non-SQLite exceptions from the caller are rolled back
                and re-raised unchanged.
        """
        path = str(Path(self.path).expanduser())
        try:
            connection = sqlite3.connect(path, timeout=30)
        except sqlite3.Error as exc:
            raise DatabaseError(
                f"Could not open database '{self.path}': {exc}"
            ) from exc
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            yield connection
            connection.commit()
        except sqlite3.Error as exc:
            connection.rollback()
            raise DatabaseError(f"Database operation failed: {exc}") from exc
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
