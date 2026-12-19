"""FastAPI application setup and HTTP routes."""

from __future__ import annotations

import hashlib
import json
import secrets
from collections.abc import Iterator
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import chess
from src.application import ApplicationServices
from src.chess.engine import (
    StockfishAnalysisError,
    StockfishAnalyzer,
    StockfishUnavailableError,
)
from src.chess.highlights import BoardHighlights
from src.chess.position import (
    BoardInteractionError,
    BoardMode,
    IllegalMoveError,
    InvalidPositionError,
    Position,
)
from src.chess.variations import VariationManager
from src.config import Settings
from src.database import DatabaseError
from src.memory.models import (
    ConversationMessage,
    LearningSession,
    MessageRole,
    SessionStatus,
    utc_now,
)
from src.memory.passwords import hash_password, verify_password
from src.memory.repository import UsernameUnavailableError
from src.puzzles.game import PuzzleGame
from src.puzzles.models import (
    Puzzle,
    PuzzleAttempt,
    PuzzleFilters,
    PuzzleMoveResult,
)

FRONTEND_DIRECTORY = Path(__file__).resolve().parents[2] / "frontend"
SESSION_COOKIE = "knightnudge_session"
SESSION_LIFETIME = timedelta(days=14)
PUBLIC_API_PATHS = {
    "/api/health",
    "/api/auth/register",
    "/api/auth/login",
}


class SessionCreateRequest(BaseModel):
    """Request to start a session from an optional FEN."""

    fen: str | None = None


class FENRequest(BaseModel):
    """Request containing a position in FEN format."""

    fen: str


class MoveRequest(BaseModel):
    """Request containing a move in UCI format."""

    uci: str = Field(min_length=4, max_length=5)


class FreePlayMoveRequest(BaseModel):
    """Request to apply a move to a temporary Free Play position."""

    fen: str
    uci: str = Field(min_length=4, max_length=5)


class ModeRequest(BaseModel):
    """Request to change a board interaction mode."""

    mode: BoardMode


class HighlightRequest(BaseModel):
    """Request to replace the board highlights."""

    squares: list[str] = Field(default_factory=list)
    moves: list[str] = Field(default_factory=list)
    limit: int = Field(default=4, ge=1, le=8)


class VariationCreateRequest(BaseModel):
    """Request to create a named analysis variation."""

    name: str = Field(default="Variation", min_length=1, max_length=80)


class ConversationMessageRequest(BaseModel):
    """Request to save a learner message."""

    content: str = Field(min_length=1, max_length=4000)


class ProfileUpdateRequest(BaseModel):
    """Request to update learner profile fields."""

    current_elo: int | None = Field(default=None, ge=0)
    elo_source: str | None = Field(default=None, max_length=120)


class CredentialsRequest(BaseModel):
    """Account registration or sign-in credentials."""

    username: str = Field(
        min_length=3,
        max_length=32,
        pattern=r"^[A-Za-z0-9_.-]+$",
    )
    password: str = Field(min_length=8, max_length=128)


class AnalysisRequest(BaseModel):
    """Request for bounded Stockfish analysis."""

    fen: str
    time_limit_seconds: float = Field(default=1.0, gt=0, le=5)
    multipv: int = Field(default=3, ge=1, le=5)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create the API, initialize shared services, and mount the web frontend.

    Application creation initializes the configured SQLite database and
    installs the login middleware, JSON routes, and same-origin static frontend.
    Authentication and board services are attached to ``app.state`` for use by
    request handlers.

    Args:
        settings: Explicit configuration for this application instance, or
            ``None`` to load it from environment variables.

    Returns:
        A configured FastAPI application ready for an ASGI server.

    Raises:
        DatabaseError: If the database cannot be initialized.
    """
    services = ApplicationServices.create(settings)

    app = FastAPI(title="KnightNudge", version="0.1.0")
    app.state.services = services
    app.state.variation_managers = {}
    app.state.highlights = {}

    @app.middleware("http")
    async def prevent_frontend_caching(request: Request, call_next):
        response = await call_next(request)
        if not request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.middleware("http")
    async def require_login(request: Request, call_next):
        """Authenticate API requests with the opaque session cookie."""
        if (
            request.url.path.startswith("/api/")
            and request.url.path not in PUBLIC_API_PATHS
        ):
            token = request.cookies.get(SESSION_COOKIE)
            learner_id = (
                services.memory.find_learner_id_for_auth_session(_token_hash(token))
                if token
                else None
            )
            if learner_id is None:
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Sign in to continue."},
                )
            request.state.learner_id = learner_id
            request.state.session_token_hash = _token_hash(token)
        return await call_next(request)

    @app.get("/api/health")
    def health() -> JSONResponse:
        """Report whether the application database is ready."""
        try:
            with services.database.connection() as connection:
                connection.execute("SELECT 1 FROM learner_profiles LIMIT 1")
        except DatabaseError:
            return JSONResponse(
                status_code=503,
                content={"status": "error", "checks": {"database": "error"}},
            )
        return JSONResponse(content={"status": "ok", "checks": {"database": "ok"}})

    @app.post("/api/auth/register")
    def register(request: CredentialsRequest, http_request: Request) -> JSONResponse:
        """Create a local account and start an authenticated session."""
        username = request.username.casefold()
        try:
            learner_id = services.memory.register_account(
                username,
                hash_password(request.password),
            )
        except UsernameUnavailableError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        response = JSONResponse({"learner_id": learner_id, "username": username})
        _set_session_cookie(response, request=http_request, learner_id=learner_id)
        return response

    @app.post("/api/auth/login")
    def login(request: CredentialsRequest, http_request: Request) -> JSONResponse:
        """Authenticate an existing local account."""
        username = request.username.casefold()
        profile = services.memory.get_profile_by_username(username)
        if (
            profile is None
            or profile.password_hash is None
            or not verify_password(
                request.password,
                profile.password_hash,
            )
        ):
            raise HTTPException(status_code=401, detail="Invalid username or password.")
        response = JSONResponse(
            {"learner_id": profile.learner_id, "username": username}
        )
        _set_session_cookie(
            response, request=http_request, learner_id=profile.learner_id
        )
        return response

    @app.get("/api/auth/me")
    def current_account(request: Request) -> dict[str, str]:
        """Return the authenticated account identity."""
        profile = services.memory.get_profile(request.state.learner_id)
        if profile is None or profile.username is None:
            raise HTTPException(status_code=401, detail="Sign in to continue.")
        return {"learner_id": profile.learner_id, "username": profile.username}

    @app.post("/api/auth/logout")
    def logout(request: Request) -> JSONResponse:
        """Revoke the current authentication session."""
        services.memory.revoke_auth_session(request.state.session_token_hash)
        response = JSONResponse({"status": "signed_out"})
        response.delete_cookie(
            SESSION_COOKIE,
            httponly=True,
            secure=request.url.scheme == "https",
            samesite="strict",
        )
        return response

    @app.get("/api/settings")
    def get_settings() -> dict[str, Any]:
        """Return non-secret runtime configuration status."""
        analyzer = StockfishAnalyzer(services.settings.stockfish_path)
        return {
            "database_path": str(services.settings.database_path),
            "stockfish_available": analyzer.is_available,
            "llm_configured": bool(services.settings.llm_api_key),
            "tutor_enabled": False,
        }

    @app.get("/api/sessions")
    def list_sessions(request: Request) -> list[dict[str, Any]]:
        """Return all sessions owned by the authenticated learner."""
        return [
            session.to_payload()
            for session in services.memory.list_sessions(request.state.learner_id)
        ]

    @app.get("/api/sessions/active")
    def get_active_session(request: Request) -> dict[str, Any]:
        """Return or create the learner's resumable active session."""
        active = services.memory.get_or_create_active_session(request.state.learner_id)
        return active.to_payload()

    @app.post("/api/sessions")
    def create_session(
        payload: SessionCreateRequest, request: Request
    ) -> dict[str, Any]:
        """Complete the active session and start a new one."""
        try:
            position = Position(payload.fen or chess.STARTING_FEN)
        except InvalidPositionError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        learner_id = request.state.learner_id
        session = LearningSession(
            learner_id=learner_id,
            starting_fen=position.fen,
            current_fen=position.fen,
        )
        services.memory.start_session(session)
        return session.to_payload()

    @app.post("/api/sessions/{session_id}/resume")
    def resume_session(session_id: str, request: Request) -> dict[str, Any]:
        """Resume a completed session owned by the authenticated learner."""
        session = services.memory.resume_session(
            session_id,
            request.state.learner_id,
        )
        if session is None:
            raise HTTPException(status_code=404, detail="Saved session not found.")
        return session.to_payload()

    @app.get("/api/sessions/{session_id}")
    def get_session(session_id: str, request: Request) -> dict[str, Any]:
        """Return a learner-owned session."""
        session = _require_session(services, session_id, request.state.learner_id)
        return session.to_payload()

    @app.delete("/api/sessions/{session_id}")
    def delete_session(session_id: str, request: Request) -> dict[str, bool]:
        """Delete a learner-owned session and its conversation."""
        _require_session(services, session_id, request.state.learner_id)
        if not services.memory.delete_session(session_id, request.state.learner_id):
            raise HTTPException(status_code=404, detail="Learning session not found.")
        app.state.variation_managers.pop(session_id, None)
        app.state.highlights.pop(session_id, None)
        return {"deleted": True}

    @app.get("/api/sessions/{session_id}/messages")
    def list_messages(session_id: str, request: Request) -> list[dict[str, Any]]:
        """Return messages saved to a learner-owned session."""
        _require_session(services, session_id, request.state.learner_id)
        messages = services.memory.list_messages(session_id)
        return [
            {
                "message_id": message.message_id,
                "role": message.role.value,
                "content": message.content,
                "created_at": message.created_at.isoformat(),
                "metadata": message.metadata,
            }
            for message in messages
        ]

    @app.post("/api/sessions/{session_id}/messages")
    def save_conversation_message(
        session_id: str,
        payload: ConversationMessageRequest,
        request: Request,
    ) -> dict[str, Any]:
        """Save one learner message to a session."""
        session = _require_session(services, session_id, request.state.learner_id)
        content = payload.content.strip()
        if not content:
            raise HTTPException(status_code=422, detail="Message cannot be empty.")
        message = ConversationMessage(
            session_id=session_id,
            role=MessageRole.USER,
            content=content,
        )
        services.memory.save_message(message)
        services.memory.save_session(replace(session, updated_at=utc_now()))
        return {
            "message_id": message.message_id,
            "role": message.role.value,
            "content": message.content,
            "created_at": message.created_at.isoformat(),
            "metadata": message.metadata,
        }

    @app.put("/api/sessions/{session_id}/mode")
    def set_board_mode(
        session_id: str,
        payload: ModeRequest,
        request: Request,
    ) -> dict[str, Any]:
        """Change a session's board interaction mode."""
        session = _require_session(services, session_id, request.state.learner_id)
        updated = replace(
            session,
            board_mode=payload.mode,
            updated_at=utc_now(),
        )
        services.memory.save_session(updated)
        return updated.to_payload()

    @app.put("/api/sessions/{session_id}/position")
    def load_position(
        session_id: str,
        payload: FENRequest,
        request: Request,
    ) -> dict[str, Any]:
        """Replace an active session's position with a validated FEN."""
        session = _require_active_session(
            services, session_id, request.state.learner_id
        )
        position = session.to_position()
        try:
            position.load_fen(payload.fen)
        except BoardInteractionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except InvalidPositionError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        updated = session.with_position(position)
        services.memory.save_session(updated)
        return updated.to_payload()

    @app.post("/api/sessions/{session_id}/moves")
    def play_main_move(
        session_id: str,
        payload: MoveRequest,
        request: Request,
    ) -> dict[str, Any]:
        """Apply a legal move to the active main board."""
        session = _require_active_session(
            services, session_id, request.state.learner_id
        )
        position = session.to_position()
        try:
            position.apply_uci(payload.uci)
        except BoardInteractionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except IllegalMoveError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        updated = session.with_position(position)
        services.memory.save_session(updated)
        return updated.to_payload()

    @app.post("/api/sessions/{session_id}/undo")
    def undo_main_move(session_id: str, request: Request) -> dict[str, Any]:
        """Undo one move on the active main board."""
        session = _require_active_session(
            services, session_id, request.state.learner_id
        )
        position = session.to_position()
        try:
            position.undo()
        except BoardInteractionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        updated = session.with_position(position)
        services.memory.save_session(updated)
        return updated.to_payload()

    @app.post("/api/sessions/{session_id}/reset")
    def reset_main_position(session_id: str, request: Request) -> dict[str, Any]:
        """Reset the active main board to its starting position."""
        session = _require_active_session(
            services, session_id, request.state.learner_id
        )
        position = session.to_position()
        try:
            position.reset()
        except BoardInteractionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        updated = session.with_position(position)
        services.memory.save_session(updated)
        return updated.to_payload()

    @app.get("/api/sessions/{session_id}/variations")
    def list_variations(session_id: str, request: Request) -> list[dict[str, Any]]:
        """Return analysis variations for a learner-owned session."""
        manager = _variation_manager(app, session_id, request.state.learner_id)
        return [variation.to_payload() for variation in manager.list()]

    @app.post("/api/sessions/{session_id}/variations/{variation_id}/undo")
    def undo_variation(
        session_id: str,
        variation_id: str,
        request: Request,
    ) -> dict[str, Any]:
        """Undo one move in an analysis variation."""
        manager = _variation_manager(app, session_id, request.state.learner_id)
        try:
            variation = manager.get(variation_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        variation.position.undo()
        return variation.to_payload()

    @app.post("/api/sessions/{session_id}/variations/{variation_id}/reset")
    def reset_variation(
        session_id: str,
        variation_id: str,
        request: Request,
    ) -> dict[str, Any]:
        """Reset an analysis variation."""
        manager = _variation_manager(app, session_id, request.state.learner_id)
        try:
            variation = manager.get(variation_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        variation.position.reset()
        return variation.to_payload()

    @app.post("/api/sessions/{session_id}/variations")
    def create_variation(
        session_id: str,
        payload: VariationCreateRequest,
        request: Request,
    ) -> dict[str, Any]:
        """Create an independent variation from a session position."""
        session = _require_session(services, session_id, request.state.learner_id)
        position = session.to_position()
        variation = _variation_manager(
            app,
            session_id,
            request.state.learner_id,
        ).create(
            position,
            name=payload.name,
        )
        return variation.to_payload()

    @app.post("/api/sessions/{session_id}/variations/{variation_id}/moves")
    def play_variation_move(
        session_id: str,
        variation_id: str,
        payload: MoveRequest,
        request: Request,
    ) -> dict[str, Any]:
        """Apply a legal move to an analysis variation."""
        manager = _variation_manager(app, session_id, request.state.learner_id)
        try:
            manager.play(variation_id, payload.uci)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except IllegalMoveError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return manager.get(variation_id).to_payload()

    @app.get("/api/sessions/{session_id}/highlights")
    def get_highlights(session_id: str, request: Request) -> dict[str, Any]:
        """Return board highlights for a learner-owned session."""
        _require_session(services, session_id, request.state.learner_id)
        current = app.state.highlights.get(session_id, BoardHighlights())
        return current.to_payload()

    @app.put("/api/sessions/{session_id}/highlights")
    def set_highlights(
        session_id: str,
        payload: HighlightRequest,
        request: Request,
    ) -> dict[str, Any]:
        """Replace board highlights for a learner-owned session."""
        _require_session(services, session_id, request.state.learner_id)
        try:
            squares = tuple(
                chess.parse_square(value.lower()) for value in payload.squares
            )
            current = BoardHighlights.from_values(
                squares=squares,
                moves=payload.moves,
                limit=payload.limit,
            )
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        app.state.highlights[session_id] = current
        return current.to_payload()

    @app.get("/api/puzzles/count")
    def puzzle_count(
        minimum_rating: int | None = Query(default=None, ge=0),
        maximum_rating: int | None = Query(default=None, ge=0),
        theme: str | None = None,
        opening_tag: str | None = None,
    ) -> dict[str, int]:
        """Return the number of puzzles matching the optional filters."""
        try:
            filters = PuzzleFilters(
                minimum_rating=minimum_rating,
                maximum_rating=maximum_rating,
                theme=theme or None,
                opening_tag=opening_tag or None,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"count": services.puzzles.count(filters)}

    @app.get("/api/puzzles/tags")
    def puzzle_tags() -> dict[str, tuple[str, ...]]:
        """Return the distinct puzzle tags available for filtering."""
        tags = services.puzzles.available_tags()
        return {"themes": tags["theme"], "opening_tags": tags["opening"]}

    @app.get("/api/puzzles/random")
    def random_puzzle(
        request: Request,
        minimum_rating: int | None = Query(default=None, ge=0),
        maximum_rating: int | None = Query(default=None, ge=0),
        theme: str | None = None,
        opening_tag: str | None = None,
    ) -> dict[str, Any]:
        """Select a puzzle and create an in-progress attempt."""
        try:
            filters = PuzzleFilters(
                minimum_rating=minimum_rating,
                maximum_rating=maximum_rating,
                theme=theme or None,
                opening_tag=opening_tag or None,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        puzzle = services.puzzles.random(filters)
        if puzzle is None:
            raise HTTPException(
                status_code=404,
                detail="No puzzles match these filters. Import the puzzle CSV first.",
            )
        attempt_id = services.puzzles.create_attempt(
            request.state.learner_id,
            puzzle.puzzle_id,
        )
        game = PuzzleGame(puzzle)
        return game.to_payload(puzzle, attempt_id, "in_progress")

    @app.get("/api/puzzles/attempts/{attempt_id}")
    def get_puzzle_attempt(attempt_id: str, request: Request) -> dict[str, Any]:
        """Return a learner-owned puzzle attempt."""
        attempt, puzzle, game = _require_puzzle_attempt(
            services,
            attempt_id,
            request.state.learner_id,
        )
        return game.to_payload(puzzle, attempt_id, attempt.status)

    @app.post("/api/puzzles/attempts/{attempt_id}/retry")
    def retry_puzzle_attempt(attempt_id: str, request: Request) -> dict[str, Any]:
        """Create a fresh attempt at a learner-owned failed puzzle."""
        attempt, puzzle, _ = _require_puzzle_attempt(
            services,
            attempt_id,
            request.state.learner_id,
        )
        if attempt.status != "failed":
            raise HTTPException(
                status_code=409,
                detail="Only a failed puzzle attempt can be retried.",
            )
        retry_id = services.puzzles.create_attempt(
            request.state.learner_id,
            puzzle.puzzle_id,
        )
        return PuzzleGame(puzzle).to_payload(puzzle, retry_id, "in_progress")

    @app.post("/api/puzzles/attempts/{attempt_id}/moves")
    def play_puzzle_move(
        attempt_id: str,
        payload: MoveRequest,
        request: Request,
    ) -> dict[str, Any]:
        """Validate and record one puzzle move."""
        attempt, puzzle, game = _require_puzzle_attempt(
            services,
            attempt_id,
            request.state.learner_id,
        )
        if attempt.status != "in_progress":
            raise HTTPException(
                status_code=409, detail="This puzzle attempt is complete."
            )
        try:
            result = game.submit_move(payload.uci)
        except IllegalMoveError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return _record_puzzle_move(
            services,
            puzzle,
            game,
            attempt_id,
            payload.uci,
            result,
        )

    @app.post("/api/puzzles/attempts/{attempt_id}/show-correct-move")
    def show_correct_puzzle_move(
        attempt_id: str,
        request: Request,
    ) -> dict[str, Any]:
        """Play and record only the next learner move in the solution."""
        attempt, puzzle, game = _require_puzzle_attempt(
            services,
            attempt_id,
            request.state.learner_id,
        )
        if attempt.status != "in_progress":
            raise HTTPException(
                status_code=409, detail="This puzzle attempt is complete."
            )
        try:
            move_uci, result = game.play_next_solution_move()
        except ValueError as exc:
            raise HTTPException(
                status_code=409,
                detail="This puzzle attempt is complete.",
            ) from exc
        return _record_puzzle_move(
            services,
            puzzle,
            game,
            attempt_id,
            move_uci,
            result,
            revealed_move_uci=move_uci,
        )

    @app.get("/api/puzzles/attempts/{attempt_id}/hint")
    def get_puzzle_hint(
        attempt_id: str,
        request: Request,
    ) -> dict[str, str]:
        """Return the next learner move without changing the attempt."""
        attempt, _puzzle, game = _require_puzzle_attempt(
            services,
            attempt_id,
            request.state.learner_id,
        )
        if attempt.status != "in_progress":
            raise HTTPException(
                status_code=409, detail="This puzzle attempt is complete."
            )
        try:
            return {"hint_move_uci": game.next_learner_move_uci()}
        except ValueError as exc:
            raise HTTPException(
                status_code=409,
                detail="This puzzle attempt is complete.",
            ) from exc

    @app.get("/api/profile")
    def get_profile(request: Request) -> dict[str, Any]:
        """Return the authenticated learner's profile."""
        profile = services.memory.get_profile(request.state.learner_id)
        if profile is None:
            raise HTTPException(status_code=404, detail="Learner profile not found.")
        return profile.to_payload()

    @app.put("/api/profile")
    def update_profile(
        payload: ProfileUpdateRequest,
        request: Request,
    ) -> dict[str, Any]:
        """Update the authenticated learner's profile."""
        learner_id = request.state.learner_id
        profile = services.memory.get_profile(learner_id)
        if profile is None:
            raise HTTPException(status_code=404, detail="Learner profile not found.")
        updated = replace(
            profile,
            current_elo=payload.current_elo,
            elo_source=payload.elo_source.strip() if payload.elo_source else None,
            updated_at=utc_now(),
        )
        services.memory.save_profile(updated)
        saved = services.memory.get_profile(learner_id)
        if saved is None:
            raise HTTPException(
                status_code=500, detail="Learner profile could not be saved."
            )
        return saved.to_payload()

    @app.get("/api/history")
    def get_history(request: Request) -> dict[str, Any]:
        """Return completed sessions and puzzle attempts."""
        learner_id = request.state.learner_id
        sessions = services.memory.list_completed_sessions(learner_id)
        attempts = services.puzzles.list_attempts(learner_id)
        return {
            "sessions": [session.to_payload() for session in sessions],
            "puzzle_attempts": [
                {
                    "attempt_id": attempt.attempt_id,
                    "puzzle_id": attempt.puzzle_id,
                    "status": attempt.status,
                    "started_at": attempt.started_at.isoformat(),
                    "completed_at": (
                        attempt.completed_at.isoformat()
                        if attempt.completed_at
                        else None
                    ),
                    "moves_uci": attempt.moves_uci,
                }
                for attempt in attempts
            ],
        }

    @app.post("/api/free-play/moves")
    def play_free_play_move(payload: FreePlayMoveRequest) -> dict[str, Any]:
        """Apply a legal move to a temporary Free Play position."""
        try:
            return _apply_free_play_move(payload.fen, payload.uci)
        except InvalidPositionError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except IllegalMoveError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/analysis")
    def analyze_position(request: AnalysisRequest) -> dict[str, Any]:
        """Return one bounded Stockfish analysis."""
        try:
            board = Position(request.fen).board
        except InvalidPositionError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        analyzer = StockfishAnalyzer(services.settings.stockfish_path)
        try:
            result = analyzer.analyze(
                board,
                request.time_limit_seconds,
                request.multipv,
            )
        except StockfishUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except StockfishAnalysisError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return result.to_payload(board)

    @app.post("/api/analysis/stream")
    def stream_analysis(request: AnalysisRequest) -> StreamingResponse:
        """Stream progressively deeper Stockfish analysis."""
        try:
            board = Position(request.fen).board
        except InvalidPositionError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        analyzer = StockfishAnalyzer(services.settings.stockfish_path)

        def events() -> Iterator[str]:
            """Generate server-sent event payloads from the engine."""
            try:
                for result in analyzer.stream(board, request.multipv):
                    payload = result.to_payload(board)
                    yield f"data: {json.dumps(payload)}\n\n"
            except StockfishUnavailableError as exc:
                yield f"data: {json.dumps({'error': str(exc), 'status': 503})}\n\n"
            except StockfishAnalysisError as exc:
                yield f"data: {json.dumps({'error': str(exc), 'status': 502})}\n\n"

        return StreamingResponse(
            events(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    app.mount(
        "/",
        StaticFiles(directory=FRONTEND_DIRECTORY, html=True),
        name="frontend",
    )
    return app


def _require_session(
    services: ApplicationServices,
    session_id: str,
    learner_id: str,
) -> LearningSession:
    """Load a session only when it belongs to the requesting learner.

    Args:
        services: Application services used to retrieve the session.
        session_id: Identifier supplied by the request.
        learner_id: Authenticated learner expected to own the session.

    Returns:
        The requested learner-owned session.

    Raises:
        HTTPException: A 404 response when the session is missing or belongs to
            another learner; ownership is intentionally not disclosed.
    """
    session = services.memory.get_session(session_id)
    if session is None or session.learner_id != learner_id:
        raise HTTPException(status_code=404, detail="Learning session not found.")
    return session


def _require_active_session(
    services: ApplicationServices,
    session_id: str,
    learner_id: str,
) -> LearningSession:
    """Require an existing learner-owned session that is still active.

    Args:
        services: Application services used to retrieve the session.
        session_id: Identifier supplied by the request.
        learner_id: Authenticated learner expected to own the session.

    Returns:
        The active session.

    Raises:
        HTTPException: 404 if the session is missing or not learner-owned, or
            409 if the session has already been completed.
    """
    session = _require_session(services, session_id, learner_id)
    if session.status is not SessionStatus.ACTIVE:
        raise HTTPException(status_code=409, detail="Learning session is completed.")
    return session


def _variation_manager(
    app: FastAPI,
    session_id: str,
    learner_id: str,
) -> VariationManager:
    """Return the in-memory variation manager for an owned session.

    A manager is created on first access. Variations are held in application
    memory and are therefore not restored after an application restart.

    Args:
        app: Running FastAPI application whose state owns the managers.
        session_id: Session whose variations are being accessed.
        learner_id: Authenticated owner required to access that session.

    Returns:
        The session's existing or newly created variation manager.

    Raises:
        HTTPException: 404 if the session is missing or not learner-owned.
    """
    managers: dict[str, VariationManager] = app.state.variation_managers
    _require_session(app.state.services, session_id, learner_id)
    if session_id not in managers:
        managers[session_id] = VariationManager()
    return managers[session_id]


def _require_puzzle_attempt(
    services: ApplicationServices,
    attempt_id: str,
    learner_id: str,
) -> tuple[PuzzleAttempt, Puzzle, PuzzleGame]:
    """Load an owned puzzle attempt and rebuild its current game state.

    Attempt history stores every submitted move. Replaying that history through
    ``PuzzleGame`` restores the board without persisting the solution line.

    Args:
        services: Application services used to load puzzle data and attempts.
        attempt_id: Attempt identifier supplied by the request.
        learner_id: Authenticated learner expected to own the attempt.

    Returns:
        The persisted attempt, its puzzle, and a game restored to the attempt's
        current state.

    Raises:
        HTTPException: 404 if the attempt is missing, belongs to another
            learner, or references a missing puzzle; 500 if stored move history
            cannot be replayed.
    """
    attempt = services.puzzles.get_attempt(attempt_id)
    if attempt is None or attempt.learner_id != learner_id:
        raise HTTPException(status_code=404, detail="Puzzle attempt not found.")
    puzzle = services.puzzles.get(attempt.puzzle_id)
    if puzzle is None:
        raise HTTPException(status_code=404, detail="Puzzle not found.")
    game = PuzzleGame(puzzle)
    try:
        for move_uci in attempt.moves_uci:
            game.submit_move(move_uci)
    except (IllegalMoveError, ValueError) as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Could not restore puzzle attempt: {exc}",
        ) from exc
    return attempt, puzzle, game


def _record_puzzle_move(
    services: ApplicationServices,
    puzzle: Puzzle,
    game: PuzzleGame,
    attempt_id: str,
    move_uci: str,
    result: PuzzleMoveResult,
    revealed_move_uci: str | None = None,
) -> dict[str, Any]:
    """Persist a played puzzle move and serialize the updated attempt."""
    if result.complete:
        status = "solved"
        solved = True
    elif not result.correct:
        status = "failed"
        solved = False
    else:
        status = "in_progress"
        solved = None
    try:
        services.puzzles.record_attempt_move(attempt_id, move_uci, solved)
    except ValueError as exc:
        raise HTTPException(
            status_code=409,
            detail="This puzzle attempt is complete.",
        ) from exc
    payload = {
        **game.to_payload(puzzle, attempt_id, status),
        "correct": result.correct,
        "opponent_move_uci": result.opponent_move_uci,
    }
    if revealed_move_uci is not None:
        payload["revealed_move_uci"] = revealed_move_uci
    return payload


def _apply_free_play_move(fen: str, move_uci: str) -> dict[str, Any]:
    """Apply one legal move to a temporary position and describe the result.

    The input position is reconstructed for each request; no session or
    persistent board state is changed.

    Args:
        fen: Current Free Play position.
        move_uci: Legal move in UCI notation.

    Returns:
        The resulting FEN, move in UCI and SAN, and resulting game-status flags.

    Raises:
        InvalidPositionError: If ``fen`` does not describe a valid position.
        IllegalMoveError: If the move is malformed or illegal in that position.
    """
    position = Position(fen)
    board = position.board
    move = position.apply_uci(move_uci)
    return {
        "fen": position.fen,
        "move_uci": move.uci(),
        "move_san": board.san(move),
        **position.game_status(),
    }


def _token_hash(token: str) -> str:
    """Return the SHA-256 digest used to store an auth token safely.

    Args:
        token: Random opaque token sent only through the session cookie.

    Returns:
        Lowercase hexadecimal digest suitable for the database key.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _set_session_cookie(
    response: JSONResponse,
    request: Request,
    learner_id: str,
) -> None:
    """Create an expiring auth record and set its opaque browser cookie.

    Only the token digest is stored in SQLite. The raw token is returned to the
    browser in an HttpOnly, SameSite=Strict cookie, marked Secure for HTTPS.

    Args:
        response: Response that will carry the cookie.
        request: Current request, used to determine whether HTTPS is active.
        learner_id: Account to associate with the new auth session.
    """
    token = secrets.token_urlsafe(32)
    expires_at = utc_now() + SESSION_LIFETIME
    app_services: ApplicationServices = request.app.state.services
    app_services.memory.create_auth_session(
        learner_id,
        _token_hash(token),
        expires_at,
    )
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="strict",
        path="/",
    )
