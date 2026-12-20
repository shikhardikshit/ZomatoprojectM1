import pytest
from pydantic import ValidationError

from recommender.config import PROJECT_ROOT, Settings


def test_defaults():
    s = Settings(_env_file=None)
    assert s.llm_model == "openai/gpt-oss-120b"
    assert s.llm_effort == "low"
    assert s.llm_timeout_seconds == 30
    assert (s.candidate_limit, s.result_count, s.min_matches) == (20, 5, 5)
    assert (s.budget_low_max, s.budget_medium_max) == (400, 1000)
    assert s.dataset_revision == "5738e9eda2fad49ad51c6e0ed26e761d9b947133"


def test_env_override(monkeypatch):
    monkeypatch.setenv("RESULT_COUNT", "3")
    monkeypatch.setenv("LLM_MODEL", "openai/gpt-oss-20b")
    s = Settings(_env_file=None)
    assert s.result_count == 3
    assert s.llm_model == "openai/gpt-oss-20b"


def test_e1_05_env_file_does_not_depend_on_the_current_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert Settings.model_config["env_file"] == PROJECT_ROOT / ".env"
    assert (PROJECT_ROOT / "pyproject.toml").is_file()


def test_empty_value_uses_the_default(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "")
    assert Settings(_env_file=None).llm_model == "openai/gpt-oss-120b"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("CANDIDATE_LIMIT", "twenty"),
        ("CANDIDATE_LIMIT", "0"),
        ("RESULT_COUNT", "21"),
        ("BUDGET_LOW_MAX", "1000"),
        ("LLM_EFFORT", "lowest"),
        ("DATASET_REVISION", "main"),
    ],
)
def test_e1_08_to_e1_11_invalid_settings_are_rejected(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError, match=f"(?i){name}"):
        Settings(_env_file=None)


def test_groq_key_is_read_but_never_shown(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    s = Settings(_env_file=None)
    assert s.groq_api_key.get_secret_value() == "test-key"
    assert "test-key" not in repr(s)


@pytest.mark.parametrize("value", [None, ""])
def test_e1_07_missing_or_empty_groq_key_is_not_set(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("GROQ_API_KEY", raising=False)
    else:
        monkeypatch.setenv("GROQ_API_KEY", value)
    assert Settings(_env_file=None).groq_api_key is None
