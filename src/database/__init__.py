"""SQLite persistence package."""

from .sqlite import Database, DatabaseError

__all__ = ["Database", "DatabaseError"]
