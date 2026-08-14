"""M4: оркестратор. LLM-контур с fallback на правила (7.3), лог без PII.

Алгоритм:
1. Маскировка текста (M1).
2. Попытка LLM (M3): до LLM_RETRIES повторений при ошибке/невалидном JSON.
3. Валидация схемы: категория/приоритет из списков; вне списка — исправление
   ("другое"/"normal") + needs_review.
4. Confidence < порога → needs_review=true.
5. Иначе → rule-based (M2), source=rules.
6. Запись инцидента и статистики в лог (без PII).
"""
import logging
import time
from datetime import datetime

from src import mask as mask_mod
from src import rules as rules_mod
from src.config import CATEGORIES, DEFAULT_CONFIDENCE_THRESHOLD, LLM_RETRIES, PRIORITIES, LOG_FILE

logger = logging.getLogger("upd_classifier")
if not logger.handlers:
    logger.setLevel(logging.INFO)
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    fh = logging.FileHandler(LOG_FILE, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s | %(message)s"))
    logger.addHandler(fh)


def _normalize(result: dict) -> dict:
    if result["category"] not in CATEGORIES or result["priority"] not in PRIORITIES:
        result["needs_review"] = True
    result["category"] = result["category"] if result["category"] in CATEGORIES else "другое"
    result["priority"] = result["priority"] if result["priority"] in PRIORITIES else "normal"
    return result


def classify_message(text: str, llm_func=None) -> dict:
    """Полный контур классификации одного обращения. llm_func — injectable (тесты)."""
    start = time.monotonic()
    masked = mask_mod.mask_pii(text)
    now = datetime.now().isoformat(timespec="seconds")
    outcome = {"source": "llm", "error": None, "status": "ok", "duration_ms": 0}

    if llm_func is None:
        from src.llm_client import classify_with_llm
        llm_func = classify_with_llm

    result = None
    for attempt in range(LLM_RETRIES + 1):
        try:
            raw = llm_func(masked)
            result = _normalize(raw)
            result["source"] = "llm"
            result.setdefault("needs_review", False)
            break
        except Exception as e:
            outcome["error"] = f"{type(e).__name__}"
            if attempt == LLM_RETRIES:
                result = None
            else:
                time.sleep(0.5)

    if result is None:
        result = rules_mod.classify_rules(text)
        result["source"] = "rules"
        result["needs_review"] = False
        outcome["status"] = "fallback"
    else:
        if result["priority"] != "low" and result["category"] in ("спам",):
            result["priority"] = "low"
        if result["confidence"] < DEFAULT_CONFIDENCE_THRESHOLD:
            result["needs_review"] = True
        else:
            result.setdefault("needs_review", False)

        # Контроль критичных приоритетов (K2):
        # 1) жалоба + слабый приоритет → не ниже high
        if result["category"] == "жалоба" and result["priority"] == "low":
            result["priority"] = "high"
            result["needs_review"] = True
        # 2) техпроблема, блокирующая доступ/оплату → high (правила поверх LLM)
        if result["category"] == "техпроблема" and result["priority"] in ("normal", "low"):
            from src.rules import BLOCK_ACCESS_MARKERS
            if any(m in text.lower() for m in BLOCK_ACCESS_MARKERS):
                result["priority"] = "high"
        # 3) явные тех-блокеры, ошибочно отнесённые LLM к категории «вопрос» → техпроблема/high
        if result["category"] == "вопрос" and result["priority"] in ("normal", "low"):
            from src.rules import TECH_BLOCKER_MARKERS
            if any(m in text.lower() for m in TECH_BLOCKER_MARKERS):
                result["category"] = "техпроблема"
                result["priority"] = "high"
                result["needs_review"] = True

    duration_ms = int((time.monotonic() - start) * 1000)
    outcome["duration_ms"] = duration_ms

    logger.info(
        "%s | category=%s | priority=%s | source=%s | status=%s | confidence=%.2f | duration_ms=%d",
        now, result["category"], result["priority"], result["source"],
        outcome["status"], result["confidence"], duration_ms,
    )
    result["_outcome"] = outcome
    result["timestamp"] = now
    return result