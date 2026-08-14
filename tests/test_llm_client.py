"""Unit-тесты M3: JSON-извлечение, ошибки, пустой ответ."""
import pytest

from src.llm_client import LLMError, _extract_json, classify_with_llm


def test_extract_json_fenced():
    raw = "```json\n{\"category\": \"вопрос\"}\n```"
    assert _extract_json(raw)["category"] == "вопрос"


def test_extract_json_plain():
    raw = 'Текст перед {"category": "жалоба", "confidence": 0.9} и после'
    d = _extract_json(raw)
    assert d["confidence"] == 0.9


def test_extract_json_no_json_raises():
    with pytest.raises(ValueError):
        _extract_json("просто текст без json")


def test_classify_success(monkeypatch):
    class FakeModel:
        def generate_content(self, prompt, **kw):
            return type("R", (), {"text": '{"category":"вопрос","priority":"normal","summary":"с","next_step":"н","confidence":0.9}'})()

    class FakeGenai:
        @staticmethod
        def configure(**kw):
            pass

        def GenerativeModel(self, name):
            return FakeModel()

    monkeypatch.setattr("src.llm_client._client", lambda: FakeGenai())
    r = classify_with_llm("маскированный текст")
    assert r["category"] == "вопрос"
    assert r["source"] == "llm"


def test_classify_api_error(monkeypatch):
    class FakeModel:
        def generate_content(self, prompt, **kw):
            raise ConnectionError("timeout")

    class FakeGenai:
        @staticmethod
        def configure(**kw):
            pass

        def GenerativeModel(self, name):
            return FakeModel()

    monkeypatch.setattr("src.llm_client._client", lambda: FakeGenai())
    with pytest.raises(LLMError):
        classify_with_llm("текст")


def test_no_key_raises(monkeypatch):
    monkeypatch.setattr("src.llm_client.API_KEY", "")
    monkeypatch.setattr("src.llm_client._CACHE", {})
    with pytest.raises(LLMError):
        classify_with_llm("текст")