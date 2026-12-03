from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXPECTED_DIRECTORIES = (
    "frontend",
    "src/chess",
    "src/evaluation",
    "src/llm",
    "src/memory",
    "src/tutor",
    "data/puzzles",
    "docs",
    "tests",
)


def test_initial_repository_directories_exist():
    missing = [path for path in EXPECTED_DIRECTORIES if not (ROOT / path).is_dir()]

    assert not missing, f"Expected repository directories are missing: {missing}"
