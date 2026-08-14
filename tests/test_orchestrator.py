"""Unit-тесты M4: оркестратор (fallback, валидация, needs_review)."""
import pytest

from src.orchestrator import classify_message


def fake_llm_ok(text):
    return {"category": "жалоба", "priority": "critical", "summary": "с",
            "next_step": "н", "confidence": 0.95}


def fake_llm_low_conf(text):
    return {"category": "вопрос", "priority": "normal", "summary": "с",
            "next_step": "н", "confidence": 0.4}


def fake_llm_invalid(text):
    raise ValueError("bad json")


def fake_llm_category_outside(text):
    return {"category": "музыка", "priority": "ultra", "summary": "с",
            "next_step": "н", "confidence": 0.9}


def test_llm_path():
    r = classify_message("Текст обращения", llm_func=fake_llm_ok)
    assert r["source"] == "llm"
    assert r["category"] == "жалоба"
    assert r["priority"] == "critical"
    assert r["needs_review"] is False


def test_low_confidence_needs_review():
    r = classify_message("Вопрос", llm_func=fake_llm_low_conf)
    assert r["needs_review"] is True
    assert r["source"] == "llm"


def test_fallback_on_error():
    r = classify_message("Жалуемся!!!", llm_func=fake_llm_invalid)
    assert r["source"] == "rules"
    assert r["_outcome"]["status"] == "fallback"
    assert r["category"] in ("жалоба", "другое")


def test_category_and_priority_normalized():
    r = classify_message("Текст", llm_func=fake_llm_category_outside)
    assert r["category"] == "другое"
    assert r["priority"] == "normal"
    assert r["needs_review"] is True


def test_rules_fallback_deterministic_without_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    r = classify_message("Где доставка?", llm_func=fake_llm_invalid)
    assert r["source"] == "rules"


def test_complaint_low_upgraded():
    def low_priority_complaint(text):
        return {"category": "жалоба", "priority": "low", "summary": "с",
                "next_step": "н", "confidence": 0.9}
    r = classify_message("Жалоба", llm_func=low_priority_complaint)
    assert r["priority"] in ("high", "critical")


def test_tech_blocker_upgraded_to_high():
    def tech_normal(text):
        return {"category": "техпроблема", "priority": "normal", "summary": "с",
                "next_step": "н", "confidence": 0.9}
    r = classify_message("Не могу войти в личный кабинет, неверный пароль", llm_func=tech_normal)
    assert r["priority"] == "high"


def test_question_misclassified_tech_blocker():
    def wrong_question(text):
        return {"category": "вопрос", "priority": "normal", "summary": "с",
                "next_step": "н", "confidence": 0.95}
    r = classify_message("Не могу войти в личный кабинет, неверный пароль", llm_func=wrong_question)
    assert r["category"] == "техпроблема"
    assert r["priority"] == "high"
    assert r["needs_review"] is True


def test_plain_question_not_reclassified():
    def ok_question(text):
        return {"category": "вопрос", "priority": "normal", "summary": "с",
                "next_step": "н", "confidence": 0.95}
    r = classify_message("Подскажите, есть ли в наличии модель X?", llm_func=ok_question)
    assert r["category"] == "вопрос"
    assert r["priority"] == "normal"


def test_log_no_pii(tmp_path, monkeypatch):
    import io
    import logging

    import src.orchestrator as orch
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setLevel(logging.INFO)
    monkeypatch.setattr(orch.logger, "handlers", [handler])
    classify_message("Иван Петров, ivan@example.com, заказ №12345", llm_func=fake_llm_ok)
    text = stream.getvalue()
    assert "ivan@example.com" not in text
    assert "12345" not in text
    assert "Иван" not in text