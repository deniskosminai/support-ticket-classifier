"""Unit-тесты M2: rule-based классификатор."""
from src.rules import classify_rules


def test_question():
    r = classify_rules("Подскажите, когда будет доставка?")
    assert r["category"] == "вопрос"
    assert r["priority"] == "normal"


def test_complaint_critical():
    r = classify_rules("ГДЕ МОЙ ЗАКАЗ!!! Жду неделю!!! Если завтра не привезёте, напишу негативный отзыв!!!")
    assert r["category"] == "жалоба"
    assert r["priority"] == "critical"


def test_complaint_high():
    r = classify_rules("Заказ пришёл повреждён, коробка мятая, товар треснут.")
    assert r["category"] == "жалоба"
    assert r["priority"] == "high"


def test_spam_low():
    r = classify_rules("Купите криптовалюту со скидкой 50%! Переходите по ссылке!")
    assert r["category"] == "спам"
    assert r["priority"] == "low"


def test_offtopic():
    r = classify_rules("Какая у вас погода сегодня?")
    assert r["category"] == "другое"
    assert r["priority"] == "low"


def test_order_application():
    r = classify_rules("Хочу оформить заказ на 3 штуки товара Y")
    assert r["category"] == "заявка"


def test_next_step_present():
    r = classify_rules("Не могу войти в личный кабинет")
    assert r["category"] == "техпроблема"
    assert r["next_step"]


def test_deterministic():
    t = "Жалоба на доставку"
    assert classify_rules(t) == classify_rules(t)