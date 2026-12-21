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


def test_ausdrueckliche_env_datei_ueberschreibt_umgebung(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "aus-der-umgebung")
    monkeypatch.delenv("LLM_BASE_URL", raising=False)  # wird nach dem Test wiederhergestellt
    env = tmp_path / "andere.env"
    env.write_text("LLM_MODEL=aus-der-datei\nLLM_BASE_URL=https://example.invalid/v1\n", encoding="utf-8")
    cfg = settings(env)
    assert (cfg.llm_model, cfg.llm_base_url) == ("aus-der-datei", "https://example.invalid/v1")
