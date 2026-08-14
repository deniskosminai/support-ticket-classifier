"""M8: Streamlit UI — четыре режима:

- Клиент: подача обращения (форма), вежливый отказ на спам/офтопик;
- Оператор: очередь с квалификацией/критичностью/резюме/рекомендациями,
  взятие в работу (кем/когда), закрытие с пометками, эскалации, дубли;
- Руководитель: дашборд аналитики (KPI, категории, приоритеты, SLA, динамика);
- Админ: пакетная загрузка CSV с тикетами, экспорт, обслуживание очереди.
"""
import io

import pandas as pd
import streamlit as st

from src import analytics, history, pipeline, store
from src.config import PRIORITIES, STATUSES

PRIORITY_BG = {
    "critical": "#fbe3e3", "high": "#fdeeda",
    "normal": "#e8f4fb", "low": "#f0f0f0",
}
PRIORITY_FG = {
    "critical": "#b02a37", "high": "#b45309",
    "normal": "#0b5ed7", "low": "#5c636a",
}
STATUS_BG = {
    "новая": "#e7f1ff", "в работе": "#fff3cd", "решена": "#d1e7dd",
}
STATUS_FG = {
    "новая": "#0a58ca", "в работе": "#b45309", "решена": "#146c43",
}


def _badge(text: str, bg: str, fg: str = "#ffffff") -> str:
    return (f'<span style="background-color:{bg};color:{fg};'
            f'padding:1px 10px;border-radius:10px;font-weight:600">{text}</span>')


def _styled_queue(df: pd.DataFrame) -> "pd.io.formats.style.Styler":
    """Подсветка очереди: фон строки — критичность, цвет текста — статус/приоритет."""
    def row_style(row):
        bg = PRIORITY_BG.get(row["Приоритет"], "#ffffff")
        return ["background-color: %s" % bg] * len(row)

    return (df.style
            .apply(row_style, axis=1)
            .map(lambda v: f"color: {PRIORITY_FG.get(v, '#212529')}; font-weight: bold",
                 subset=["Приоритет"])
            .map(lambda v: f"color: {STATUS_FG.get(v, '#212529')}; font-weight: 600",
                 subset=["Статус"]))

st.set_page_config(page_title="Классификатор обращений", layout="wide")
st.markdown("<style>header[data-testid='stHeader']{display:none}</style>",
            unsafe_allow_html=True)
st.title("Классификатор обращений интернет-магазина")

ROLE_CLIENT = "Клиент — подать обращение"
ROLE_OPERATOR = "Оператор — очередь"
ROLE_MANAGER = "Руководитель — дашборд"
ROLE_ADMIN = "Админ — пакетная загрузка"
role = st.sidebar.radio("Режим", [ROLE_CLIENT, ROLE_OPERATOR, ROLE_MANAGER, ROLE_ADMIN])


def _ticket_rows(items: list) -> pd.DataFrame:
    rows = []
    for i in items:
        flags = []
        if i.get("escalated"):
            flags.append("⚠️ эскалация")
        if i.get("needs_review"):
            flags.append("⚠️ проверка")
        if i.get("duplicate_of"):
            flags.append("🔁 дубль")
        if i.get("polite_denial"):
            flags.append("🚫 отказ")
        rows.append({
            "ID": i["id"], "Дата": i["created"], "Статус": i["status"],
            "Приоритет": i["priority"], "Категория": i["category"],
            "Канал": i.get("channel") or "—",
            "Резюме": (i["summary"] or "")[:70],
            "Оператор": i.get("taken_by") or "", "Пометки": " ".join(flags),
        })
    return pd.DataFrame(rows)


# ----------------------------- Клиент -----------------------------
if role == ROLE_CLIENT:
    st.subheader("Подать обращение")
    with st.form("client_form", clear_on_submit=True):
        text = st.text_area("Ваше обращение", height=120,
                            placeholder="Например: ГДЕ МОЙ ЗАКАЗ!!! Жду неделю!!!")
        col1, col2 = st.columns(2)
        client_name = col1.text_input("Ваше имя")
        client_email = col2.text_input("Ваш email")
        submitted = st.form_submit_button("Отправить")

    if submitted:
        if not text or not text.strip():
            st.error("Пожалуйста, напишите текст обращения.")
        elif len(text) > 5000:
            st.error("Текст слишком длинный (> 5000 символов).")
        else:
            with st.spinner("Обрабатываем..."):
                item = pipeline.process_message(text.strip(), client_name.strip(), client_email.strip())
            if item.get("polite_denial"):
                st.markdown(f"**Ваше обращение:** {item['text']}")
                st.info("Наш ответ:")
                st.write(item.get("denial_text", pipeline.POLITE_DENIAL))
                st.caption("Ваше обращение не относится к направлению поддержки магазина.")
            else:
                src_badge = "🟢 ИИ" if item["source"] == "llm" else "🟠 Правила"
                st.success(f"Обращение принято (номер: {item['id']}, обработка: {src_badge})")
                if item.get("duplicate"):
                    st.info("Мы уже обрабатываем ваше обращение — новый запрос привязан к нему.")
                if item.get("needs_review"):
                    st.warning("Обращение будет проверено оператором вручную.")
                st.markdown(f"**Ваше обращение:** {item['text']}")
                st.write(f"**Резюме:** {item.get('summary') or '—'}")
                st.caption("Оператор свяжется с вами в порядке приоритета очереди.")
    st.caption("Оператор свяжется с вами в порядке приоритета очереди.")

# ----------------------------- Оператор -----------------------------
elif role == ROLE_OPERATOR:
    store.check_sla()
    tab_queue, tab_analytics = st.tabs(["Очередь", "Аналитика"])

    with tab_queue:
        st.subheader("Очередь тикетов (оператор)")
        operator_name = st.text_input("Ваше имя (для фиксации взятия/закрытия)", value="Оператор")
        view = st.selectbox("Вид очереди", ["по приоритету", "по дате", "по статусу"])
        st.caption("Список обновляется автоматически каждые 5 секунд.")

        @st.fragment(run_every=5)
        def queue_view():
            items = store.list_queue(
                "priority" if view == "по приоритету" else "created" if view == "по дате" else "status"
            )
            if not items:
                st.info("Очередь пуста. Ожидаем обращения клиентов.")
            else:
                st.dataframe(_styled_queue(_ticket_rows(items)), width="stretch", hide_index=True)

        queue_view()

        st.divider()
        st.subheader("Карточка тикета")

        items_all = store.list_queue("priority")
        if not items_all:
            st.info("Тикетов ещё нет.")
        else:
            choice = st.selectbox(
                "Выберите тикет", [i["id"] for i in items_all],
                format_func=lambda i: next((x["summary"] or x["id"])[:60] for x in items_all if x["id"] == i),
                key="card_choice",
            )
            item = store.get_by_id(choice)
            if item:
                status_color = STATUS_BG.get(item["status"], "#6c757d")
                prio_color = PRIORITY_BG.get(item["priority"], "#6c757d")
                src_badge = "🟢 ИИ" if item.get("source") == "llm" else "🟠 Правила"
                st.markdown(
                    "**Статус:** " + _badge(item["status"], status_color, STATUS_FG.get(item["status"], "#ffffff"))
                    + " **Приоритет:** " + _badge(item["priority"], prio_color, PRIORITY_FG.get(item["priority"], "#ffffff"))
                    + f" **Категория:** {item['category']} {src_badge} "
                    f"**Канал:** {item.get('channel') or '—'} "
                    f"**Уверенность:** {item['confidence']}",
                    unsafe_allow_html=True,
                )
                if item.get("escalated"):
                    st.error("Этот тикет эскалирован: не был закрыт в срок и возвращён в очередь "
                             "с максимальным приоритетом.")
                st.markdown(f"**Текст:** {item['text']}")
                st.markdown(f"**Резюме:** {item.get('summary') or '—'}")
                st.markdown(f"**Рекомендация (следующий шаг):** {item.get('next_step') or '—'}")
                st.markdown(f"**Клиент:** {item.get('client_name') or '—'} ({item.get('client_email') or '—'})")
                if item.get("taken_at"):
                    st.markdown(f"**Взято в работу:** {item.get('taken_by')} — {item.get('taken_at')}")
                if item.get("closed_at"):
                    st.markdown(f"**Закрыто:** {item.get('closed_by')} — {item.get('closed_at')}"
                                f"{' · решение: ' + (item.get('resolution') or '—') if item.get('resolution') else ''}")
                if item.get("comments"):
                    st.markdown("**Комментарии системы:**")
                    for c in item["comments"]:
                        st.caption(f"• {c}")
                if item.get("replies"):
                    st.markdown("**Привязанные повторные обращения (дубли):**")
                    for r in item["replies"]:
                        st.caption(f"• {r['at']}: {r['text'][:80]}")

                c1, c2 = st.columns(2)
                if item["status"] == "новая":
                    if c1.button("Взять в работу", key=f"take-{item['id']}", type="primary"):
                        try:
                            store.take_ticket(item["id"], operator_name)
                            st.success(f"Тикет взят в работу оператором {operator_name}.")
                            st.rerun()
                        except ValueError as e:
                            st.error(str(e))
                if item["status"] == "в работе":
                    resolution = c2.text_input("Решение (для закрытия)", key=f"res-{item['id']}")
                    if c1.button("Закрыть тикет", key=f"close-{item['id']}", type="primary"):
                        store.close_ticket(item["id"], operator_name, resolution)
                        st.success("Тикет закрыт.")
                        st.rerun()

                st.markdown("**История клиента (M6):**")
                hist = history.client_history_by_id(item["id"], items_all)
                if hist:
                    st.table(pd.DataFrame([{
                        "Дата": h["created"], "Статус": h["status"], "Приоритет": h["priority"],
                        "Категория": h["category"], "Резюме": (h["summary"] or "")[:60],
                    } for h in hist]))
                else:
                    st.caption("Первое обращение клиента.")

        if st.button("⟳ Обновить очередь", type="secondary"):
            st.rerun()

    with tab_analytics:
        st.subheader("Сводка (M7)")
        s = analytics.summary()
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Всего тикетов", s["total"])
        c2.metric("Требуют проверки", f'{s["needs_review_count"]} ({s["needs_review_pct"]}%)')
        c3.metric("Канал: форма", s["by_channel"].get("форма", 0))
        c4.metric("Канал: пакет (CSV)", s["by_channel"].get("csv", 0))
        st.write("По категориям:", s["by_category"])
        st.write("По приоритетам:", s["by_priority"])
        st.caption(f"Порядок приоритетов: {', '.join(PRIORITIES)}")

# ----------------------------- Руководитель -----------------------------
elif role == ROLE_MANAGER:
    store.check_sla()
    st.subheader("Дашборд руководителя")
    d = analytics.dashboard()
    s = analytics.summary()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Всего тикетов", d["total"])
    c2.metric("В очереди (новые)", d["by_status"].get("новая", 0))
    c3.metric("В работе", d["by_status"].get("в работе", 0))
    c4.metric("Закрыто", d["by_status"].get("решена", 0))
    c5, c6, c7, c8 = st.columns(4)
    c5.metric("Эскалации (SLA)", d["escalations"])
    c6.metric("Вежливых отказов", d["denials"])
    c7.metric("Привязано дублей", d["duplicates"])
    c8.metric("Среднее время закрытия, ч",
              d["avg_close_time_hours"] if d["avg_close_time_hours"] is not None else "—")

    st.write("**KPI (пороги эталона):** точность ≥ 85% · критичные ≥ 95% · «требует проверки» ≤ 10%")
    st.write(f"Требует проверки сейчас: {d['needs_review_count']} ({d['needs_review_pct']}%) — "
             f"{'в норме' if d['needs_review_pct'] <= 10 else 'ВЫШЕ ПОРОГА'}")

    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("**По категориям**")
        st.bar_chart(pd.Series(s["by_category"], name="count"))
    with col_b:
        st.markdown("**По приоритетам**")
        st.bar_chart(pd.Series(s["by_priority"], name="count"))

    st.markdown("**Динамика по дням**")
    if d["by_day"]:
        st.bar_chart(pd.Series(d["by_day"], name="count"))
    else:
        st.caption("Нет данных.")

    st.markdown("**Нагрузка по операторам**")
    if d["by_operator"]:
        st.table(pd.DataFrame([{"Оператор": k, "Тикетов": v} for k, v in d["by_operator"].items()]))
    else:
        st.caption("Тикеты ещё не брались в работу.")

    st.markdown("**Текущая очередь (подсветка: критичность — фон, статус — цвет)**")
    live = store.list_queue("priority")
    if live:
        st.dataframe(_styled_queue(_ticket_rows(live)), width="stretch", hide_index=True)
    else:
        st.caption("Очередь пуста.")

    if st.button("Экспорт сводки (CSV)"):
        st.download_button("Скачать CSV", pd.DataFrame([d]).T.to_csv().encode("utf-8-sig"),
                           file_name="dashboard_summary.csv")

# ----------------------------- Админ -----------------------------
else:
    st.subheader("Администрирование: пакетная загрузка тикетов")
    st.caption("CSV-файл с колонками: message, client_name, client_email. "
               "Загруженные тикеты проходят классификацию и ранжирование очереди.")
    up = st.file_uploader("CSV-файл", type=["csv"], key="admin_upload")
    if up is not None:
        df = pd.read_csv(io.BytesIO(up.getvalue()))
        need = {"message", "client_name", "client_email"}
        if not need.issubset(df.columns):
            st.error(f"В CSV нужны колонки: {need}; найдено: {list(df.columns)}")
        else:
            rows = [(str(r.message), str(r.client_name), str(r.client_email))
                    for r in df.itertuples()]
            if st.button(f"Загрузить и обработать {len(rows)} тикетов"):
                with st.spinner(f"Обработка {len(rows)}... (паузы под лимиты LLM)"):
                    report = pipeline.process_batch(rows, pause_sec=0.4)
                cov = report["coverage"]
                st.success(f"Обработано {report['processed']}, полнота очереди {cov['coverage_pct']}% "
                           f"(потеряно: {cov['lost']})")
                st.write("Сводка по очереди:", report["summary"])

    st.divider()
    st.subheader("Обслуживание")
    col_a, col_b = st.columns(2)
    if col_a.button("Очистить очередь (сброс)", type="secondary"):
        store.reset_store()
        st.success("Очередь очищена")
        st.rerun()
    export_df = _ticket_rows(store.list_queue())
    if not export_df.empty and col_b.button("Экспорт очереди (CSV)"):
        st.download_button("Скачать очередь", export_df.to_csv(index=False).encode("utf-8-sig"),
                           file_name="queue_export.csv")