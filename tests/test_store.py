"""Unit-тесты M5: очередь/хранилище, статусы, сортировка; M7 аналитика."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import src.store as store  # noqa: E402
from src import analytics  # noqa: E402


@pytest.fixture(autouse=True)
def clean_store(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "STORE_FILE", tmp_path / "store.json")
    store.reset_store()
    yield
    store.reset_store()


def _item(priority="normal", created="2026-08-14T10:00:00", status="новая", category="вопрос"):
    return {
        "id": f"id-{created}-{priority}", "created": created, "status": status,
        "category": category, "priority": priority, "needs_review": False,
        "source": "rules", "confidence": 0.9,
        "text": "text", "client_name": "Иван", "client_email": "i@e.com",
        "summary": "s", "next_step": "n",
    }


def test_add_and_count():
    item = store.add_message("test", "Иван", "i@e.com", {"category": "вопрос", "priority": "normal",
                                                          "needs_review": False, "confidence": 0.9, "source": "llm"})
    assert store.count() == 1
    assert item["status"] == "новая"


def test_sort_by_priority():
    critical = _item(priority="critical", created="2026-08-14T12:00:00")
    normal = _item(priority="normal", created="2026-08-14T08:00:00")
    high = _item(priority="high", created="2026-08-14T09:00:00")
    store._save([normal, high, critical])
    q = store.list_queue("priority")
    assert [i["priority"] for i in q] == ["critical", "high", "normal"]


def test_update_status_and_resort():
    store._save([_item(status="новая"), _item(status="в работе", created="2026-08-14T11:00:00")])
    target = store.list_queue()[0]
    assert store.update_status(target["id"], "решена")
    assert store.get_by_id(target["id"])["status"] == "решена"


def test_invalid_status_rejected():
    with pytest.raises(ValueError):
        store.update_status("x", "непонятно")


def test_analytics_summary_and_coverage():
    store._save([_item(priority="critical", category="жалоба", status="новая"),
                 _item(priority="normal", category="вопрос", status="новая")])
    s = analytics.summary()
    assert s["total"] == 2
    assert s["by_category"]["жалоба"] == 1
    cov = analytics.coverage_check(input_count=2)
    assert cov["coverage_pct"] == 100.0
    assert cov["lost"] == 0