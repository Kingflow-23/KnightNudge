"""Shared fixtures for small, isolated unit tests."""

from pathlib import Path

import pytest

from src.database import Database


@pytest.fixture
def database(tmp_path: Path) -> Database:
    """Return a fresh SQLite database for one test."""
    database = Database(tmp_path / "knightnudge-test.sqlite3")
    database.initialize()
    return database
