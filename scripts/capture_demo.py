"""Автоматическая съёмка демо-скриншотов для заказчика (Playwright + Streamlit).

Запуск: python scripts/capture_demo.py [--port 8602]
Требует: запущенного streamlit run app.py (или скрипт запустит его сам).
Результат: docs/demo/screenshots/01…09.png
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import TimeoutError as PWTimeout, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "docs" / "demo" / "screenshots"
PORT = 8602
BASE = f"http://localhost:{PORT}"

ROLE_CLIENT = "Клиент — подать обращение"
ROLE_OPERATOR = "Оператор — очередь"
ROLE_MANAGER = "Руководитель — дашборд"
ROLE_ADMIN = "Админ — пакетная загрузка"

STEPS = [
    ("01_client_form.png", "Клиент: форма подачи обращения"),
    ("02_client_accepted.png", "Клиент: обращение принято (классификация ИИ)"),
    ("03_client_polite_denial.png", "Клиент: вежливый отказ на спам"),
    ("04_operator_queue.png", "Оператор: очередь с подсветкой критичности и статусов"),
    ("05_operator_card.png", "Оператор: карточка тикета"),
    ("06_operator_duplicates.png", "Оператор: цепочка дублей и история клиента"),
    ("07_operator_escalated.png", "Оператор: эскалация по SLA"),
    ("08_manager_dashboard.png", "Руководитель: дашборд аналитики"),
    ("09_admin_upload.png", "Админ: пакетная загрузка CSV"),
]


def _pick_role(page, role: str):
    page.get_by_text(role, exact=True).first.click()
    page.wait_for_timeout(2500)


def _shot(page, name: str):
    """Скриншот всей страницы: расширяем viewport под реальную высоту контейнера stMain
    (Streamlit скроллит внутренний контейнер, поэтому full_page для body не работает)."""
    sh = page.locator('[data-testid="stMain"]').evaluate("el => el.scrollHeight")
    height = max(900, sh + 20)
    page.set_viewport_size({"width": 1600, "height": height})
    page.wait_for_timeout(900)
    page.screenshot(path=str(SHOTS / name))
    page.set_viewport_size({"width": 1600, "height": 900})
    page.wait_for_timeout(500)
    print(f"  [{name}] сохранён (высота {height}px)")


def _type_label(page, label: str, value: str):
    box = page.get_by_label(label)
    box.fill(value)


def _select_ticket(page, needle: str):
    """Выбор тикета в selectbox 'Выберите тикет' (React Aria: ввод фильтрует, Enter выбирает)."""
    inp = page.locator('input[aria-label="Выберите тикет"]')
    inp.click()
    page.wait_for_timeout(400)
    page.keyboard.press("Control+A")
    page.keyboard.type(needle, delay=30)
    page.locator('[role="listbox"] [role="option"]').first.wait_for(timeout=10000)
    page.wait_for_timeout(600)
    page.keyboard.press("Enter")
    page.wait_for_timeout(2200)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--run-app", action="store_true", help="запустить streamlit самому")
    ap.add_argument("--seed", action="store_true", help="пересоздать демо-данные (seed_demo.py)")
    args = ap.parse_args()
    port = args.port
    base = f"http://localhost:{port}"

    if args.seed:
        subprocess.run([sys.executable, "scripts/seed_demo.py"], cwd=str(ROOT), check=True)

    server = None
    if args.run_app:
        server = subprocess.Popen(
            [sys.executable, "-m", "streamlit", "run", "app.py",
             "--server.headless=true", f"--server.port={port}",
             "--browser.gatherUsageStats=false"],
            cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        for _ in range(120):
            try:
                import urllib.request
                if urllib.request.urlopen(f"{base}/_stcore/health", timeout=2).status == 200:
                    break
            except Exception:
                time.sleep(0.5)

    SHOTS.mkdir(parents=True, exist_ok=True)

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1600, "height": 900},
                                    device_scale_factor=2)
            page.goto(base, wait_until="domcontentloaded")
            page.wait_for_selector('h1:has-text("Классификатор")', timeout=30000)
            page.wait_for_timeout(2000)

            # 01 — форма клиента
            _pick_role(page, ROLE_CLIENT)
            _type_label(page, "Ваше обращение", "ГДЕ МОЙ ЗАКАЗ?! Уже неделю жду, деньги списали!!!")
            _type_label(page, "Ваше имя", "Алексей Громов")
            _type_label(page, "Ваш email", "alexey.gromov@mail.ru")
            page.wait_for_timeout(500)
            _shot(page, "01_client_form.png")

            # 02 — принятие
            page.get_by_role("button", name="Отправить").click()
            page.get_by_text("Обращение принято").wait_for(timeout=30000)
            page.wait_for_timeout(1500)
            _shot(page, "02_client_accepted.png")

            # 03 — вежливый отказ
            _type_label(page, "Ваше обращение", "Заработай миллион на крипте, переходи по ссылке!!!")
            _type_label(page, "Ваше имя", "Бот")
            _type_label(page, "Ваш email", "bot@spammail.net")
            page.get_by_role("button", name="Отправить").click()
            page.get_by_text("Наш ответ").wait_for(timeout=30000)
            page.wait_for_timeout(1500)
            _shot(page, "03_client_polite_denial.png")

            # 04 — очередь оператора
            _pick_role(page, ROLE_OPERATOR)
            page.locator('[data-testid="stDataFrame"]').wait_for(timeout=30000)
            page.wait_for_timeout(2500)
            _shot(page, "04_operator_queue.png")

            # 05 — карточка критичной жалобы (selectbox, не клик по строке)
            _select_ticket(page, "Заказ №1048 не доставлен")
            page.get_by_role("button", name="Взять в работу").wait_for(timeout=15000)
            page.wait_for_timeout(1500)
            _shot(page, "05_operator_card.png")

            # 06 — цепочка дублей и история клиента
            _select_ticket(page, "Задержка доставки заказа №1047")
            page.get_by_text("Привязанные повторные обращения (дубли)").wait_for(timeout=15000)
            page.wait_for_timeout(1500)
            _shot(page, "06_operator_duplicates.png")

            # 07 — эскалация
            _select_ticket(page, "Не входит в ЛК")
            page.get_by_text("Этот тикет эскалирован").wait_for(timeout=15000)
            page.wait_for_timeout(1500)
            _shot(page, "07_operator_escalated.png")

            # 10 — закрытие тикета: решение → кнопка → статус «решена»
            _select_ticket(page, "Возврат ноутбука")
            page.get_by_role("button", name="Закрыть тикет").wait_for(timeout=15000)
            page.get_by_label("Решение (для закрытия)").fill(
                "Оформили возврат ноутбука, курьер приедет 18.08 — клиент уведомлён")
            page.wait_for_timeout(400)
            page.get_by_role("button", name="Закрыть тикет").click()
            page.get_by_text("Закрыто:").wait_for(timeout=15000)
            page.wait_for_timeout(1500)
            _shot(page, "10_operator_close.png")

            # 11 — очередь «по статусу»: несколько операторов на «в работе» и «решена»
            view = page.locator('input[aria-label="Вид очереди"]')
            view.click()
            page.wait_for_timeout(400)
            page.keyboard.press("Control+A")
            page.keyboard.type("по статусу", delay=30)
            page.locator('[role="listbox"] [role="option"]').first.wait_for(timeout=10000)
            page.wait_for_timeout(500)
            page.keyboard.press("Enter")
            page.locator('[data-testid="stDataFrame"]').wait_for(timeout=15000)
            page.wait_for_timeout(1500)
            page.evaluate(
                "() => { const els = document.querySelectorAll('.dvn-scroller'); "
                "for (const el of els) { if (el.scrollHeight > el.clientHeight + 10) "
                "el.scrollTop = el.scrollHeight; } }")
            page.wait_for_timeout(1500)
            _shot(page, "11_operator_team.png")

            # 08 — дашборд руководителя
            _pick_role(page, ROLE_MANAGER)
            page.get_by_text("Дашборд руководителя").wait_for(timeout=30000)
            page.locator('[data-testid="stDataFrame"]').wait_for(timeout=30000)
            page.wait_for_timeout(2500)
            _shot(page, "08_manager_dashboard.png")

            # 09 — админ: выбор CSV
            _pick_role(page, ROLE_ADMIN)
            page.get_by_text("Администрирование: пакетная загрузка тикетов").wait_for(timeout=30000)
            page.set_input_files('input[type="file"]', str(ROOT / "scripts" / "demo_tickets.csv"))
            page.get_by_role("button", name="Загрузить и обработать 4 тикетов").wait_for(timeout=15000)
            page.wait_for_timeout(1500)
            _shot(page, "09_admin_upload.png")

            browser.close()
    finally:
        if server:
            server.terminate()

    print("\nГотово. Скриншоты в docs/demo/screenshots/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
