"""M3: LLM-клиент Gemini (JSON-режим, таймауты, повтор).

Обращается к API только с маскированным текстом. При отсутствии ключа
или ошибке — поднимает исключение (оркестратор M4 переключит на правила).
"""
import json
import re
import time
from typing import Optional

from src.config import API_KEY, CATEGORIES, LLM_MODEL, LLM_TIMEOUT_SEC, PRIORITIES
from src.prompts import SYSTEM_PROMPT

_CACHE: dict = {}

RATE_LIMIT_DELAY_SEC = 60.0


def _generation_config() -> dict:
    return {
        "response_mime_type": "application/json",
        "response_schema": {
            "type": "object",
            "properties": {
                "category": {"type": "string", "enum": CATEGORIES},
                "priority": {"type": "string", "enum": PRIORITIES},
                "summary": {"type": "string"},
                "next_step": {"type": "string"},
                "confidence": {"type": "number"},
            },
            "required": ["category", "priority", "summary", "next_step", "confidence"],
        },
        "temperature": 0.2,
    }


class LLMError(Exception):
    pass


def _client():
    if "client" not in _CACHE:
        if not API_KEY:
            raise LLMError("GEMINI_API_KEY не задан (см. .env)")
        try:
            import google.generativeai as genai
        except ImportError as e:
            raise LLMError(f"google-generativeai не установлен: {e}")
        genai.configure(api_key=API_KEY)
        _CACHE["client"] = genai
    return _CACHE["client"]


def _extract_json(raw: str) -> dict:
    raw = raw.strip()
    raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.MULTILINE).strip()
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("JSON не найден в ответе LLM")
    return json.loads(raw[start:end + 1])


def classify_with_llm(text: str) -> dict:
    """Запрос классификации. text — уже маскированный текст."""
    genai = _client()
    model = genai.GenerativeModel(LLM_MODEL)
    try:
        resp = model.generate_content(
            SYSTEM_PROMPT + "\n\nОбращение:\n" + text,
            generation_config=_generation_config(),
            request_options={"timeout": LLM_TIMEOUT_SEC},
        )
    except Exception as e:
        msg = str(e)
        if "429" in msg or "quota" in msg.lower() or "rate" in msg.lower():
            time.sleep(RATE_LIMIT_DELAY_SEC)
        raise LLMError(f"Gemini API error: {msg}") from e

    if not resp or not getattr(resp, "text", None):
        raise LLMError("Пустой ответ Gemini")
    data = _extract_json(resp.text)
    for field in ("category", "priority", "summary", "next_step", "confidence"):
        if field not in data:
            raise ValueError(f"Поле {field} отсутствует в ответе LLM")
    return {
        "category": str(data["category"]).lower(),
        "priority": str(data["priority"]).lower(),
        "summary": str(data["summary"])[:300],
        "next_step": str(data["next_step"])[:300],
        "confidence": float(data.get("confidence")),
        "source": "llm",
    }