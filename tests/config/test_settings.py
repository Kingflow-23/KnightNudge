"""Test environment-based application settings."""

from src.config import Settings


def test_settings_read_environment_without_exposing_secrets(monkeypatch, tmp_path):
    database_path = tmp_path / "custom.sqlite3"
    monkeypatch.setenv("KNIGHTNUDGE_DATABASE_PATH", str(database_path))
    monkeypatch.setenv("STOCKFISH_PATH", "stockfish.exe")
    monkeypatch.setenv("LLM_API_KEY", "test-secret")

    settings = Settings.from_environment()

    assert settings.database_path == database_path
    assert settings.stockfish_path == "stockfish.exe"
    assert settings.llm_api_key == "test-secret"


def test_settings_load_values_from_dotenv_file(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "KNIGHTNUDGE_DATABASE_PATH='data\\\\local.sqlite3'\n"
        "STOCKFISH_PATH='C:\\\\tools\\\\stockfish.exe'\n"
        "LLM_API_KEY=''\n"
        "LLM_BASE_URL='http://localhost:11434/v1'\n"
        "LLM_MODEL='llama3.2'\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("src.config.settings.ENVIRONMENT_FILE", env_file)
    monkeypatch.delenv("KNIGHTNUDGE_DATABASE_PATH", raising=False)
    monkeypatch.delenv("STOCKFISH_PATH", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)

    settings = Settings.from_environment()

    assert str(settings.database_path) == "data\\local.sqlite3"
    assert settings.stockfish_path == "C:\\tools\\stockfish.exe"
    assert settings.llm_api_key is None
    assert settings.llm_base_url == "http://localhost:11434/v1"
    assert settings.llm_model == "llama3.2"
