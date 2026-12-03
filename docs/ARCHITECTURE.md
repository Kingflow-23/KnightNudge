# KnightNudge architecture

## Components

```mermaid
flowchart LR
    Learner --> Frontend
    Frontend --> Tutor
    Tutor --> Chess[Chess verification]
    Tutor --> Puzzles[Puzzle data]
    Tutor --> Memory[Session memory]
    Tutor --> LLM[Language-model provider]
    Tutor -. assessed by .-> Evaluation
```

| Component | Location | Responsibility |
|---|---|---|
| Frontend | `frontend/` | Present the board and conversation to the learner. |
| Tutor | `src/tutor/` | Manage the conversation and progressive hints. |
| Chess | `src/chess/` | Manage positions, validate moves, and later request engine analysis. |
| Puzzles | `data/puzzles/` | Store the curated exercises used for practice and assessment. |
| Memory | `src/memory/` | Keep only the learner context needed for a session. |
| LLM | `src/llm/` | Keep language-model access replaceable and separate from chess rules. |
| Evaluation | `src/evaluation/` | Assess tutor behavior without changing chess decisions. |

## Rules

- The frontend coordinates user interaction; it does not own chess rules.
- The tutor uses chess and puzzle results as verified context.
- Chess validation must not depend on the tutor or language model.
- The language model may explain verified results, but cannot be the sole
  authority for move legality or tactical correctness.
- Keep each component independently testable and add complexity only when a
  real feature needs it.

## Current status

This is the initial repository setup. The folders are placeholders; no
application, tutoring flow, chess validation, or memory behavior is
implemented yet.
