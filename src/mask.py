"""M1: PII-маскировка текста перед отправкой в LLM.

Порядок: заказ → телефон → email → имя. Маскируется всё до LLM;
исходный текст хранится только локально в очереди.
"""
import re

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+", re.IGNORECASE)
ORDER_RE = re.compile(r"(?:заказ\s*(?:№|номер|#)\s*|заказ\s+)?(?:№|#)\s*\d{3,8}", re.IGNORECASE)
PHONE_RE = re.compile(r"(?:\+7|8)\s?[\d(][\d\s()\-]{9,14}\d")
NAME_RE = re.compile(r"([А-ЯЁ][а-яё]+(?:\s+[А-ЯЁ][а-яё]+){1,2})")


def mask_orders(text: str) -> str:
    return ORDER_RE.sub("[N]", text)


def mask_phones(text: str) -> str:
    return PHONE_RE.sub("[TEL]", text)


def mask_emails(text: str) -> str:
    return EMAIL_RE.sub("[EMAIL]", text)


def mask_names(text: str) -> str:
    def repl(m: re.Match):
        chunk = m.group(1)
        if any(w in chunk for w in ("Заказ", "№", "Магазин", "Интернет")):
            return chunk
        return "[ФИО]"
    return NAME_RE.sub(repl, text)


def mask_pii(text: str) -> str:
    """Маскирует все типы PII в порядке, исключающем потерю якорей."""
    t = mask_orders(text)
    t = mask_phones(t)
    t = mask_emails(t)
    t = mask_names(t)
    return t


def contains_pii(text: str) -> bool:
    """Проверка: остались ли PII-паттерны (для PII-аудита)."""
    found = bool(EMAIL_RE.search(text) or ORDER_RE.search(text) or PHONE_RE.search(text))
    found = found or bool(NAME_RE.search(text))
    return found