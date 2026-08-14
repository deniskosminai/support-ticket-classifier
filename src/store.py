"""M5: очередь/хранилище (JSON-файл). Статусы, сортировка, эскалация, дубли.

Полнота очереди (K4): запись создаётся ДО классификации — обращение не теряется.

Операторский цикл (требования владельца):
- взятие в работу: taken_by / taken_at;
- закрытие: closed_by / closed_at / resolution;
- эскалация SLA (6 ч, параметр sla_hours): «в работе» дольше срока →
  возврат в очередь с приоритетом critical и комментарием;
- ранжирование: активные тикеты сортируются по приоритету, «в работе» и
  «решены» не переставляются;
- дубли в окне 24 ч: привязка replies к существующему тикету (duplicate_of).
"""
import json
import threading
from datetime import datetime, timedelta
from pathlib import Path

from src.config import PRIORITY_ORDER, STATUSES, STORE_FILE

_lock = threading.Lock()

DEFAULT_SLA_HOURS = 6
DEFAULT_DUP_HOURS = 24


def _seq_file() -> Path:
    return STORE_FILE.with_name("seq.txt")


def _next_ticket_number() -> int:
    """Сквозной счётчик тикетов (data/seq.txt) для человекочитаемых ID вида T-1048."""
    seq = _seq_file()
    with _lock:
        current = 0
        if seq.exists():
            try:
                current = int(seq.read_text(encoding="utf-8").strip() or "0")
            except ValueError:
                current = 0
        current += 1
        seq.parent.mkdir(parents=True, exist_ok=True)
        seq.write_text(str(current), encoding="utf-8")
        return current


def next_ticket_id() -> str:
    return f"T-{_next_ticket_number()}"


def _load() -> list:
    if STORE_FILE.exists():
        return json.loads(STORE_FILE.read_text(encoding="utf-8"))
    return []


def _save(data: list):
    STORE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STORE_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _base_item(text: str, client_name: str, client_email: str, classification: dict) -> dict:
    return {
        "id": next_ticket_id(),
        "created": _now(),
        "status": "новая",
        "text": text,
        "client_name": client_name,
        "client_email": client_email,
        "category": classification.get("category"),
        "priority": classification.get("priority", "normal"),
        "summary": classification.get("summary"),
        "next_step": classification.get("next_step"),
        "needs_review": classification.get("needs_review", False),
        "confidence": round(classification.get("confidence", 0.0), 2),
        "source": classification.get("source", "rules"),
        "channel": None,
        "taken_by": None,
        "taken_at": None,
        "closed_by": None,
        "closed_at": None,
        "resolution": None,
        "comments": [],
        "replies": [],
        "duplicate_of": None,
        "polite_denial": False,
        "denial_text": None,
        "escalated": False,
    }


def add_message(text: str, client_name: str, client_email: str, classification: dict,
                channel: str | None = None) -> dict:
    """Создаёт запись в очереди; запись существует даже при сбое классификации."""
    item = _base_item(text, client_name, client_email, classification)
    item["channel"] = channel
    with _lock:
        data = _load()
        data.append(item)
        _save(data)
    return item


def find_recent_duplicate(client_email: str, dup_hours: int = DEFAULT_DUP_HOURS) -> dict | None:
    """Ищет активный (не решённый) тикет того же клиента в окне dup_hours."""
    if not client_email:
        return None
    email = client_email.strip().lower()
    cutoff = (datetime.now() - timedelta(hours=dup_hours)).isoformat()
    for item in _load():
        if not (item.get("client_email") or "").strip().lower() == email:
            continue
        if item["created"] < cutoff:
            continue
        if item.get("status") == "решена":
            continue
        if item.get("polite_denial"):
            continue
        return item
    return None


def attach_reply(item_id: str, reply_text: str) -> bool:
    """Привязка повторного обращения к существующему тикету (дедуп 24 ч)."""
    with _lock:
        data = _load()
        for item in data:
            if item["id"] == item_id:
                item["replies"].append({"text": reply_text, "at": _now()})
                item.setdefault("comments", []).append(
                    f"Дубль: повторное обращение клиента привязано к тикету {item_id} ({_now()})."
                )
                _save(data)
                return True
    return False


def list_queue(sort_key: str = "priority") -> list:
    """Ранжирование очереди: активные по приоритету; «в работе» и «решены» не переставляются."""
    data = _load()
    if sort_key == "priority":
        active = [i for i in data if i["status"] == "новая"]
        working = [i for i in data if i["status"] == "в работе"]
        closed = [i for i in data if i["status"] == "решена"]
        active.sort(key=lambda x: (PRIORITY_ORDER.get(x["priority"], 9), x["created"]))
        return active + working + closed
    if sort_key == "created":
        data.sort(key=lambda x: x["created"])
    elif sort_key == "status":
        data.sort(key=lambda x: (STATUSES.index(x["status"]) if x["status"] in STATUSES else 9, x["created"]))
    return data


def update_status(item_id: str, status: str) -> bool:
    if status not in STATUSES:
        raise ValueError(f"Недопустимый статус: {status}")
    with _lock:
        data = _load()
        for item in data:
            if item["id"] == item_id:
                item["status"] = status
                _save(data)
                return True
    return False


def take_ticket(item_id: str, operator: str) -> bool:
    """Оператор берёт тикет в работу: фиксируются кем и когда."""
    if not operator or not operator.strip():
        raise ValueError("Укажите имя оператора")
    with _lock:
        data = _load()
        for item in data:
            if item["id"] == item_id:
                item["taken_by"] = operator.strip()
                item["taken_at"] = _now()
                item["status"] = "в работе"
                _save(data)
                return True
    return False


def close_ticket(item_id: str, operator: str, resolution: str = "") -> bool:
    """Закрытие тикета с пометками (кто, когда, решение)."""
    with _lock:
        data = _load()
        for item in data:
            if item["id"] == item_id:
                item["closed_by"] = operator.strip()
                item["closed_at"] = _now()
                item["resolution"] = resolution.strip()
                item["status"] = "решена"
                _save(data)
                return True
    return False


def check_sla(now: datetime | None = None, sla_hours: int = DEFAULT_SLA_HOURS) -> list:
    """Эскалация: тикеты «в работе» дольше sla_hours возвращаются в очередь
    с приоритетом critical и комментарием. Возвращает список эскалированных."""
    now = now or datetime.now()
    cutoff = now - timedelta(hours=sla_hours)
    escalated = []
    with _lock:
        data = _load()
        changed = False
        for item in data:
            if item.get("status") != "в работе" or not item.get("taken_at"):
                continue
            try:
                taken = datetime.fromisoformat(item["taken_at"])
            except (TypeError, ValueError):
                continue
            if taken < cutoff:
                item["status"] = "новая"
                item["priority"] = "critical"
                item["escalated"] = True
                item.setdefault("comments", []).append(
                    f"Эскалация: тикет не был закрыт оператором "
                    f"{item.get('taken_by') or '—'} за {sla_hours} ч — возвращён в очередь с max приоритетом."
                )
                escalated.append(item)
                changed = True
        if changed:
            _save(data)
    return escalated


def update_classification(item_id: str, classification: dict) -> bool:
    """Записывает результат классификации в сохранённую запись (K4: запись до классификации)."""
    fields = ("category", "priority", "summary", "next_step", "needs_review", "confidence", "source")
    with _lock:
        data = _load()
        for item in data:
            if item["id"] == item_id:
                for f in fields:
                    if f in classification:
                        item[f] = classification[f]
                _save(data)
                return True
    return False


def get_by_id(item_id: str):
    for item in _load():
        if item["id"] == item_id:
            return item
    return None


def count() -> int:
    return len(_load())


def reset_store():
    with _lock:
        if STORE_FILE.exists():
            STORE_FILE.unlink()
        seq = _seq_file()
        if seq.exists():
            seq.unlink()
    return 0