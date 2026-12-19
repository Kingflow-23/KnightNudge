"""Create and connect the application's shared services."""

from __future__ import annotations

from dataclasses import dataclass

from src.config import Settings
from src.database import Database
from src.memory.repository import MemoryRepository
from src.puzzles.repository import PuzzleRepository


@dataclass(frozen=True)
class ApplicationServices:
    """Shared services wired to one application configuration."""

    settings: Settings
    database: Database
    memory: MemoryRepository
    puzzles: PuzzleRepository

    @classmethod
    def create(cls, settings: Settings | None = None) -> ApplicationServices:
        """Initialize and connect the shared application services.

        If settings are omitted, they are loaded from the process environment
        and repository ``.env`` file. The database schema is initialized before
        repositories are constructed.

        Args:
            settings: Explicit configuration, or ``None`` to load environment
                settings.

        Returns:
            A service container whose repositories share one database object.

        Raises:
            DatabaseError: If database initialization fails.
        """
        current_settings = settings or Settings.from_environment()
        database = Database(current_settings.database_path)
        database.initialize()
        return cls(
            settings=current_settings,
            database=database,
            memory=MemoryRepository(database),
            puzzles=PuzzleRepository(database),
        )
