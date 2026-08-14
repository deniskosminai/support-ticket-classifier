"""Склейка полного потока: вход → маскировка → классификация → очередь.

Режимы обработки (требования владельца):
- дедуп: повторное обращение того же клиента в окне 24 ч → привязка replies,
  новая запись не создаётся (кроме спама);
- вежливый отказ: спам / явный офтопик → тикет сразу «решена» с denial_text
  (клиенту показывается вежливый отказ);
- эскалация SLA: тикеты «в работе» дольше 6 ч возвращаются в очередь
  с приоритетом critical (проверяется при каждом обращении к потоку).
"""
from src import analytics, orchestrator, store
from src.rules import OFFTOPIC_MARKERS

POLITE_DENIAL = (
    "Здравствуйте! Спасибо за обращение. К сожалению, ваш вопрос не относится "
    "к направлению поддержки интернет-магазина, поэтому мы не можем его обработать. "
    "С уважением, служба поддержки."
)


def _is_offtopic(category: str, text: str) -> bool:
    return category == "спам" or (category == "другое" and any(m in text.lower() for m in OFFTOPIC_MARKERS))


def process_message(text: str, client_name: str = "", client_email: str = "",
                    llm_func=None, dup_hours: int = store.DEFAULT_DUP_HOURS,
                    channel: str | None = None) -> dict:
    """Обрабатывает одно обращение. Возвращает карточку тикета (новый или дубль)."""
    store.check_sla()

    classification = None
    try:
        classification = orchestrator.classify_message(text, llm_func=llm_func)
    except Exception:
        classification = {
            "category": "другое", "priority": "normal", "summary": text[:120],
            "next_step": "Обработать вручную", "needs_review": True, "confidence": 0.2,
            "source": "rules",
        }

    if _is_offtopic(classification["category"], text):
        dup = store.find_recent_duplicate(client_email, dup_hours=dup_hours)
        if dup:
            store.attach_reply(dup["id"], text)
            result = dict(dup)
            result["duplicate"] = True
            result["polite_denial"] = True
            result["denial_text"] = POLITE_DENIAL
            return result
        item = store.add_message(text, client_name, client_email, classification, channel=channel)
        store.update_classification(item["id"], classification)
        store.close_ticket(item["id"], "system", "Вежливый отказ (спам/офтопик)")
        fields = {"polite_denial": True, "denial_text": POLITE_DENIAL}
        merged = dict(store.get_by_id(item["id"]))
        merged.update(fields)
        return merged

    dup = store.find_recent_duplicate(client_email, dup_hours=dup_hours)
    if dup is not None:
        store.attach_reply(dup["id"], text)
        result = dict(dup)
        result["duplicate"] = True
        return result

    placeholder = {
        "category": None, "priority": "normal", "summary": None, "next_step": None,
        "needs_review": True, "confidence": 0.0, "source": "pending",
    }
    item = store.add_message(text, client_name, client_email, placeholder, channel=channel)
    store.update_classification(item["id"], classification)
    merged = dict(item)
    merged.update({k: v for k, v in classification.items() if k not in ("_outcome", "timestamp")})
    return merged


def process_batch(rows: list[tuple[str, str, str]], llm_func=None, pause_sec: float = 0.0) -> dict:
    """Пакетная обработка CSV: rows = [(text, name, email), ...]. Возвращает сводку."""
    import time

    results = []
    for text, name, email in rows:
        results.append(process_message(text, name, email, llm_func=llm_func, channel="csv"))
        if pause_sec:
            time.sleep(pause_sec)
    return {
        "processed": len(results),
        "attached": sum(1 for r in results if r.get("duplicate")),
        "coverage": analytics.coverage_check(len(results),
                                             sum(1 for r in results if r.get("duplicate"))),
        "summary": analytics.summary(),
    }