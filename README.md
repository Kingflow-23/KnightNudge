# KnightNudge

KnightNudge is a planned conversational chess tutor that helps learners
understand positions and explain their reasoning. It should guide learners
through questions and progressive hints instead of immediately giving away
answers.

The chess layer will be responsible for checking board state, move legality,
and analysis. The language model will help phrase the tutoring conversation,
but will not be the authority on chess correctness.

## What we are building

The initial product is intended to let a learner:

1. Start a session from a FEN or a position they build on the board.
2. Discuss the position and propose moves in conversation.
3. Receive Socratic questions, progressive hints, and explanations.
4. Explore chess analysis verified independently of the language model.
5. Practise the discussed concepts with relevant curated puzzles.
6. Keep useful reasoning and progress in the active learning session.

Persistent learner history is a possible later extension; the initial session
memory should stay small and transparent.

The product requirements and intended behavior are described in
[docs/PROJECT.md](docs/PROJECT.md). This repository currently contains only
the initial structure and development setup; the application is not
implemented.

## Repository layout

| Path | Purpose |
|---|---|
| `frontend/` | Learner-facing application interface. |
| `src/chess/` | Board operations, move validation, and future engine analysis. |
| `src/tutor/` | Conversation flow and progressive hints. |
| `src/llm/` | Language-model provider boundary. |
| `src/memory/` | Learner and session context. |
| `src/evaluation/` | Evaluation of tutor behavior and quality. |
| `data/puzzles/` | Curated puzzle data for practice and assessment. |
| `tests/` | Automated tests for the project. |
| `docs/` | Product requirements and architecture notes. |

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for component boundaries and
dependency rules.

## Development setup

Use Python 3.11 or newer:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Tests

Run the test suite from the repository root:

```powershell
python -m pytest
```

GitHub Actions runs the same test command on pushes and pull requests.

## Planned technology

- Python for application and domain logic.
- Streamlit for the initial learner interface.
- `python-chess` for chess board and move validation.
- A chess engine for additional analysis in a later phase.
- pytest for automated tests.

Runtime dependencies will be added when their implementation begins. No
language-model API key is required for repository setup.
