"""Тесты операторского цикла и новых правил владельца:
взятие/закрытие, эскалация SLA 6 ч, ранжирование очереди, дедуп 24 ч, вежливый отказ."""
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import src.store as store  # noqa: E402
from src import pipeline  # noqa: E402


def fake_llm(text):
    low = text.lower()
    if "крипто" in low or "ссылка" in low or "казино" in low:
        return {"category": "спам", "priority": "low", "summary": "Спам",
                "next_step": "Не отвечать", "confidence": 0.98}
    if "погода" in low or "как дела" in low:
        return {"category": "другое", "priority": "low", "summary": "Офтопик",
                "next_step": "—", "confidence": 0.9}
    if "!!!":  # noqa: F632
        return {"category": "жалоба", "priority": "critical", "summary": "Жалоба",
                "next_step": "Связаться", "confidence": 0.95}
    if "вернуть" in low or "оформить" in low:
        return {"category": "заявка", "priority": "normal", "summary": "Заявка",
                "next_step": "Оформить", "confidence": 0.9}
    return {"category": "вопрос", "priority": "normal", "summary": "Вопрос",
            "next_step": "Ответить", "confidence": 0.85}


@pytest.fixture(autouse=True)
def clean_store(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "STORE_FILE", tmp_path / "store.json")
    store.reset_store()
    yield
    store.reset_store()


def _seed(status="новая", priority="normal", taken_hours_ago=None, email="a@e.com",
          created=None, category="вопрос"):
    item = store._base_item("тест " + email, "Клиент", email, {"category": category})
    item["status"] = status
    item["priority"] = priority
    if created:
        item["created"] = created
    else:
        item["created"] = (datetime.now() - timedelta(hours=1)).isoformat()
    if taken_hours_ago is not None and status == "в работе":
        item["taken_by"] = "Оператор А"
        item["taken_at"] = (datetime.now() - timedelta(hours=taken_hours_ago)).isoformat()
        item["status"] = "в работе"
    data = store._load()
    data.append(item)
    store._save(data)
    return item


def test_take_and_close_ticket():
    item = pipeline.process_message("Хочу вернуть товар", "Кл", "x@e.com", llm_func=fake_llm)
    assert store.take_ticket(item["id"], "Мария")
    t = store.get_by_id(item["id"])
    assert t["status"] == "в работе"
    assert t["taken_by"] == "Мария"
    assert t["taken_at"]
    assert store.close_ticket(item["id"], "Мария", "Возврат оформлен")
    t = store.get_by_id(item["id"])
    assert t["status"] == "решена"
    assert t["closed_by"] == "Мария"
    assert t["resolution"] == "Возврат оформлен"
    assert t["closed_at"]


def test_take_requires_operator_name():
    item = pipeline.process_message("Вопрос", "Кл", "y@e.com", llm_func=fake_llm)
    with pytest.raises(ValueError):
        store.take_ticket(item["id"], "   ")


def test_sla_escalation_after_6h():
    item = _seed(status="в работе", priority="high", taken_hours_ago=1, email="sla@e.com")
    escalated = store.check_sla(now=datetime.now() + timedelta(hours=7))
    assert len(escalated) == 1
    t = store.get_by_id(item["id"])
    assert t["status"] == "новая"
    assert t["priority"] == "critical"
    assert t["escalated"] is True
    assert any("не был закрыт оператором" in c and "Оператор А" in c for c in t["comments"])


def test_sla_no_escalation_within_window():
    _seed(status="в работе", taken_hours_ago=2, email="ok@e.com")
    assert store.check_sla(now=datetime.now()) == []


def test_sla_skips_closed_and_new():
    _seed(status="в работе", taken_hours_ago=10, email="a@e.com")
    _seed(status="решена", taken_hours_ago=10, email="b@e.com")
    _seed(status="новая", email="c@e.com")
    escalated = store.check_sla(now=datetime.now() + timedelta(hours=11))
    assert len(escalated) == 1


def test_queue_ranking_new_first_working_and_closed_untouched():
    closed = _seed(status="решена", priority="critical", email="cl@e.com")
    working = _seed(status="в работе", priority="low", email="wk@e.com")
    normal = _seed(status="новая", priority="normal", email="n@e.com")
    critical = _seed(status="новая", priority="critical", email="cr@e.com")
    q = store.list_queue("priority")
    assert [i["id"] for i in q][:2] == [critical["id"], normal["id"]]
    assert working["id"] in [i["id"] for i in q]
    assert q[-1]["id"] == closed["id"]
    working_pos = [i["id"] for i in q].index(working["id"])
    closed_pos = [i["id"] for i in q].index(closed["id"])
    # «в работе» и «решены» не переставляются по приоритету: working перед closed
    assert working_pos < closed_pos


def test_duplicate_within_24h_attached():
    first = pipeline.process_message("Где мой заказ?", "Иван", "dup@e.com", llm_func=fake_llm)
    second = pipeline.process_message("Где мой заказ? Уже спрашивал!", "Иван", "dup@e.com",
                                      llm_func=fake_llm)
    assert store.count() == 1
    assert second["duplicate"] is True
    assert second["id"] == first["id"]
    t = store.get_by_id(first["id"])
    assert len(t["replies"]) == 1
    assert any("Дубль" in c for c in t["comments"])


def test_duplicate_not_for_resolved():
    first = pipeline.process_message("Где мой заказ?", "Иван", "res@e.com", llm_func=fake_llm)
    store.close_ticket(first["id"], "Оператор", "решение")
    second = pipeline.process_message("Где мой заказ снова?", "Иван", "res@e.com", llm_func=fake_llm)
    assert not second.get("duplicate")
    assert store.count() == 2


def test_polite_denial_for_spam():
    item = pipeline.process_message("Купите криптовалюту, переходите по ссылке!", "Бот", "sp@spam.com",
                                    llm_func=fake_llm)
    assert item["polite_denial"] is True
    assert "не можем его обработать" in item["denial_text"]
    assert store.get_by_id(item["id"])["status"] == "решена"


def test_polite_denial_for_offtopic():
    item = pipeline.process_message("Какая у вас погода сегодня?", "Гость", "o@e.com", llm_func=fake_llm)
    assert item["polite_denial"] is True
    assert item["category"] == "другое"


def test_spam_dup_still_denied():
    for _ in range(2):
        item = pipeline.process_message("Казино дарит бонус!", "Бот", "dup@spam.com", llm_func=fake_llm)
        assert item["polite_denial"] is True
    # спам не дедуплицируется постоянно: каждый спам получает вежливый отказ
    assert store.count() == 2