# streamlit run app.py
# app.py
# Главный файл приложения — интерфейс Streamlit

import streamlit as st
import yfinance as yf
import pandas as pd
from datetime import datetime
import logging
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np
import io

# Импорты из наших модулей
from config import (
    CACHE_TTL,
    FLAT_RETURN_THRESHOLD_PCT,
    TICKERS,
    TOP_N_RECS,
    TRADING_LEARNING_HORIZON,
)
from database import (
    add_like,
    execute_paper_trade,
    get_all_likes,
    get_or_create_paper_account,
    get_pending_paper_predictions,
    get_paper_holdings,
    get_paper_trade_history,
    get_user_likes,
    get_username_by_id,
    record_paper_trade_outcome,
    remove_like,
)
from data_loader import load_stock_data
from ml_engine import (
    get_cold_start_recommendations,
    get_item_based_recommendations,
    get_technical_signal,
    calculate_momentum_score,
    predict_next_price,
    get_svd_recommendations
)
from auth import login_user, logout_user, is_authenticated, get_current_user, get_current_user_id
from utils import format_currency, format_large_number, get_last_update

LOGGER = logging.getLogger(__name__)

st.set_page_config(page_title="Финансовый смотритель", page_icon="📈", layout="wide")

st.markdown(
    """
    <style>
    :root {
        --paper: #FBF9F6;
        --paper-deep: #F1ECE5;
        --ink: #1A1A14;
        --wine: #4D1520;
        --mauve: #825B63;
        --brass: #D4A84B;
        --plum: #564B5D;
        --line: #E5DDD2;
        --up: #47745F;
        --down: #B65D58;
    }

    .stApp {
        background-color: var(--paper);
        background-image:
            linear-gradient(rgba(77, 21, 32, 0.018) 1px, transparent 1px),
            linear-gradient(90deg, rgba(77, 21, 32, 0.018) 1px, transparent 1px);
        background-size: 32px 32px;
        color: var(--ink);
    }

    [data-testid="stMainBlockContainer"] {
        max-width: 1440px;
        padding-top: 2rem;
        padding-bottom: 4rem;
    }

    [data-testid="stHeader"] {
        background: rgba(251, 249, 246, 0.92);
        border-bottom: 1px solid rgba(229, 221, 210, 0.72);
    }

    [data-testid="stSidebar"] {
        background:
            linear-gradient(180deg, rgba(212, 168, 75, 0.045), transparent 16rem),
            var(--paper-deep);
        border-right: 1px solid var(--line);
    }

    [data-testid="stSidebar"] > div:first-child {
        background: transparent;
        padding-top: 1.4rem;
    }

    [data-testid="stSidebar"] h2 {
        margin-top: 0.75rem;
        font-family: Georgia, "Times New Roman", serif;
        color: var(--wine);
    }

    .sidebar-brand {
        display: flex;
        align-items: center;
        gap: 0.65rem;
        margin: 0 0 1.4rem;
        padding: 0 0 1.1rem;
        border-bottom: 1px solid var(--line);
    }

    .sidebar-brand .brand-mark {
        width: 2rem;
        height: 2rem;
        font-size: 0.78rem;
    }

    .sidebar-brand-name {
        color: var(--wine);
        font-family: Georgia, "Times New Roman", serif;
        font-size: 1rem;
        font-weight: 700;
        letter-spacing: -0.02em;
    }

    [data-testid="stSidebar"] [data-testid="stRadio"] label {
        color: var(--ink);
    }

    a {
        color: var(--wine);
        text-decoration-color: rgba(77, 21, 32, 0.35);
        text-underline-offset: 0.18em;
    }

    a:hover {
        color: var(--plum);
        text-decoration-color: var(--brass);
    }

    h1, h2, h3 {
        color: var(--wine);
        font-family: Georgia, "Times New Roman", serif;
        letter-spacing: -0.035em;
    }

    h1 {
        margin-top: 0.1rem;
        padding-top: 0;
        font-size: clamp(2.2rem, 4vw, 3.25rem);
        line-height: 1.08;
    }

    h2 {
        margin-top: 1.5rem;
        font-size: clamp(1.35rem, 2vw, 1.75rem);
    }

    h3 {
        font-size: 1.2rem;
    }

    [data-testid="stCaptionContainer"] {
        color: var(--mauve);
    }

    .brand-lockup {
        display: flex;
        align-items: center;
        gap: 0.8rem;
        margin: 0 0 0.45rem;
    }

    .brand-mark {
        display: grid;
        width: 2.45rem;
        height: 2.45rem;
        place-items: center;
        border: 1px solid rgba(212, 168, 75, 0.7);
        border-radius: 5px;
        background: var(--wine);
        color: #FBF9F6;
        font-family: Georgia, "Times New Roman", serif;
        font-size: 0.92rem;
        font-weight: 700;
        letter-spacing: 0.04em;
        box-shadow: 2px 2px 0 rgba(212, 168, 75, 0.25);
    }

    .brand-copy {
        display: flex;
        flex-direction: column;
        gap: 0.12rem;
    }

    [data-testid="stMetric"] {
        min-height: 6rem;
        padding: 1rem 1.1rem;
        background: rgba(255, 255, 255, 0.72);
        border: 1px solid var(--line);
        border-radius: 6px;
        box-shadow: 0 2px 8px rgba(26, 26, 20, 0.025);
    }

    [data-testid="stMetricLabel"] {
        color: var(--mauve);
    }

    [data-testid="stMetricValue"] {
        color: var(--ink);
        font-variant-numeric: tabular-nums;
        letter-spacing: -0.035em;
    }

    .stButton > button,
    .stFormSubmitButton > button {
        min-height: 2.55rem;
        border: 1px solid var(--wine);
        border-radius: 5px;
        background: var(--wine);
        color: var(--paper);
        font-weight: 600;
        transition: background-color 140ms ease, border-color 140ms ease, transform 140ms ease;
    }

    .stButton > button:hover,
    .stFormSubmitButton > button:hover {
        border-color: var(--plum);
        background: var(--plum);
        color: #FFFFFF;
        transform: translateY(-1px);
    }

    .stButton > button:focus-visible,
    .stFormSubmitButton > button:focus-visible {
        outline: 3px solid var(--brass);
        outline-offset: 2px;
    }

    [data-testid="stDataFrame"],
    [data-testid="stTable"] {
        border: 1px solid var(--line);
        border-radius: 6px;
        overflow: hidden;
    }

    [data-testid="stTextInput"] input,
    [data-testid="stNumberInput"] input,
    [data-testid="stTextArea"] textarea,
    [data-testid="stSelectbox"] [role="combobox"] {
        border-color: #D8CFC3;
        border-radius: 5px;
        background-color: rgba(255, 255, 255, 0.78);
    }

    [data-testid="stTextInput"] input:focus,
    [data-testid="stNumberInput"] input:focus,
    [data-testid="stTextArea"] textarea:focus {
        border-color: var(--wine);
        box-shadow: 0 0 0 1px var(--wine);
    }

    [data-testid="stAlert"] {
        border-radius: 5px;
    }

    [data-testid="stExpander"] {
        border-color: var(--line);
        border-radius: 6px;
        background: rgba(255, 255, 255, 0.42);
    }

    .brand-note {
        margin: 0 0 0.5rem;
        color: var(--mauve);
        font-size: 0.72rem;
        font-weight: 650;
        letter-spacing: 0.16em;
        text-transform: uppercase;
    }

    .ai-note {
        display: inline-block;
        margin: 0.15rem 0 0.65rem;
        padding: 0.28rem 0.62rem;
        border: 1px solid rgba(86, 75, 93, 0.22);
        border-radius: 4px;
        background: rgba(86, 75, 93, 0.07);
        color: var(--plum);
        font-size: 0.75rem;
        font-weight: 650;
        letter-spacing: 0.08em;
        text-transform: uppercase;
    }

    @media (max-width: 700px) {
        [data-testid="stMainBlockContainer"] {
            padding: 1.25rem 1rem 3rem;
        }

        [data-testid="stMetric"] {
            min-height: 5rem;
            padding: 0.75rem;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ------------------------------------------------------------
# 1. ИНИЦИАЛИЗАЦИЯ СЕССИИ
# ------------------------------------------------------------
if "user" not in st.session_state:
    st.session_state.user = None
if "user_id" not in st.session_state:
    st.session_state.user_id = None

# ------------------------------------------------------------
# 3. БОКОВАЯ ПАНЕЛЬ: ПРОФИЛЬ + НАВИГАЦИЯ
# ------------------------------------------------------------
st.sidebar.markdown(
    """
    <div class="sidebar-brand">
        <span class="brand-mark">FS</span>
        <span class="sidebar-brand-name">Financia Supervisor</span>
    </div>
    """,
    unsafe_allow_html=True,
)
st.sidebar.header("👤 Профиль")
if not is_authenticated():
    username = st.sidebar.text_input("Введите имя пользователя:")
    if st.sidebar.button("Войти"):
        if login_user(username):
            st.rerun()
        else:
            st.sidebar.warning("Введите имя")
else:
    st.sidebar.success(f"Привет, {get_current_user()}!")
    if st.sidebar.button("Выйти"):
        logout_user()

st.sidebar.divider()
page = st.sidebar.radio(
    "Страница:",
    ["📋 Таблица", "❤️ Мои лайки", "🤖 Рекомендации", "🧠 AI Аналитика", "💹 Демо-торговля"],
)

# ------------------------------------------------------------
# 4. ЗАГРУЗКА ДАННЫХ
# ------------------------------------------------------------
st.markdown(
    """
    <div class="brand-lockup">
        <span class="brand-mark">FS</span>
        <span class="brand-copy">
            <span class="brand-note">Financia Supervisor</span>
            <span class="brand-note">Учебная лаборатория рынка</span>
        </span>
    </div>
    """,
    unsafe_allow_html=True,
)
st.title("Финансовый смотритель")
st.caption(f"Рынок · модель · решение  |  Данные на {get_last_update()}")

@st.cache_data(ttl=CACHE_TTL)
def load_data(tickers_dict):
    return load_stock_data(tickers_dict)

@st.cache_data(ttl=CACHE_TTL)
def cached_technical_signal(ticker):
    return get_technical_signal(ticker)

@st.cache_data(ttl=CACHE_TTL)
def cached_momentum_score(ticker):
    return calculate_momentum_score(ticker)

@st.cache_data(ttl=CACHE_TTL)
def load_outcome_history(ticker):
    history = yf.Ticker(ticker).history(period='2y')
    if history.empty or 'Close' not in history:
        return pd.Series(dtype=float)
    return history['Close'].dropna()

def evaluate_pending_predictions(user_id):
    """Записывает результат ожидания после пяти полных торговых сессий."""
    pending = get_pending_paper_predictions(user_id)
    evaluated = 0
    errors = []
    histories = {}

    for prediction in pending.itertuples(index=False):
        if prediction.ticker not in histories:
            try:
                histories[prediction.ticker] = load_outcome_history(prediction.ticker)
            except Exception:
                LOGGER.exception(
                    "Не удалось загрузить историю для проверки гипотезы по %s",
                    prediction.ticker,
                )
                histories[prediction.ticker] = None
                errors.append(prediction.ticker)
                continue

        closes = histories[prediction.ticker]
        if closes is None or closes.empty:
            continue

        trade_time = pd.Timestamp(prediction.created_at)
        if trade_time.tzinfo is None:
            trade_time = trade_time.tz_localize('UTC')
        if closes.index.tz is not None:
            entry_date = trade_time.tz_convert(closes.index.tz).date()
        else:
            entry_date = trade_time.date()

        future_closes = closes[closes.index.date > entry_date]
        if len(future_closes) < TRADING_LEARNING_HORIZON:
            continue

        outcome_price = float(future_closes.iloc[TRADING_LEARNING_HORIZON - 1])
        entry_price = float(prediction.price_usd)
        change_pct = (outcome_price / entry_price - 1) * 100
        if change_pct > FLAT_RETURN_THRESHOLD_PCT:
            outcome_direction = 'UP'
        elif change_pct < -FLAT_RETURN_THRESHOLD_PCT:
            outcome_direction = 'DOWN'
        else:
            outcome_direction = 'FLAT'

        outcome_date = future_closes.index[TRADING_LEARNING_HORIZON - 1].strftime('%Y-%m-%d')
        if record_paper_trade_outcome(
            user_id=user_id,
            trade_id=prediction.id,
            outcome_price=outcome_price,
            outcome_change_pct=change_pct,
            outcome_direction=outcome_direction,
            outcome_date=outcome_date,
            outcome_correct=prediction.expected_direction == outcome_direction,
        ):
            evaluated += 1

    return evaluated, errors

with st.spinner("🌍 Загружаем данные с мировых бирж..."):
    df = load_data(TICKERS)

if df.empty:
    st.error("❌ Не удалось загрузить данные. Проверьте интернет.")
    st.stop()

# ------------------------------------------------------------
# 5. БОКОВАЯ ПАНЕЛЬ: НАСТРОЙКИ
# ------------------------------------------------------------
st.sidebar.header("⚙️ Настройки")
sort_by = st.sidebar.selectbox(
    "Сортировка:",
    ["Без сортировки", "По росту 📈", "По падению 📉", "Сначала дорогие 💰", "Сначала дешёвые 💸", "По капитализации 🏛️"]
)
regions = ['Все'] + sorted(df['Регион'].unique().tolist())
selected_region = st.sidebar.selectbox("Фильтр по региону:", regions)
countries = ['Все'] + sorted(df['Страна'].unique().tolist())
selected_country = st.sidebar.selectbox("Фильтр по стране:", countries)
sectors = ['Все'] + sorted(df['Сектор'].unique().tolist())
selected_sector = st.sidebar.selectbox("Фильтр по сектору:", sectors)
search = st.sidebar.text_input("🔍 Поиск:", placeholder="AAPL или Apple")
if st.sidebar.button("🔄 Обновить данные"):
    st.cache_data.clear()
    st.rerun()

# ------------------------------------------------------------
# 6. ФИЛЬТРАЦИЯ И СОРТИРОВКА
# ------------------------------------------------------------
filtered_df = df.copy()
if selected_region != 'Все':
    filtered_df = filtered_df[filtered_df['Регион'] == selected_region]
if selected_country != 'Все':
    filtered_df = filtered_df[filtered_df['Страна'] == selected_country]
if selected_sector != 'Все':
    filtered_df = filtered_df[filtered_df['Сектор'] == selected_sector]
if search:
    s = search.upper()
    filtered_df = filtered_df[
        filtered_df['Тикер'].str.contains(s, na=False) |
        filtered_df['Название'].str.contains(s, na=False)
    ]

sort_map = {
    "По росту 📈": ('Изменение %', False),
    "По падению 📉": ('Изменение %', True),
    "Сначала дорогие 💰": ('Цена', False),
    "Сначала дешёвые 💸": ('Цена', True),
    "По капитализации 🏛️": ('Капитализация (млрд)', False)
}
if sort_by in sort_map:
    col, asc = sort_map[sort_by]
    filtered_df = filtered_df.sort_values(by=col, ascending=asc)

# ------------------------------------------------------------
# 7. ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ДЛЯ ЛАЙКОВ
# ------------------------------------------------------------
def toggle_like(user, ticker):
    user_id = get_current_user_id()
    if user_id is None:
        return
    likes = get_user_likes(user_id)
    if ticker in likes:
        remove_like(user_id, ticker)
    else:
        add_like(user_id, ticker, liked=1)

def get_user_likes_list(user):
    if not user:
        return []
    user_id = get_current_user_id()
    if user_id is None:
        return []
    return get_user_likes(user_id)

# ------------------------------------------------------------
# 8. ОТОБРАЖЕНИЕ СТРАНИЦ
# ------------------------------------------------------------
if page == "📋 Таблица":
    st.write(f"**Найдено: {len(filtered_df)} акций**")

    user = get_current_user()
    user_likes = get_user_likes_list(user) if user else []

    # Рисуем таблицу вручную с кнопками
    for _, row in filtered_df.iterrows():
        cols = st.columns([1, 2, 1.2, 1, 1.5, 1.5, 1, 1.2, 0.8])
        ticker = row['Тикер']

        cols[0].write(f"**{ticker}**")
        cols[1].write(row['Название'])
        cols[2].write(format_currency(row['Цена'], row['Валюта']))
        change = row['Изменение %']
        if change > 0:
            cols[3].markdown(f"<span style='color:var(--up); font-weight:bold'>{change:.2f}%</span>", unsafe_allow_html=True)
        elif change < 0:
            cols[3].markdown(f"<span style='color:var(--down); font-weight:bold'>{change:.2f}%</span>", unsafe_allow_html=True)
        else:
            cols[3].write(f"{change:.2f}%")
        cols[4].write(format_large_number(row['Объём']))
        market_cap_billions = row['Капитализация (млрд)']
        market_cap = f"{market_cap_billions:,.2f}B {row['Валюта']}" if pd.notna(market_cap_billions) else "—"
        cols[5].write(market_cap)
        cols[6].write(row['Сектор'])
        signal = cached_technical_signal(ticker)
        cols[7].write(signal)

        if user:
            is_liked = ticker in user_likes
            label = "❤️" if is_liked else "🤍"
            if cols[8].button(label, key=f"like_{ticker}"):
                toggle_like(user, ticker)
                st.rerun()
        else:
            cols[8].write("🔒")

    # Графики и статистика
    st.divider()
    if filtered_df.empty:
        st.info("По выбранным фильтрам акции не найдены.")
    else:
        st.subheader("📊 Изменение цен за день")
        chart_data = filtered_df[['Тикер', 'Изменение %']].copy()
        chart_data = chart_data.set_index('Тикер')
        st.bar_chart(chart_data, height=300, use_container_width=True)

        st.divider()
        st.subheader("📈 График цены за период")
        selected_ticker = st.selectbox("Выберите акцию:", options=filtered_df['Тикер'].tolist(), index=0)
        period = st.select_slider("Период:", options=["1mo", "3mo", "6mo", "1y", "2y"], value="3mo")
        if selected_ticker:
            try:
                hist = yf.Ticker(selected_ticker).history(period=period)
                if not hist.empty:
                    hist_close = hist[['Close']].rename(columns={'Close': 'Цена (валюта листинга)'})
                    st.line_chart(hist_close, height=300, use_container_width=True)
                else:
                    st.warning("Нет данных за выбранный период.")
            except Exception as e:
                st.error(f"Ошибка загрузки графика: {e}")

    st.divider()
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("📊 Всего акций", len(filtered_df))
    with col2:
        avg = filtered_df['Изменение %'].mean()
        st.metric("📈 Среднее изменение", f"{avg:.2f}%" if pd.notna(avg) else "—")
    with col3:
        max_change = filtered_df['Изменение %'].max()
        st.metric("🚀 Макс. рост", f"{max_change:.2f}%" if pd.notna(max_change) else "—")
    with col4:
        min_change = filtered_df['Изменение %'].min()
        st.metric("📉 Макс. падение", f"{min_change:.2f}%" if pd.notna(min_change) else "—")

    # Экспорт в Excel
    st.divider()
    st.subheader("📥 Экспорт данных")
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine='xlsxwriter') as writer:
        filtered_df.to_excel(writer, index=False, sheet_name='Акции')
    st.download_button(
        label="📊 Скачать данные в Excel",
        data=buffer.getvalue(),
        file_name=f"stocks_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

# ------------------------------------------------------------
# СТРАНИЦА «МОИ ЛАЙКИ»
# ------------------------------------------------------------
elif page == "❤️ Мои лайки":
    st.subheader("❤️ Ваши лайкнутые акции")
    user = get_current_user()
    if not user:
        st.warning("Войдите в профиль, чтобы видеть свои лайки.")
    else:
        likes = get_user_likes_list(user)
        if not likes:
            st.info("Вы ещё не лайкнули ни одной акции.")
        else:
            liked_df = df[df['Тикер'].isin(likes)]
            if not liked_df.empty:
                st.dataframe(liked_df, use_container_width=True)
            else:
                st.info("Нет данных по лайкнутым акциям.")

# ------------------------------------------------------------
# СТРАНИЦА «РЕКОМЕНДАЦИИ»
# ------------------------------------------------------------
elif page == "🤖 Рекомендации":
    st.subheader("🤖 Персональные рекомендации")
    user = get_current_user()
    if not user:
        st.warning("Войдите в профиль, чтобы получать рекомендации.")
    else:
        user_id = get_current_user_id()
        all_likes = get_all_likes()

        if all_likes.empty:
            st.info("Пока нет данных о лайках. Ставьте лайки, чтобы система могла дать рекомендации.")
        else:
            model_choice = st.radio(
                "Выберите модель рекомендаций:",
                ["Косинусная близость (пользователи)", "SVD (матричная факторизация)"],
                index=1
            )

            if model_choice == "Косинусная близость (пользователи)":
                pivot = all_likes.pivot_table(index='user_id', columns='ticker', values='liked', fill_value=0)
                if user_id not in pivot.index:
                    st.info("Вы ещё не лайкнули ни одной акции.")
                    st.stop()

                sim_matrix = cosine_similarity(pivot.values)
                np.fill_diagonal(sim_matrix, 0)
                user_idx = pivot.index.get_loc(user_id)
                sim_scores = sim_matrix[user_idx]

                similar_users = np.argsort(sim_scores)[::-1]
                similar_users_ids = [
                    pivot.index[index]
                    for index in similar_users
                    if pivot.index[index] != user_id and sim_scores[index] > 0
                ][:3]

                my_likes = set(get_user_likes(user_id))
                recommendations = []
                for sim_user in similar_users_ids:
                    user_likes_set = set(pivot.loc[sim_user][pivot.loc[sim_user] == 1].index)
                    new_likes = user_likes_set - my_likes
                    recommendations.extend(new_likes)

                unique_recs = list(dict.fromkeys(recommendations))
                if not unique_recs:
                    st.info("Похожие пользователи не нашли новых акций для вас.")
                else:
                    rec_df = df[df['Тикер'].isin(unique_recs)]
                    st.write(f"**Найдено {len(rec_df)} акций (косинусная близость):**")
                    st.dataframe(rec_df, use_container_width=True)
                    with st.expander("Кто из похожих пользователей это лайкнул?"):
                        for ticker in unique_recs[:10]:
                            users_list = []
                            for sim_user in similar_users_ids:
                                if pivot.loc[sim_user, ticker] == 1:
                                    name = get_username_by_id(sim_user)
                                    if name:
                                        users_list.append(name)
                            if users_list:
                                st.write(f"**{ticker}**: {', '.join(users_list)}")
            else:
                st.info("🧠 Используем SVD (матричную факторизацию).")
                rec_df = get_svd_recommendations(user_id, df, all_likes, top_n=TOP_N_RECS)
                if rec_df is not None and not rec_df.empty:
                    st.write(f"**SVD рекомендует {len(rec_df)} акций:**")
                    st.dataframe(rec_df, use_container_width=True)
                else:
                    st.info("SVD не нашёл рекомендаций. Попробуйте поставить больше лайков.")

# ------------------------------------------------------------
# СТРАНИЦА «AI АНАЛИТИКА»
# ------------------------------------------------------------
elif page == "🧠 AI Аналитика":
    st.markdown('<span class="ai-note">Слой машинного анализа</span>', unsafe_allow_html=True)
    st.subheader("🧠 AI-анализ акций")
    st.caption("Индикаторы и модельный прогноз используют исторические данные и не являются инвестиционной рекомендацией.")
    user = get_current_user()
    user_likes = get_user_likes_list(user) if user else []

    if not user_likes:
        st.info("👋 Поставьте лайки акциям, чтобы получать персональные рекомендации.")
        cold_recs = get_cold_start_recommendations(filtered_df, top_n=TOP_N_RECS)
        if cold_recs is not None and not cold_recs.empty:
            st.write("🏆 **Популярные акции по динамике, объёму и капитализации:**")
            st.dataframe(
                cold_recs[['Тикер', 'Название', 'Цена', 'Валюта', 'Изменение %', 'Объём', 'Капитализация (млрд)']],
                use_container_width=True,
            )
    else:
        all_likes = get_all_likes()
        item_recs = get_item_based_recommendations(user_likes, all_likes, filtered_df, top_n=TOP_N_RECS)
        if item_recs is not None and not item_recs.empty:
            st.write("🔗 **Акции, которые часто лайкают вместе с вашими:**")
            st.dataframe(
                item_recs[['Тикер', 'Название', 'Цена', 'Валюта', 'Изменение %', 'Сектор']],
                use_container_width=True,
            )
        else:
            st.info("Пока недостаточно данных о лайках других пользователей для персональных рекомендаций.")

    st.divider()
    st.subheader("📊 Анализ отдельной акции")
    analysis_universe = filtered_df if not filtered_df.empty else df
    selected_ticker = st.selectbox(
        "Выберите акцию для анализа:",
        options=analysis_universe['Тикер'].tolist(),
        key="ai_analysis_ticker",
    )
    if selected_ticker:
        price_currency = analysis_universe.loc[
            analysis_universe['Тикер'] == selected_ticker, 'Валюта'
        ].iloc[0]
        signal = cached_technical_signal(selected_ticker)
        momentum = cached_momentum_score(selected_ticker)

        col1, col2 = st.columns(2)
        with col1:
            st.metric("📈 Тренд (SMA)", signal)
        with col2:
            emoji = "🚀" if momentum == "strong_bullish" else "📈" if momentum == "bullish" else "➖" if momentum == "neutral" else "📉"
            st.metric("💪 Момент (динамика)", f"{emoji} {momentum.replace('_', ' ').title()}")

        try:
            hist = yf.Ticker(selected_ticker).history(period='3mo')
            if not hist.empty:
                hist['SMA_20'] = hist['Close'].rolling(20).mean()
                hist['SMA_50'] = hist['Close'].rolling(50).mean()
                st.write("📉 **Цена и скользящие средние (SMA 20/50):**")
                st.line_chart(hist[['Close', 'SMA_20', 'SMA_50']], height=300, use_container_width=True)
            else:
                st.warning("Нет исторических данных для построения графика.")
        except Exception as e:
            st.error(f"Ошибка загрузки графика: {e}")

        st.divider()
        st.subheader("🔮 Модельный прогноз цены на следующий торговый день")
        st.caption("Ridge-регрессия обучается на доходности и технических признаках за 2 года. Ошибка измеряется на отложенном временном отрезке и сравнивается с простым прогнозом «доходность 0%».")
        if st.button("Рассчитать прогноз", key="predict_btn"):
            next_price, change, validation_mae, baseline_mae = predict_next_price(selected_ticker)
            if next_price is not None:
                col1, col2 = st.columns(2)
                with col1:
                    st.metric("📊 Прогноз цены", format_currency(next_price, price_currency))
                with col2:
                    emoji = "🟢" if change > 0 else "🔴"
                    st.metric("📈 Изменение", f"{emoji} {change:.2f}%")
                if validation_mae is not None and baseline_mae is not None:
                    st.caption(
                        f"MAE модели: {validation_mae:.2f} п.п.; "
                        f"MAE прогноза «0%»: {baseline_mae:.2f} п.п. "
                        "за торговый день на отложенных данных."
                    )
                    if validation_mae > baseline_mae:
                        st.warning("На проверочном отрезке модель уступила простому прогнозу «доходность 0%» — относитесь к оценке особенно осторожно.")
            else:
                st.warning("Не удалось построить прогноз: проверьте доступность истории котировок и наличие минимум 180 торговых наблюдений.")

# ------------------------------------------------------------
# БУМАЖНАЯ ТОРГОВЛЯ
# ------------------------------------------------------------
elif page == "💹 Демо-торговля":
    st.subheader("💹 Учебная торговля")
    st.caption(
        "Только виртуальный баланс USD, без реальных денег, брокера и комиссий. "
        "Сделки доступны для акций, котируемых в USD; котировки могут быть задержаны."
    )
    user_id = get_current_user_id()
    if user_id is None:
        st.info("Войдите в профиль в боковой панели, чтобы открыть демо-счёт.")
    else:
        evaluated_count, history_errors = evaluate_pending_predictions(user_id)
        if evaluated_count:
            st.success(
                f"Готово: проверено ожиданий — {evaluated_count}. "
                "Результаты записаны в журнал."
            )
        if history_errors:
            st.warning(
                "Не удалось загрузить историю для проверки: "
                f"{', '.join(sorted(set(history_errors)))}. Повторим при следующем открытии страницы."
            )

        usd_stocks = df[df['Валюта'].str.upper() == 'USD'].copy()
        if usd_stocks.empty:
            st.warning("Сейчас нет акций с котировкой в USD, поэтому сделки временно недоступны.")
        else:
            cash = get_or_create_paper_account(user_id)
            holdings = get_paper_holdings(user_id)
            live_prices = usd_stocks.set_index('Тикер')['Цена']
            if holdings.empty:
                holdings = pd.DataFrame(columns=['ticker', 'shares'])
                holdings['ticker'] = holdings['ticker'].astype(str)
                holdings['shares'] = holdings['shares'].astype(float)
            holdings['market_value'] = (
                holdings['shares'] * holdings['ticker'].map(live_prices)
            )
            current_positions_value = holdings['market_value'].sum(min_count=1)
            current_positions_value = (
                float(current_positions_value) if pd.notna(current_positions_value) else 0.0
            )
            current_portfolio_value = cash + current_positions_value
            current_shares = dict(zip(holdings['ticker'], holdings['shares']))

            with st.form("paper_trade_form"):
                ticker = st.selectbox(
                    "Акция (котировка в USD)",
                    options=usd_stocks['Тикер'].tolist(),
                    format_func=lambda value: (
                        f"{value} — "
                        f"{usd_stocks.loc[usd_stocks['Тикер'] == value, 'Название'].iloc[0]}"
                    ),
                )
                trade_side = st.radio("Операция", ["Купить", "Продать"], horizontal=True)
                shares = st.number_input(
                    "Количество акций",
                    min_value=0.000001,
                    value=1.0,
                    step=1.0,
                    format="%.6f",
                )
                selected_price = float(
                    usd_stocks.loc[usd_stocks['Тикер'] == ticker, 'Цена'].iloc[0]
                )
                st.write(f"Последняя доступная цена: **{format_currency(selected_price, 'USD')}**")
                trade_value = float(shares) * selected_price
                if trade_side == "Купить":
                    st.caption(
                        f"Короткая проверка перед решением — это тренировка, не экзамен. "
                        f"Результат сверим через {TRADING_LEARNING_HORIZON} торговых дней."
                    )
                    expected_label = st.radio(
                        f"Как, по-твоему, изменится цена через {TRADING_LEARNING_HORIZON} торговых дней?",
                        ["Вырастет", "Снизится", "Останется примерно на том же уровне"],
                    )
                    expected_direction = {
                        "Вырастет": "UP",
                        "Снизится": "DOWN",
                        "Останется примерно на том же уровне": "FLAT",
                    }[expected_label]
                    rationale = st.text_area(
                        "Почему ты рассматриваешь эту покупку?",
                        placeholder="Например: изучил компанию и хочу проверить свою гипотезу.",
                        max_chars=500,
                    )
                    risk_note = st.text_area(
                        "Что может пойти не так?",
                        placeholder="Например: цена может упасть, а я могу потерять часть вложенной суммы.",
                        max_chars=500,
                    )
                    current_ticker_value = (
                        float(current_shares.get(ticker, 0.0)) * selected_price
                    )
                    post_trade_weight = (
                        (current_ticker_value + trade_value) / current_portfolio_value
                        if current_portfolio_value > 0 else 0
                    )
                    if trade_value > current_portfolio_value * 0.10:
                        st.warning(
                            f"Размер сделки — около {trade_value / current_portfolio_value:.0%} "
                            "оценки портфеля. Подумай, какую сумму ты готов увидеть "
                            "в просадке. Это учебное предупреждение, а не запрет."
                        )
                    if post_trade_weight > 0.25:
                        st.warning(
                            f"После покупки эта акция составит около {post_trade_weight:.0%} "
                            "оценки портфеля. Высокая доля одного актива может усилить "
                            "влияние его падения на весь портфель."
                        )
                else:
                    expected_direction = None
                    rationale = ""
                    risk_note = ""
                submitted = st.form_submit_button("Подтвердить демо-сделку")

            if submitted:
                try:
                    cash = execute_paper_trade(
                        user_id=user_id,
                        ticker=ticker,
                        side='BUY' if trade_side == "Купить" else 'SELL',
                        shares=float(shares),
                        price_usd=selected_price,
                        rationale=rationale,
                        risk_note=risk_note,
                        expected_direction=expected_direction,
                    )
                    st.success(
                        f"Демо-сделка выполнена: {trade_side.lower()} {shares:g} "
                        f"{ticker} по {format_currency(selected_price, 'USD')}. "
                        f"Остаток: {format_currency(cash, 'USD')}."
                    )
                except ValueError as error:
                    st.error(str(error))

            holdings = get_paper_holdings(user_id)
            if not holdings.empty:
                latest_prices = usd_stocks.set_index('Тикер')['Цена']
                holdings['Цена (USD)'] = holdings['ticker'].map(latest_prices)
                holdings['Стоимость (USD)'] = holdings['shares'] * holdings['Цена (USD)']
                portfolio_market_value = holdings['Стоимость (USD)'].sum(min_count=1)
                total_value = cash + portfolio_market_value if pd.notna(portfolio_market_value) else None
            else:
                holdings['Цена (USD)'] = pd.Series(dtype=float)
                holdings['Стоимость (USD)'] = pd.Series(dtype=float)
                portfolio_market_value = 0.0
                total_value = cash

            metric_cash, metric_stocks, metric_total = st.columns(3)
            metric_cash.metric("Свободные средства", format_currency(cash, 'USD'))
            metric_stocks.metric(
                "Стоимость акций",
                format_currency(portfolio_market_value, 'USD')
                if pd.notna(portfolio_market_value) else "Нет котировок",
            )
            metric_total.metric(
                "Оценка портфеля",
                format_currency(total_value, 'USD') if total_value is not None else "Неполная оценка",
            )

            st.divider()
            st.subheader("Портфель")
            if holdings.empty:
                st.info("Пока нет акций. Выберите USD-котировку выше, чтобы совершить первую демо-сделку.")
            else:
                holdings_view = holdings.rename(columns={'ticker': 'Тикер', 'shares': 'Количество'})
                st.dataframe(
                    holdings_view[['Тикер', 'Количество', 'Цена (USD)', 'Стоимость (USD)']],
                    use_container_width=True,
                    hide_index=True,
                )

            st.divider()
            st.subheader("Журнал решений и результатов")
            trade_history = get_paper_trade_history(user_id)
            if trade_history.empty:
                st.info("История сделок появится здесь после первой операции.")
            else:
                trade_history['side'] = trade_history['side'].map({'BUY': 'Покупка', 'SELL': 'Продажа'})
                trade_history['price_usd'] = trade_history['price_usd'].map(
                    lambda value: format_currency(value, 'USD')
                )
                trade_history['shares'] = trade_history['shares'].map(lambda value: f"{value:g}")
                trade_history['rationale'] = trade_history['rationale'].fillna('—')
                trade_history['risk_note'] = trade_history['risk_note'].fillna('—')
                has_prediction = trade_history['expected_direction'].notna()
                direction_labels = {'UP': 'Рост', 'DOWN': 'Снижение', 'FLAT': 'Без изменений'}
                trade_history['expected_direction'] = (
                    trade_history['expected_direction'].map(direction_labels).fillna('—')
                )
                trade_history['outcome_direction'] = (
                    trade_history['outcome_direction'].map(direction_labels).fillna('')
                )
                trade_history['outcome_change_pct'] = trade_history['outcome_change_pct'].map(
                    lambda value: f"{value:+.2f}%" if pd.notna(value) else ''
                )
                trade_history['outcome_price'] = trade_history['outcome_price'].map(
                    lambda value: format_currency(value, 'USD') if pd.notna(value) else ''
                )
                trade_history['outcome_correct'] = trade_history['outcome_correct'].map(
                    {1: 'Ожидание совпало', 0: 'Ожидание не совпало'}
                ).fillna('—')
                waiting_for_result = has_prediction & trade_history['outcome_date'].isna()
                trade_history.loc[waiting_for_result, 'outcome_correct'] = 'Ожидаем 5 торговых дней'
                trade_history = trade_history.rename(columns={
                    'ticker': 'Тикер',
                    'side': 'Операция',
                    'shares': 'Количество',
                    'price_usd': 'Цена за акцию',
                    'rationale': 'Причина покупки',
                    'risk_note': 'Замеченный риск',
                    'expected_direction': 'Ожидание',
                    'outcome_direction': 'Факт',
                    'outcome_change_pct': 'Изменение',
                    'outcome_price': 'Цена через 5 дней',
                    'outcome_correct': 'Разбор',
                    'created_at': 'Время (UTC)',
                    'outcome_date': 'Дата проверки',
                })
                completed = trade_history[trade_history['Дата проверки'].notna()]
                if not completed.empty:
                    correct_count = int((completed['Разбор'] == 'Ожидание совпало').sum())
                    st.metric(
                        "Совпавшие ожидания",
                        f"{correct_count} из {len(completed)} проверенных",
                    )
                st.dataframe(
                    trade_history[
                        [
                            'Тикер',
                            'Операция',
                            'Количество',
                            'Цена за акцию',
                            'Ожидание',
                            'Причина покупки',
                            'Замеченный риск',
                            'Факт',
                            'Изменение',
                            'Цена через 5 дней',
                            'Дата проверки',
                            'Разбор',
                            'Время (UTC)',
                        ]
                    ],
                    use_container_width=True,
                    hide_index=True,
                )