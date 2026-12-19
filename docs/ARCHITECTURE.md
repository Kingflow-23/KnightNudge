# KnightNudge architecture

KnightNudge groups backend code into clear component packages under `src/`.
The browser talks to a local FastAPI server, which connects the interface to
the chess, puzzle, and storage code.

## Component flow

```mermaid
flowchart LR
    Learner --> Frontend[HTML CSS JS frontend]
    Frontend --> API[FastAPI API]
    API --> Auth[Local account sessions]
    Auth --> Memory[SQLite persistence]
    API --> App[Application services]
    API --> Chess[Chess domain]
    API --> Engine[Stockfish]
    App --> Puzzles[Puzzle infrastructure]
    App --> Memory
    Tutor[Future tutor workstream] -. integrates through .-> App
    Tutor -. may use .-> LLM[LLM interface]
    Evaluation[Separate evaluation workstream] -. tests .-> App
```

## Responsibilities

| Component | Location | Owns |
|---|---|---|
| Web interface | `frontend/` | HTML, CSS, and browser interactions. |
| API and authentication | `src/api/` | Serves the interface, handles browser requests, and scopes requests to a signed-in learner. |
| Application | `src/application/` | Creates and connects shared services. |
| Database | `src/database/` | Owns the SQLite schema, migrations, and connection management. |
| Configuration | `src/config/` | Loads environment-based application settings. |
| Chess | `src/chess/` | Positions, legal moves, editing, variations, highlights, and Stockfish analysis. |
| Puzzles | `src/puzzles/` | Imports and filters puzzles, then checks solution moves. |
| Memory | `src/memory/` | Stores account profiles, password hashes, expiring login sessions, learning sessions, messages, and puzzle attempts in SQLite. |
| LLM contract | `src/llm/` | Defines provider-neutral request and response types; it does not generate tutoring responses. |
| Tests | `tests/` | Groups component tests in folders such as `chess/`, `database/`, `memory/`, and `puzzles/`. |
| Reserved work | `src/tutor/`, `src/evaluation/` | Left for the separate tutoring and evaluation workstreams. |

## Dependency rules

- The browser frontend calls the same-origin API and does not implement chess
  rules.
- Local accounts use salted PBKDF2-SHA256 password hashes and expiring,
  HttpOnly session cookies. Password records use
  `pbkdf2_sha256$<iterations>$<Base64-salt>$<Base64-digest>` format and
  contain no plaintext password. SQLite itself is not encrypted.
- Learning Studio messages are stored against their session for future tutor
  work; no tutor response or evaluation is generated.
- One active learning session is enforced per learner. Reopening the app
  resumes that session; starting a new session completes it and adds it to
  saved-session history.
- Saved-session deletion is scoped to the signed-in learner and cascades to its
  conversation messages.
- Free play validates click, keyboard, and drag-and-drop moves through the
  chess domain without saving the temporary line. Its cancellable analysis
  stream sends Stockfish MultiPV updates to the browser, which displays the
  leading lines and their candidate-move arrows.
- The API composes application services; domain code does not depend on the
  frontend or web framework.
- The chess domain uses `python-chess`; it does not depend on tutor policy or
  the LLM.
- Puzzle ingestion and validation are independent of the UI.
- Variations are separate positions and never mutate the main board.
- Stockfish is required for engine analysis; missing executables and failed
  analyses are reported explicitly.
- No LLM provider is currently configured or invoked. If one is added, its
  output must not become the authority for move legality or chess analysis.
- Profile storage records data but does not judge learner understanding.

## Developer setup

Installation, dataset downloads, Stockfish configuration, and run/test
commands are documented in the [setup guide](SETUP.md).
