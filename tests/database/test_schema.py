"""Test SQLite schema initialization and migration."""

import sqlite3

from src.database import Database


def test_initialize_adds_board_mode_to_existing_sessions_table(tmp_path):
    path = tmp_path / "existing.sqlite3"
    connection = sqlite3.connect(path)
    connection.execute("""
        CREATE TABLE learning_sessions (
            session_id TEXT PRIMARY KEY,
            learner_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            starting_fen TEXT NOT NULL,
            current_fen TEXT NOT NULL,
            move_history_json TEXT NOT NULL,
            status TEXT NOT NULL
        )
        """)
    connection.commit()
    connection.close()

    Database(path).initialize()

    with sqlite3.connect(path) as connection:
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(learning_sessions)")
        }
    assert "board_mode" in columns


def test_initialize_adds_password_hash_to_existing_profiles(tmp_path):
    path = tmp_path / "existing-profile.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.execute("""
            CREATE TABLE learner_profiles (
                learner_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                current_elo INTEGER,
                elo_source TEXT,
                concepts_discussed_json TEXT NOT NULL,
                concepts_demonstrated_json TEXT NOT NULL,
                concepts_considered_understood_json TEXT NOT NULL,
                progress_json TEXT NOT NULL
            )
            """)
        connection.execute("""
            INSERT INTO learner_profiles VALUES (
                'learner-1', 'created', 'updated', 1200, 'self-reported',
                '[]', '[]', '[]', '{}'
            )
            """)

    Database(path).initialize()

    with sqlite3.connect(path) as connection:
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(learner_profiles)")
        }
        profile = connection.execute(
            "SELECT current_elo, password_hash FROM learner_profiles "
            "WHERE learner_id = 'learner-1'"
        ).fetchone()
    assert "password_hash" in columns
    assert profile == (1200, None)


def test_initialize_keeps_only_one_active_session_per_learner(tmp_path):
    path = tmp_path / "duplicate-active.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.execute("""
            CREATE TABLE learning_sessions (
                session_id TEXT PRIMARY KEY,
                learner_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                starting_fen TEXT NOT NULL,
                current_fen TEXT NOT NULL,
                move_history_json TEXT NOT NULL,
                board_mode TEXT NOT NULL DEFAULT 'analysis',
                status TEXT NOT NULL
            )
            """)
        connection.executemany(
            """
            INSERT INTO learning_sessions VALUES (
                ?, 'learner-1', ?, ?, ?, ?, '[]', 'analysis', 'active'
            )
            """,
            [
                ("older", "2026-01-01", "2026-01-01", "starting", "starting"),
                ("newer", "2026-01-02", "2026-01-02", "starting", "starting"),
            ],
        )

    Database(path).initialize()

    with sqlite3.connect(path) as connection:
        statuses = connection.execute("""
            SELECT session_id, status FROM learning_sessions
            ORDER BY session_id
            """).fetchall()
        indexes = {
            row[1]
            for row in connection.execute(
                "PRAGMA index_list(learning_sessions)"
            ).fetchall()
        }

    assert statuses == [("newer", "active"), ("older", "completed")]
    assert "idx_sessions_one_active" in indexes
