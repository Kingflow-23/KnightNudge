# KnightNudge architecture

## Layer responsibilities

| Layer | Location | Responsibility |
|---|---|---|
| Application | `app.py` | Streamlit entry point and UI integration |
| Tutor | `src/knightnudge/tutor/` | Conversation flow and hint progression |
| Chess | `src/knightnudge/chess/` | Board operations and engine integration |
| Exercises | `src/knightnudge/exercises/` | Puzzle loading and validation |
| Memory | `src/knightnudge/memory/` | Transparent learner session state |
| LLM | `src/knightnudge/llm/` | Provider-neutral text generation |
| Evaluation | `src/knightnudge/evaluation/` | Synthetic scenarios and quality scoring |

## Trust boundaries

Python-chess owns move legality. Application tutor logic owns hint progression
and reveal timing. An LLM must never be the sole authority on legal moves or
tactical correctness. Stockfish will be a separate reference component when
implemented.

## Dependency direction

- The application coordinates layers.
- Tutor logic depends on verified chess and exercise context.
- Chess code does not depend on tutor or UI code.
- Exercise code does not depend on the LLM.
- Memory remains transparent and independently testable.
- Evaluation observes behavior without influencing legal move decisions.

## Implementation status

The repository currently contains folder placeholders only. Implementations
must be added in small, independently testable changes.
