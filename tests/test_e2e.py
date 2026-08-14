"""E2E: основной поток (форма → классификация → очередь → статусы → пересортировка)."""
import csv
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import src.store as store  # noqa: E402
from src import analytics, history, pipeline  # noqa: E402
from src.llm_client import classify_with_llm  # noqa: E402


def fake_llm(text):
    """Эмуляция LLM-контура (без сети): детерминированная классификация."""
    low = text.lower()
    if "!!!" in text or "неделю" in low or "ухожу" in low:
        return {"category": "жалоба", "priority": "critical", "summary": "Жалоба",
                "next_step": "Связаться", "confidence": 0.95}
    if "вернуть" in low or "оформить" in low or "поменять" in low:
        return {"category": "заявка", "priority": "normal", "summary": "Заявка",
                "next_step": "Оформить", "confidence": 0.9}
    if "не могу" in low or "ошибк" in low:
        return {"category": "техпроблема", "priority": "high", "summary": "Сбой",
                "next_step": "В ИТ", "confidence": 0.9}
    if "крипто" in low or "ссылка" in low:
        return {"category": "спам", "priority": "low", "summary": "Спам",
                "next_step": "Не отвечать", "confidence": 0.98}
    return {"category": "вопрос", "priority": "normal", "summary": "Вопрос",
            "next_step": "Ответить", "confidence": 0.85}


@pytest.fixture(autouse=True)
def clean_store(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "STORE_FILE", tmp_path / "store.json")
    store.reset_store()
    yield
    store.reset_store()


def test_full_flow_form_to_queue():
    item = pipeline.process_message("ГДЕ МОЙ ЗАКАЗ!!! Жду неделю!!!", "Иван", "ivan@example.com",
                                    llm_func=fake_llm, channel="форма")
    assert store.count() == 1
    assert item["id"].startswith("T-")
    assert item["category"] == "жалоба"
    assert item["priority"] == "critical"
    assert item["source"] == "llm"
    assert item["channel"] == "форма"
    assert item["status"] == "новая"

    store.update_status(item["id"], "в работе")
    assert store.get_by_id(item["id"])["status"] == "в работе"


def test_e2e_csv_batch_sort_and_history():
    rows = [
        ("Где мой заказ?", "Иван", "ivan@example.com"),
        ("Купите криптовалюту по ссылке!", "Бот", "bot@spam.com"),
        ("ГДЕ МОЙ ЗАКАЗ!!! Жду неделю!!!", "Анна", "anna@example.com"),
        ("Хочу оформить возврат.", "Анна", "anna@example.com"),
    ]
    report = pipeline.process_batch(rows, llm_func=fake_llm)
    assert report["processed"] == 4
    cov = report["coverage"]["coverage_pct"]
    assert cov == 100.0

    for i in store.list_queue():
        assert i["channel"] == "csv"
        assert i["id"].startswith("T-")

    q = store.list_queue("priority")
    priorities = [i["priority"] for i in q]
    assert priorities[0] == "critical"
    assert priorities[-1] == "low"

    hist = history.client_history("anna@example.com")
    assert len(hist) == 2
    assert {h["category"] for h in hist} == {"жалоба"}
    assert sum(1 for h in hist if h.get("duplicate")) == 1

    s = analytics.summary()
    assert s["total"] == 3
    assert s["by_category"]["спам"] == 1
    assert report["attached"] == 1


def test_e2e_pii_masked_before_llm():
    seen = []

    def spy_llm(text):
        seen.append(text)
        return fake_llm(text)

    pipeline.process_message("Иван Петров, ivan@example.com, заказ №12345, тел 8 900 111 22 33 хочет вернуть",
                             "Иван Петров", "ivan@example.com", llm_func=spy_llm)
    assert seen, "LLM должен вызываться"
    llm_text = seen[0].lower()
    assert "ivan@example.com" not in llm_text
    assert "12345" not in llm_text
    assert "8 900 111 22 33" not in llm_text
    assert "иван петров" not in llm_text


def test_real_llm_e2e_if_key():
    """E2E с живым Gemini — выполняется, только если ключ в .env (прогон run1)."""
    from src.config import API_KEY
    if not API_KEY:
        pytest.skip("GEMINI_API_KEY не задан")
    item = pipeline.process_message("ГДЕ МОЙ ЗАКАЗ!!! Жду неделю!!! Ухожу к конкурентам!",
                                    "Тест", "test@example.com", llm_func=classify_with_llm)
    assert item["category"] == "жалоба"
    assert item["priority"] in ("critical", "high")
    assert item["source"] == "llm"