"""Unit-тесты M1: PII-маскировка."""
from src.mask import contains_pii, mask_pii


def test_mask_email():
    assert mask_pii("Пишите на ivan@example.com") == "Пишите на [EMAIL]"


def test_mask_order_number():
    assert "12345" not in mask_pii("Где мой заказ №12345?")
    assert mask_pii("Где мой заказ №12345?") == "Где мой [N]?"
    assert "67890" not in mask_pii("Заказ №67890 пришёл битым")


def test_mask_phone():
    assert mask_pii("Позвоните +7 999 123-45-67") == "Позвоните [TEL]"


def test_mask_name():
    assert mask_pii("Иван Петров просит помочь") == "[ФИО] просит помочь"


def test_no_pii_unchanged():
    t = "Подскажите, есть ли в наличии модель X?"
    assert mask_pii(t) == t


def test_full_pii_removed():
    t = "Иван Петров, email ivan@example.com, заказ №12345, тел. 8 900 111 22 33"
    m = mask_pii(t)
    assert not contains_pii(m)
    assert "[EMAIL]" in m and "[N]" in m and "[TEL]" in m


def test_contains_pii_detects():
    assert contains_pii("ivan@example.com")
    assert not contains_pii("обычный текст вопрос")