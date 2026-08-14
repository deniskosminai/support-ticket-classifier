"""M7: аналитика — сводка, полнота (K4), KPI-индикаторы дашборда руководителя."""
from collections import Counter
from datetime import datetime

from src.store import count, list_queue


def summary() -> dict:
    items = list_queue()
    cats = Counter(i.get("category") or "—" for i in items)
    prs = Counter(i.get("priority") or "—" for i in items)
    reviews = sum(1 for i in items if i.get("needs_review"))
    by_source = Counter(i.get("source") or "—" for i in items)
    by_channel = Counter(i.get("channel") or "—" for i in items)
    return {
        "total": len(items),
        "by_category": dict(cats),
        "by_priority": dict(prs),
        "needs_review_count": reviews,
        "needs_review_pct": round(100 * reviews / len(items), 1) if items else 0.0,
        "by_source": dict(by_source),
        "by_channel": dict(by_channel),
    }


def coverage_check(input_count: int, attached: int = 0) -> dict:
    """K4: полнота очереди — каждая входящая запись учтена (тикет или привязка дубля)."""
    stored = count()
    accounted = stored + attached
    return {
        "input": input_count,
        "stored": stored,
        "attached": attached,
        "lost": max(0, input_count - accounted),
        "coverage_pct": round(100 * accounted / input_count, 2) if input_count else 100.0,
    }


def dashboard() -> dict:
    """Сводка для дашборда руководителя: статусы, SLA, операторы, динамика."""
    items = list_queue()
    statuses = Counter(i.get("status") or "—" for i in items)
    escalations = sum(1 for i in items if i.get("escalated"))
    denials = sum(1 for i in items if i.get("polite_denial"))
    duplicates = sum(1 for i in items if i.get("replies"))
    needs_review = sum(1 for i in items if i.get("needs_review"))

    by_operator = Counter()
    for i in items:
        if i.get("taken_by"):
            by_operator[i["taken_by"]] += 1
            if i.get("status") == "решена":
                by_operator[i["taken_by"] + " (закрыто)"] += 1

    close_times = []
    for i in items:
        if i.get("closed_at") and i.get("created"):
            try:
                delta = datetime.fromisoformat(i["closed_at"]) - datetime.fromisoformat(i["created"])
                close_times.append(delta.total_seconds() / 3600.0)
            except (TypeError, ValueError):
                continue
    avg_close_h = round(sum(close_times) / len(close_times), 2) if close_times else None

    created_days = Counter(i["created"][:10] for i in items)
    return {
        "total": len(items),
        "by_status": dict(statuses),
        "escalations": escalations,
        "denials": denials,
        "duplicates": duplicates,
        "needs_review_count": needs_review,
        "needs_review_pct": round(100 * needs_review / len(items), 1) if items else 0.0,
        "by_operator": dict(by_operator),
        "avg_close_time_hours": avg_close_h,
        "by_day": dict(sorted(created_days.items())),
        "by_source": dict(Counter(i.get("source") or "—" for i in items)),
        "by_channel": dict(Counter(i.get("channel") or "—" for i in items)),
    }