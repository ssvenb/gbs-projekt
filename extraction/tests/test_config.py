import pytest

from extraction.config import settings


def test_extra_body_aus_json(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_EXTRA_BODY", '{"chat_template_kwargs": {"enable_thinking": false}}')
    cfg = settings(tmp_path / "fehlt.env")
    assert cfg.llm_extra_body == {"chat_template_kwargs": {"enable_thinking": False}}


def test_max_tokens_standard_und_env(tmp_path, monkeypatch):
    monkeypatch.delenv("LLM_MAX_TOKENS", raising=False)
    assert settings(tmp_path / "fehlt.env").llm_max_tokens == 4000
    monkeypatch.setenv("LLM_MAX_TOKENS", "6000")
    assert settings(tmp_path / "fehlt.env").llm_max_tokens == 6000


def test_extra_body_leer(tmp_path, monkeypatch):
    monkeypatch.delenv("LLM_EXTRA_BODY", raising=False)
    assert settings(tmp_path / "fehlt.env").llm_extra_body == {}


def test_extra_body_ungueltig(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_EXTRA_BODY", "kein json")
    with pytest.raises(ValueError):
        settings(tmp_path / "fehlt.env")


def test_mehrere_keys_aus_llm_api_keys(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEYS", "k1, k2 ,,k3")
    monkeypatch.setenv("LLM_API_KEY", "alt")
    assert settings(tmp_path / "fehlt.env").llm_api_keys == ["k1", "k2", "k3"]


def test_ohne_llm_api_keys_gilt_llm_api_key(tmp_path, monkeypatch):
    monkeypatch.delenv("LLM_API_KEYS", raising=False)
    monkeypatch.setenv("LLM_API_KEY", "k1")
    assert settings(tmp_path / "fehlt.env").llm_api_keys == ["k1"]
    monkeypatch.delenv("LLM_API_KEY")
    assert settings(tmp_path / "fehlt.env").llm_api_keys == []
