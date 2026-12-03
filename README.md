# KnightNudge

KnightNudge is a Python-based Socratic chess tutor for beginner and intermediate
players. It helps learners recognise knight forks, pins, and hanging or
undefended pieces through progressive questions rather than immediate answers.

**Core principle:** the chess engine verifies chess; the language model teaches
chess.

This repository is at project initialisation. The architecture and quality
guardrails are prepared, while the tutor implementation is not started.

## Learning objectives

- Recognise knight forks.
- Identify pins.
- Recognise hanging or undefended pieces.
- Explain tactical reasoning rather than guessing moves.

## Planned tutoring flow

1. Present a curated chess position.
2. Ask a guiding question.
3. Accept a proposed move and natural-language explanation.
4. Validate legality with python-chess.
5. Validate tactical claims with deterministic reference data or chess analysis.
6. Give progressive hints without revealing a solution too early.
7. Record only the learner understanding and mistakes needed for the session.

A legal move is not automatically tactically correct.

## Architecture

```mermaid
flowchart LR
    App[Application] --> Tutor[Tutor]
    App --> Chess[Chess]
    App --> Exercises[Exercises]
    Tutor --> Memory[Learner memory]
    Tutor --> LLM[LLM provider]
    Chess --> pythonChess[python-chess]
    Chess -. later .-> Stockfish
    Tutor -. verified context .-> Evaluation
```

- **Application:** Streamlit entry point and UI integration.
- **Tutor:** conversation flow and hint progression.
- **Chess:** board operations and later engine analysis.
- **Exercises:** loading and validating curated puzzle data.
- **Memory:** simple, transparent learner session state.
- **LLM:** replaceable provider abstraction with an offline default.
- **Evaluation:** later synthetic scenarios and quality scoring.

## Technology stack

- Python 3.11+
- Streamlit
- python-chess
- Stockfish in a later phase
- SQLite for later persistent data
- pytest
- GitHub Actions

No paid API or secret is required.

## Project status

### Implemented

- Repository structure
- Architecture and roadmap documentation
- Repository coding instructions
- Test and CI setup
- Custom review/test agent definition

### Not implemented

- Streamlit application
- Chess move validation
- Hint manager
- Puzzle loader
- Learner memory
- LLM provider implementation
- Stockfish integration
- Learner evaluation

## Installation

```powershell
python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[test]"
```

## Configuration

Copy `.env.example` to `.env` if future provider configuration is needed.
Never commit `.env`, API keys, credentials, or real learner data.

## Running

The application is not implemented yet. The planned entry point is:

```powershell
python -m streamlit run app.py
```

## Running tests

```powershell
python -m pytest
```

## Roadmap

See [docs/DEVELOPMENT_ROADMAP.md](docs/DEVELOPMENT_ROADMAP.md).

## Limitations and responsible AI

- An LLM can produce incorrect explanations.
- The chess engine is not the sole source of teaching judgment.
- Engine analysis is not a mathematical proof of the best move.
- Learner data must be minimised and handled responsibly.
- The final project should include a NIST AI RMF assessment.

## Repository guidance

- [Architecture](docs/ARCHITECTURE.md)
- [Repository instructions](.github/copilot-instructions.md)
- [Review and test agent](.github/agents/knightnudge-review.agent.md)
- [GitHub Actions workflow](.github/workflows/ci.yml)

## Team contributions

Team member contributions will be recorded as implementation work proceeds.
