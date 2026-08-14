"""M6: история клиента — обращения одного клиента в одном месте (включая повторы-дубли)."""
from src.store import list_queue


def _merged_entries(client_email: str) -> list[dict]:
    items = [i for i in list_queue(sort_key="created")
             if (i.get("client_email") or "").strip().lower() == (client_email or "").strip().lower()]
    entries = [dict(i) for i in items]
    for i in items:
        for r in i.get("replies") or []:
            entry = dict(i)
            entry["id"] = i["id"] + ":r"
            entry["created"] = r["at"]
            entry["text"] = r["text"]
            entry["duplicate"] = True
            entries.append(entry)
    return sorted(entries, key=lambda e: e.get("created") or "")


def client_history(client_email: str) -> list:
    return _merged_entries(client_email)


def client_history_by_id(item_id: str, items: list | None = None) -> list:
    items = items if items is not None else list_queue()
    target = next((i for i in items if i["id"] == item_id), None)
    if not target:
        return []
    return client_history(target.get("client_email", ""))