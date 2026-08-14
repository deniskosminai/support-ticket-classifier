"""Наполнение очереди реалистичными демо-данными (вымышленными) для демо заказчику.

Запуск: python scripts/seed_demo.py
Данные остаются в очереди до ручной очистки (python -c "import src.store; src.store.reset_store()").
"""
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import pipeline, store

store.reset_store()


def _seed(text, name, email, cat, prio, *, status="новая", summary=None, next_step=None,
          taken_by=None, taken_hours_ago=None, closed=False, resolution=None,
          comments=None, source="llm", confidence=0.9, created_minutes_ago=60,
          escalated=False, denial=False, channel="форма"):
    item = store._base_item(text, name, email, {"category": cat})
    item["priority"] = prio
    item["status"] = status
    item["source"] = source
    item["channel"] = channel
    item["confidence"] = confidence
    item["needs_review"] = False
    item["created"] = (datetime.now() - timedelta(minutes=created_minutes_ago)).isoformat(timespec="seconds")
    if summary:
        item["summary"] = summary
    if next_step:
        item["next_step"] = next_step
    if taken_by:
        item["taken_by"] = taken_by
        item["taken_at"] = (datetime.now() - timedelta(hours=taken_hours_ago or 2)).isoformat(timespec="seconds")
    if closed:
        item["status"] = "решена"
        item["closed_by"] = taken_by or "Оператор А"
        item["closed_at"] = (datetime.now() - timedelta(minutes=max(1, created_minutes_ago - 30))).isoformat(timespec="seconds")
        item["resolution"] = resolution
    for c in comments or []:
        item["comments"].append(c)
    if escalated:
        item["escalated"] = True
        item["priority"] = "critical"
        item["status"] = "новая"
        item["comments"].append(
            "Эскалация: тикет не был закрыт оператором Оператор А за 6 ч — возвращён в очередь с max приоритетом."
        )
    if denial:
        item["polite_denial"] = True
        item["denial_text"] = pipeline.POLITE_DENIAL
        item["status"] = "решена"
        item["closed_by"] = "system"
        item["closed_at"] = (datetime.now() - timedelta(minutes=20)).isoformat(timespec="seconds")
        item["resolution"] = "Вежливый отказ (спам/офтопик)"
    data = store._load()
    data.append(item)
    store._save(data)
    return item


# Критичная жалоба (новая) — главная сцена карточки с кнопкой «Взять в работу»
_seed("ГДЕ МОЙ ЗАКАЗ?! Уже 5 дней жду, деньги списали, а посылки нет!!!",
      "Иван Петров", "ivan.petrov@mail.ru", "жалоба", "critical",
      summary="Заказ №1048 не доставлен 5 дней, деньги списаны, клиент грозит отзывом",
      next_step="Срочно связаться, проверить статус доставки, объяснить причины",
      confidence=0.95, created_minutes_ago=15, channel="форма")

# Техпроблема high — в работе у оператора
_seed("Сайт падает при оплате: ошибка 500 на странице корзины",
      "Анна Смирнова", "anna.smirnova@yandex.ru", "техпроблема", "high",
      status="в работе", taken_by="Оператор А", taken_hours_ago=2,
      summary="Ошибка 500 при оплате в корзине",
      next_step="Передать в ИТ, проверить лог платежей",
      comments=["[Оператор А 2026-08-14T10:00:00]: Воспроизвели на staging, передали в ИТ."],
      confidence=0.92, created_minutes_ago=180, channel="чат")

# Вопрос normal
_seed("Как оформить возврат товара, купленного по акции?",
      "Петр Волков", "petr.volkov@gmail.com", "вопрос", "normal",
      summary="Клиент спрашивает про возврат товара с акции",
      next_step="Объяснить условия возврата по акции", confidence=0.88,
      created_minutes_ago=45, channel="email")

# Заявка normal
_seed("Хочу обменять куртку на размер больше, доставили маломерит",
      "Мария Козлова", "maria.kozlova@bk.ru", "заявка", "normal",
      summary="Обмен куртки на размер больше",
      next_step="Оформить обмен, согласовать с логистикой", confidence=0.9,
      created_minutes_ago=30, channel="форма")

# Спам — вежливый отказ
_seed("Купите криптовалюту по уникальной ссылке, доход 500% в месяц!!!",
      "Promo Bot", "promo@spamworld.net", "спам", "low",
      summary="Спам-рассылка", next_step="Не отвечать", denial=True,
      confidence=0.98, created_minutes_ago=25, channel="email")

# Закрытый тикет с причиной и комментариями
_seed("Заказ №1045 так и не пришёл, верните деньги!",
      "Ольга Никитина", "olga.nikitina@mail.ru", "жалоба", "critical",
      status="в работе", taken_by="Оператор Б", taken_hours_ago=30, closed=True,
      resolution="Заказ доставлен повторной отправкой, клиент получил трек-номер и подтвердил получение",
      summary="Не пришёл заказ №1045, требовала возврат денег",
      next_step="Связаться с клиентом, повторная доставка",
      comments=["[Оператор Б 2026-08-14T09:00:00]: Клиентка на связи, предложил повторную доставку.",
                "[Оператор Б 2026-08-14T09:40:00]: Отправка оформлена, трек отправлен в SMS."],
      confidence=0.95, created_minutes_ago=2100, channel="форма")

# Родительский тикет с привязанным дублем (цепочка повторов)
parent = _seed("Заказ №1047 задерживается, обещали вчера!",
               "Сергей Лебедев", "sergey.lebedev@inbox.ru", "жалоба", "critical",
               summary="Задержка доставки заказа №1047",
               next_step="Проверить статус, ответить клиенту",
               confidence=0.93, created_minutes_ago=90, channel="форма")
store.attach_reply(parent["id"], "Ну и где заказ?? Третий день молчания!")
store.attach_reply(parent["id"], "Ещё раз напоминаю, ответьте мне наконец")

# Эскалированный тикет (SLA)
_seed("Не могу войти в личный кабинет, сброс пароля не приходит на почту",
      "Елена Морозова", "elena.morozova@mail.ru", "техпроблема", "high",
      escalated=True,
      summary="Не входит в ЛК, письма сброса не приходят",
      next_step="Проверить доставку почты, сбросить пароль вручную",
      confidence=0.85, created_minutes_ago=500, channel="email")

# Клиент с историей из двух обращений (закрытое + новое)
_seed("Уточните, пожалуйста, сроки доставки в Краснодар",
      "Дмитрий Соколов", "dmitry.sokolov@mail.ru", "вопрос", "normal",
      status="в работе", taken_by="Оператор А", taken_hours_ago=50, closed=True,
      resolution="Сообщили сроки доставки 2–4 дня, клиент поблагодарил",
      summary="Уточнение сроков доставки",
      next_step="Ответить клиенту",
      confidence=0.9, created_minutes_ago=3100, channel="email")
_seed("Доставка так и не пришла, прошло 4 дня!",
      "Дмитрий Соколов", "dmitry.sokolov@mail.ru", "жалоба", "critical",
      summary="Обещанные сроки доставки нарушены",
      next_step="Проверить статус отправления, принести извинения",
      confidence=0.94, created_minutes_ago=120, channel="форма")

# Ещё пара типовых обращений
_seed("Есть ли скидки для постоянных клиентов?",
      "Ирина Федорова", "irina.fedorova@mail.ru", "вопрос", "normal",
      summary="Вопрос о программе лояльности",
      next_step="Рассказать о бонусах", confidence=0.87, created_minutes_ago=55,
      channel="чат")

_seed("Оформите, пожалуйста, повторную доставку заказа №1039",
      "Николай Орлов", "nikolay.orlov@gmail.com", "заявка", "normal",
      summary="Повторная доставка заказа №1039",
      next_step="Согласовать с логистикой повторную отправку",
      confidence=0.9, created_minutes_ago=40, channel="email")

# Заявка в работе
_seed("Верну ноутбук в течение 14 дней, как оформить?",
      "Татьяна Романова", "tatyana.romanova@yandex.ru", "заявка", "normal",
      status="в работе", taken_by="Оператор Б", taken_hours_ago=3,
      summary="Возврат ноутбука по закону о дистанционной торговле",
      next_step="Оформить заявку на возврат",
      comments=["[Оператор Б 2026-08-14T11:00:00]: Запросила документы на возврат."],
      confidence=0.91, created_minutes_ago=200, channel="форма")

# Оператор В: заявка в работе + закрытый тикет (сцена «команда операторов»)
_seed("Смените, пожалуйста, адрес доставки заказа №1032 на офис",
      "Виктор Логинов", "viktor.loginov@inbox.ru", "заявка", "normal",
      status="в работе", taken_by="Оператор В", taken_hours_ago=1,
      summary="Смена адреса доставки заказа №1032",
      next_step="Обновить адрес в заказе, уведомить логистику",
      comments=["[Оператор В 2026-08-14T12:30:00]: Адрес обновлён, подтверждение отправлено клиенту."],
      confidence=0.88, created_minutes_ago=150, channel="чат")

_seed("Не пришло письмо с кодом подтверждения при регистрации",
      "Галина Панова", "galina.panova@mail.ru", "техпроблема", "normal",
      status="в работе", taken_by="Оператор В", taken_hours_ago=20, closed=True,
      resolution="Письмо уходило в спам, переслали код повторно, клиент вошёл в аккаунт",
      summary="Код подтверждения не доходит при регистрации",
      next_step="Проверить доставку почты, выслать код повторно",
      comments=["[Оператор В 2026-08-14T10:45:00]: Нашли письмо в спаме, переслали код."],
      confidence=0.93, created_minutes_ago=1300, channel="email")

print(f"Демо-данные готовы: {store.count()} тикетов в очереди.")
