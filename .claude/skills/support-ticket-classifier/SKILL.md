---
name: support-ticket-classifier
description: Use when working with the public GitHub repository deniskosminai/support-ticket-classifier — understanding its structure, running the Streamlit service, editing src/ modules, updating README.md or its mermaid diagrams, running tests/metrics, diagnosing failures, or keeping the published repository clean and up to date.
---

# Классификатор обращений — работа с публичным репозиторием

Публичный репозиторий: https://github.com/deniskosminai/support-ticket-classifier (ветка `main`).

Проект: автоматическая классификация обращений поддержки интернет-магазина. Streamlit-приложение, 4 роли (клиент, оператор, руководитель, админ), LLM (Gemini free tier) с fallback на правила, очередь в JSON с SLA-эскалациями (6 ч), дашборд KPI. 55 автотестов.

> [!IMPORTANT]
> В публичном репозитории содержится ТОЛЬКО этот набор файлов. Скрипты автосъёмки скриншотов, генерации PDF/HTML-галереи и внутренние проектные документы в него не входят и здесь не упоминаются. Работа и изменения — только с файлами, перечисленными ниже.

## Структура репозитория

```
app.py                 # UI: 4 роли, st.sidebar.radio; страницы клиент/оператор/руководитель/админ
src/
  pipeline.py          # process_message(text, client_name, client_email, channel="форма"),
                       #   process_batch(channel="csv") — точка входа обработки обращения
  store.py             # очередь JSON: статусы, ранжирование, дедуп, check_sla(); DEFAULT_SLA_HOURS = 6;
                       #   номера T-N из data/seq.txt
  rules.py             # rule-based классификатор (резервный контур)
  llm_client.py        # Gemini, валидация JSON-схемы, ретраи
  orchestrator.py      # LLM -> валидация -> правила безопасности -> лог без PII
  mask.py              # маскировка PII перед отправкой в LLM
  analytics.py         # KPI для дашборда руководителя
  history.py           # история клиента, дубли
  config.py            # категории, приоритеты, статусы, порог уверенности 0.78, пути
  prompts.py           # промпты LLM
scripts/
  seed_demo.py         # СБРАСЫВАЕТ очередь (reset_store) и наполняет 15 демо-тикетов
  metrics.py           # KPI на etalon/golden.csv
  generate_etalon.py, debug_misses.py
tests/                 # 55 тестов: unit + E2E + критичные (K2) + PII-аудит
etalon/golden.csv      # эталонный набор обращений
docs/demo/             # скриншоты (01–11), gallery.html, demo.pdf, demo_grid.pdf
data/                  # store.json, seq.txt, app.log — создаются при запуске, в репо НЕ входят
```

## Запуск

```powershell
pip install -r requirements.txt
copy .env.example .env          # GEMINI_API_KEY можно оставить пустым — fallback на правила
streamlit run app.py            # http://localhost:8501
python scripts/seed_demo.py     # демо-данные (сбрасывает очередь!)
```

## Как вносить изменения

1. Проверь эталонные пороги перед правкой классификации: точность ≥ 85 %, критичные ≥ 95 %, доля «требует проверки» ≤ 10 % (`python scripts/metrics.py`).
2. Категории/приоритеты/статусы/порог уверенности — в `src/config.py`; SLA — `DEFAULT_SLA_HOURS` в `src/store.py`; промпты — `src/prompts.py`; KPI — `src/analytics.py`; UI — `app.py`.
3. Логика классификации: текст -> `mask` (PII) -> `llm_client`/`rules` -> `orchestrator` (валидация + правила безопасности) -> `pipeline` -> `store`.
4. Любое изменение классификации/очереди сопровождай тестом в `tests/` (стиль — pytest, кириллические фикстуры в etalon/golden.csv).
5. Прогони полный набор перед завершением (см. «Проверка ошибок»).

Бизнес-правила, которые нельзя нарушать:
- K2: «критичные» приоритеты контролируются правилами ПОВЕРХ LLM (LLM не может понизить critical в одиночку).
- K4: запись тикета создаётся ДО классификации — обращение не теряется при сбое.
- Дедуп: повторные обращения клиента за 24 ч привязываются к исходному тикету (дубль).
- Спам/офтопик отклоняется вежливым ответом, тикет не создаётся.
- Каналы поступления: форма, email, чат, csv — поле `channel` тикета.
- Номера тикетов — сквозные `T-N` через `data/seq.txt` (сбрасывается вместе с очередью).

## Проверка ошибок

```powershell
python -m pytest tests        # 55 тестов: unit + E2E + критичные + PII-аудит
python tests/pii_audit.py     # аудит логов и запросов на PII-утечки
python scripts/metrics.py     # KPI на эталоне (K1/K2/K3/K5/K6)
```

При падении сервиса: смотри `data/app.log` (без PII). Если приложение не стартует — запусти `streamlit run app.py` в терминале и прочитай трассировку. После изменения логики очереди сбрось `data/` (`python -c "import src.store; src.store.reset_store()"`), затем `python scripts/seed_demo.py`.

## Обновление README

Разделы: шапка (бейджи + hero-скриншот 08) → TL;DR → оглавление → бизнес-выгоды → возможности → для кого → быстрый старт → роли и сценарии → как это работает (mermaid) → архитектура (mermaid) → KPI → структура → стек → тесты → демо-материалы → ограничения → дорожная карта → FAQ → лицензия.

Скриншоты — из `docs/demo/screenshots/`, уже лежат в репозитории. Пути в README — относительные (`docs/demo/screenshots/<файл>.png`). Если добавляется новый экран приложения — новый PNG кладётся в `docs/demo/screenshots/` и вставляется в раздел «Роли и сценарии» с подписью.

### Правила mermaid-блоков (проверено на ошибках рендера!)

- В sequenceDiagram НЕЛЬЗЯ использовать `;` и Юникод-стрелки `→` в тексте сообщений — парсер падает («Parse error ... got 'NEWLINE'»). Используй запятые и «->».
- В узлах НЕ использовать `·` и `×` — заменяй на `/` и `x` (риск обрезки текста).
- Ромбы `{...}` не переносят текст: только короткие формулировки («Спам/офтопик?», «SLA нарушен?»).
- Длинные тексты узлов разбивай `<br/>` (например, `A[Клиент:<br/>форма / email / чат / CSV]`).
- Проверяй каждый блок после правки: https://mermaid.ink/img/<base64 диаграммы> (или любой рендер mermaid). В README ровно 3 блока: flowchart (путь обращения), sequence (жизненный цикл тикета), graph (модули M1–M8).

## Поддержание публичного репозитория

Репозиторий уже опубликован как публичный (`main`). Обновление — только файлами этого набора:

Входят: `app.py, src/, tests/, scripts/ (seed_demo.py, metrics.py, generate_etalon.py, debug_misses.py), etalon/golden.csv, docs/demo/ (скриншоты + gallery.html + PDF), README.md, requirements.txt, pytest.ini, .env.example, .gitignore`

НЕ вносить никогда:
- `.env` (секрет GEMINI_API_KEY!) и `data/` (лог содержит тексты обращений клиентов)
- Проектные документы и артефакты внутренней работы: документация процесса, планы, ретро, учёт времени, аудит-отчёты — любые внутренние MD и CSV, не описанные в структуре репозитория выше
- Скрипты автосъёмки/генерации демо-материалов и вспомогательные CSV сцены — только готовые артефакты
- `__pycache__/`, `.pytest_cache/`, любые логи и временные файлы

Чек-лист перед push:
1. `git status` — нет ли `.env`, `data/`, лишних документов.
2. README не ссылается на файлы, которых нет в репозитории (проверь разделы «Структура проекта», «Быстрый старт», «Демо-материалы»).
3. Коммиты — русские сообщения с префиксом `feat|fix|docs|chore`, атомарные.
4. Push по HTTPS (на этой машине git не подхватывает SSH known_hosts): после `gh auth setup-git` — `git remote add origin https://github.com/deniskosminai/support-ticket-classifier.git`, затем `git push -u origin main`.
5. После пуша проверь состав: `gh api repos/deniskosminai/support-ticket-classifier/git/trees/main?recursive=1 --jq '.tree[].path'`.

## Частые ошибки

| Ошибка | Лечение |
|---|---|
| Mermaid «Parse error on line N» | Смотри «Правила mermaid-блоков»: `;`, `→`, `·`, `×` |
| Fallback на правила вместо LLM | Ключ пуст/лимит квоты — проверь `.env`; это штатное поведение |
| Очередь «не та» | `data/` не пересоздавался после изменения store.py — reset + seed |
| Тесты падают после правки правил | Прогнал только часть тестов — гоняй `python -m pytest tests` целиком |
| В репо попал `.env` или `data/` | Убрать из индекса (`git rm --cached`), добавить в `.gitignore`, никогда не коммитить ключ |
| Скриншоты в README битые | Пути относительные `docs/demo/screenshots/<файл>.png` — файлы должны быть в репо |