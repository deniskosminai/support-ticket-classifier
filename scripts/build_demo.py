"""Сборка демо-набора для заказчика.

Запуск: python scripts/build_demo.py  (после capture_demo.py)
Результат:
  docs/demo/gallery.html — галерея всех экранов;
  docs/demo/demo.pdf    — пошаговая презентация (1 сценарий на страницу);
  docs/demo/grid_view.html + demo_grid.pdf — сводная сетка (4 скриншота на страницу).
"""
import base64
import io
from pathlib import Path

from playwright.sync_api import sync_playwright

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "docs" / "demo" / "screenshots"
OUT = ROOT / "docs" / "demo"

TITLE = "Классификатор обращений e-commerce — демо для заказчика"
SUBTITLE = ("Streamlit-приложение · LLM-классификация с fallback на правила · "
            "4 роли (клиент, оператор, руководитель, админ) · SLA и эскалации · 55 тестов")

STEPS = [
    ("01_client_form.png", "Клиент — форма подачи обращения",
     "Клиент описывает проблему свободным текстом, указывает имя и email. "
     "Текст обрабатывается ИИ с fallback на правила (если LLM недоступен)."),
    ("02_client_accepted.png", "Клиент — обращение принято",
     "ИИ классифицирует обращение: категория, приоритет, резюме, следующий шаг, "
     "уверенность. Клиенту показываются его текст и номер тикета (T-…)."),
    ("03_client_polite_denial.png", "Клиент — вежливый отказ на спам",
     "Спам и офтопик автоматически отклоняются с вежливым ответом, не засоряя очередь."),
    ("04_operator_queue.png", "Оператор — очередь",
     "Очередь ранжируется по приоритету; критичность подсвечена фоном, статусы — цветом. "
     "Пометки: эскалация, проверка, дубль, отказ. Колонка «Канал» показывает, откуда пришёл тикет. "
     "Автообновление каждые 5 секунд."),
    ("05_operator_card.png", "Оператор — карточка тикета",
     "Карточка: статус, приоритет, категория (бейдж ИИ/Правила), канал поступления, "
     "уверенность, текст, резюме, рекомендация оператору, данные клиента. "
     "Кнопки «Взять в работу» и «Закрыть»."),
    ("06_operator_duplicates.png", "Оператор — дубли и история",
     "Повторные обращения клиента привязываются к исходному тикету как дубли. "
     "Ниже — история клиента по всем обращениям (M6)."),
    ("07_operator_escalated.png", "Оператор — эскалация по SLA",
     "Тикет, взятый в работу дольше срока SLA (6 ч), возвращается в очередь "
     "с максимальным приоритетом и пометкой «эскалирован»."),
    ("10_operator_close.png", "Оператор — закрытие тикета",
     "Оператор вносит решение и закрывает тикет: фиксируются кто, когда и причина; "
     "статус меняется на «решена», тикет остаётся в истории очереди."),
    ("11_operator_team.png", "Оператор — командная работа",
     "Очередь по статусам: за каждым тикетом закреплён ответственный оператор "
     "(А, Б, В) — видны «в работе» и закрытые тикеты всей команды."),
    ("08_manager_dashboard.png", "Руководитель — дашборд",
     "Аналитика: всего/в очереди/в работе/закрыто, эскалации, отказы, дубли, среднее время "
     "закрытия, распределение по категориям и приоритетам, нагрузка операторов, "
     "текущая очередь с подсветкой."),
    ("09_admin_upload.png", "Админ — пакетная загрузка",
     "Загрузка CSV (message, client_name, client_email): каждый тикет проходит "
     "классификацию, очередь пересчитывается. Плюс сброс и экспорт очереди."),
]

PRINT_CSS = """
@media print {
  .step img { max-height: 118mm !important; width: auto !important; max-width: 100%;
              display: block; margin: 0 auto; }
  .step { break-inside: avoid; }
}
"""

CSS = """
body { font-family: 'Segoe UI', Roboto, Arial, sans-serif; margin: 0; background: #f5f6f8; color: #1c1e21; }
.cover { background: linear-gradient(135deg, #0f2a43, #1d5f8f); color: #fff; padding: 48px 40px; border-radius: 16px; margin: 24px; }
.cover h1 { margin: 0 0 8px; font-size: 30px; }
.cover p { margin: 0; opacity: .85; font-size: 15px; }
.cover .badges { margin-top: 14px; font-size: 13px; }
.cover .badges span { background: rgba(255,255,255,.15); border-radius: 20px; padding: 4px 12px; margin-right: 8px; }
.step { background: #fff; border-radius: 12px; margin: 24px; padding: 24px; box-shadow: 0 1px 4px rgba(0,0,0,.08); break-inside: avoid; }
.step h2 { margin: 0 0 4px; font-size: 19px; }
.step .desc { color: #4a4f57; font-size: 14px; margin: 0 0 14px; line-height: 1.5; }
.step img { width: 100%; border: 1px solid #dfe3e8; border-radius: 8px; }
.pagebreak { page-break-before: always; }
"""

GRID_CSS = """
* { box-sizing: border-box; }
body { font-family: 'Segoe UI', Roboto, Arial, sans-serif; margin: 0; background: #f5f6f8; color: #1c1e21; }
.gridpage { width: 285mm; height: 198mm; margin: 6mm auto; background: #fff;
            border-radius: 4mm; padding: 4mm; box-shadow: 0 1px 4px rgba(0,0,0,.12);
            display: grid; grid-template-columns: 1fr 1fr; grid-template-rows: 1fr 1fr;
            gap: 4mm; page-break-after: always; break-inside: avoid; }
.gridpage:last-child { page-break-after: auto; }
.gcell { border: 1px solid #dfe3e8; border-radius: 3mm; padding: 3mm; overflow: hidden;
         display: flex; flex-direction: column; }
.gcell h3 { margin: 0 0 2mm; font-size: 11pt; line-height: 1.2; }
.gcell img { width: 100%; flex: 1; min-height: 0; object-fit: contain; }
"""


def _img_b64(path: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


def _thumb_b64(path: Path, width: int = 1100) -> str:
    """Уменьшенная копия скриншота для плотной сетки (легче и быстрее рендерится в PDF)."""
    if Image is None:
        return _img_b64(path)
    with Image.open(path) as im:
        if im.width > width:
            h = round(im.height * width / im.width)
            im = im.convert("RGB").resize((width, h), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def build_html(embed: bool) -> str:
    blocks = []
    for i, (fname, title, desc) in enumerate(STEPS, 1):
        src = _img_b64(SHOTS / fname) if embed else f"screenshots/{fname}"
        blocks.append(f"""
<div class="step">
  <h2>{i}. {title}</h2>
  <p class="desc">{desc}</p>
  <img src="{src}" alt="{title}"/>
</div>""")
    return f"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8">
<title>{TITLE}</title><style>{CSS}{PRINT_CSS}</style></head><body>
<div class="cover">
  <h1>{TITLE}</h1>
  <p>{SUBTITLE}</p>
  <div class="badges"><span>11 демо-сценариев</span><span>4 роли</span>
  <span>LLM + правила</span><span>SLA 6 ч</span><span>55 тестов</span></div>
</div>
{''.join(blocks)}
</body></html>"""


def build_grid_html() -> str:
    pages, per = [], 4
    for start in range(0, len(STEPS), per):
        cells = []
        for i, (fname, title, _desc) in enumerate(STEPS[start:start + per], start + 1):
            cells.append(f"""
<div class="gcell"><h3>{i}. {title}</h3>
<img src="{_thumb_b64(SHOTS / fname)}" alt="{title}"/></div>""")
        pages.append(f'<div class="gridpage">{"".join(cells)}</div>')
    return f"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8">
<title>{TITLE} — сводная сетка</title><style>{GRID_CSS}</style></head><body>
{''.join(pages)}
</body></html>"""


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    html = build_html(embed=False)
    (OUT / "gallery.html").write_text(html, encoding="utf-8")
    print("gallery.html собран")

    grid_html = build_grid_html()
    (OUT / "grid_view.html").write_text(grid_html, encoding="utf-8")
    print("grid_view.html собран")

    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        pg = b.new_page()
        pg.goto((OUT / "gallery.html").as_uri())
        pg.wait_for_timeout(1500)
        pg.pdf(path=str(OUT / "demo.pdf"), format="A4", landscape=True,
               print_background=True,
               margin={"top": "10mm", "bottom": "10mm", "left": "8mm", "right": "8mm"})
        pg.goto((OUT / "grid_view.html").as_uri())
        pg.wait_for_timeout(2000)
        pg.pdf(path=str(OUT / "demo_grid.pdf"), format="A4", landscape=True,
               print_background=True, margin={"top": "0mm", "bottom": "0mm",
                                              "left": "0mm", "right": "0mm"})
        b.close()
    print("demo.pdf собран")
    print("demo_grid.pdf собран (4 скриншота на страницу)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
