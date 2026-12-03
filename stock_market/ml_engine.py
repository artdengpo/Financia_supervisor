# ml_engine.py
# ML-движок: рекомендации, технические сигналы, прогнозы

import pandas as pd
import numpy as np
import yfinance as yf
import logging
from config import SVD_N_FACTORS, SVD_N_EPOCHS, SVD_LR, SVD_REG
from surprise import SVD, Dataset, Reader
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


LOGGER = logging.getLogger(__name__)

# ------------------------------------------------------------
# Прогноз цены
# ------------------------------------------------------------
def predict_next_price(ticker):
    """Оценивает доходность следующей сессии по прошлым рыночным признакам.

    Возвращает цену, процентное изменение и MAE на отложенном временном отрезке
    для модели и прогноза «доходность 0%» (в процентных пунктах). None означает
    нехватку данных.
    """
    try:
        history = yf.Ticker(ticker).history(period='2y')
        if history.empty or 'Close' not in history:
            return None, None, None, None

        close = history['Close'].astype(float).replace([np.inf, -np.inf], np.nan)
        close = close.where(close > 0)
        if 'Volume' in history:
            volume = history['Volume'].astype(float).reindex(close.index)
        else:
            volume = pd.Series(0.0, index=close.index)

        returns = close.pct_change()
        features = pd.DataFrame(index=close.index)
        features['return_1d'] = returns
        features['return_5d'] = close.pct_change(5)
        features['return_20d'] = close.pct_change(20)
        features['volatility_20d'] = returns.rolling(20).std()
        features['sma_gap_20d'] = close / close.rolling(20).mean() - 1
        features['sma_gap_50d'] = close / close.rolling(50).mean() - 1
        volume_mean = volume.rolling(20).mean()
        features['volume_change_5d'] = volume.pct_change(5)
        features['volume_vs_20d'] = volume / volume_mean - 1
        features[['volume_change_5d', 'volume_vs_20d']] = (
            features[['volume_change_5d', 'volume_vs_20d']]
            .replace([np.inf, -np.inf], np.nan)
            .fillna(0)
        )

        target = close.shift(-1) / close - 1
        dataset = features.replace([np.inf, -np.inf], np.nan).copy()
        dataset['target'] = target
        dataset = dataset.dropna()
        if len(dataset) < 180:
            return None, None, None, None

        feature_columns = features.columns.tolist()
        split_at = int(len(dataset) * 0.8)
        if split_at < 140 or len(dataset) - split_at < 30:
            return None, None, None, None

        # Purge the boundary row: its target uses the first validation close.
        train = dataset.iloc[:split_at - 1]
        validation = dataset.iloc[split_at:]
        model = make_pipeline(StandardScaler(), Ridge(alpha=10.0))
        model.fit(train[feature_columns], train['target'])

        validation_predictions = model.predict(validation[feature_columns])
        validation_mae = mean_absolute_error(validation['target'], validation_predictions) * 100
        baseline_mae = mean_absolute_error(
            validation['target'],
            np.zeros(len(validation)),
        ) * 100

        model.fit(dataset[feature_columns], dataset['target'])
        latest_features = features.replace([np.inf, -np.inf], np.nan).dropna().iloc[[-1]]
        predicted_return = float(model.predict(latest_features[feature_columns])[0])
        last_price = float(close.dropna().iloc[-1])
        next_price = last_price * (1 + predicted_return)

        if not np.isfinite(next_price) or next_price <= 0:
            return None, None, validation_mae, baseline_mae
        return next_price, predicted_return * 100, validation_mae, baseline_mae
    except Exception:
        LOGGER.exception("Не удалось построить прогноз для %s", ticker)
        return None, None, None, None

# ------------------------------------------------------------
# Технические индикаторы
# ------------------------------------------------------------
def calculate_momentum_score(stock_data):
    """Оценка момента (силы движения) акции."""
    try:
        hist = yf.Ticker(stock_data).history(period='1mo')
        if len(hist) < 20:
            return 'neutral'

        recent_5 = hist['Close'].pct_change().tail(5).mean()
        recent_20 = hist['Close'].pct_change().tail(20).mean()

        if recent_5 > 0.02 and recent_20 > 0.01:
            return 'strong_bullish'
        elif recent_5 > 0.005 and recent_20 > 0:
            return 'bullish'
        elif recent_5 < -0.02 and recent_20 < -0.01:
            return 'bearish'
        elif recent_5 < -0.005 and recent_20 < 0:
            return 'strong_bearish'
        else:
            return 'neutral'
    except:
        return 'neutral'

def get_technical_signal(ticker):
    """Сигнал по скользящим средним (SMA 20 и SMA 50)."""
    try:
        hist = yf.Ticker(ticker).history(period='3mo')
        if len(hist) < 50:
            return 'Нет данных'

        sma_20 = hist['Close'].rolling(20).mean().iloc[-1]
        sma_50 = hist['Close'].rolling(50).mean().iloc[-1]

        if sma_20 > sma_50:
            return '🟢 Бычий (рост)'
        elif sma_20 < sma_50:
            return '🔴 Медвежий (падение)'
        else:
            return '⚪ Нейтральный'
    except:
        return 'Ошибка'

# ------------------------------------------------------------
# Рекомендации
# ------------------------------------------------------------
def get_cold_start_recommendations(df, top_n=5):
    """Рекомендации для новых пользователей (без лайков)."""
    if df.empty:
        return df

    df_clean = df.copy()
    df_clean['Изменение %'] = df_clean['Изменение %'].fillna(0)
    df_clean['Объём'] = df_clean['Объём'].fillna(0)
    df_clean['Капитализация (млрд)'] = df_clean['Капитализация (млрд)'].fillna(0)

    features = ['Изменение %', 'Объём', 'Капитализация (млрд)']
    normalized = df_clean[features].apply(
        lambda column: (column - column.min()) / (column.max() - column.min())
        if column.max() != column.min() else 0
    )
    df_clean['Score'] = (
        normalized['Изменение %'] * 0.5 +
        normalized['Объём'] * 0.3 +
        normalized['Капитализация (млрд)'] * 0.2
    )

    return df_clean.sort_values(by='Score', ascending=False).head(top_n)

def get_item_based_recommendations(user_likes, all_likes_df, df, top_n=5):
    """Item-Based Collaborative Filtering."""
    if not user_likes or all_likes_df.empty:
        return None

    likes_filtered = all_likes_df[all_likes_df['liked'] == 1]
    if likes_filtered.empty:
        return None

    pivot = likes_filtered.pivot_table(index='user_id', columns='ticker', values='liked', fill_value=0)
    item_sim = cosine_similarity(pivot.T)
    item_sim_df = pd.DataFrame(item_sim, index=pivot.columns, columns=pivot.columns)

    similar_stocks = {}
    for ticker in user_likes:
        if ticker in item_sim_df.index:
            sim_series = item_sim_df[ticker].sort_values(ascending=False)
            for rec_ticker, score in sim_series.items():
                if rec_ticker != ticker and rec_ticker not in user_likes:
                    similar_stocks[rec_ticker] = similar_stocks.get(rec_ticker, 0) + score

    if not similar_stocks:
        return None

    sorted_recs = sorted(similar_stocks.items(), key=lambda x: x[1], reverse=True)
    top_tickers = [ticker for ticker, _ in sorted_recs[:top_n]]
    return df[df['Тикер'].isin(top_tickers)]

def get_svd_recommendations(user_id, df, all_likes, top_n=5):
    """Рекомендации на основе SVD (матричная факторизация)."""
    if all_likes.empty:
        return None

    if 'user_id' not in all_likes.columns or 'ticker' not in all_likes.columns or 'liked' not in all_likes.columns:
        return None

    all_tickers = df['Тикер'].unique()
    ticker_to_id = {ticker: i for i, ticker in enumerate(all_tickers)}

    data_for_surprise = all_likes.copy()
    data_for_surprise['ticker_id'] = data_for_surprise['ticker'].map(ticker_to_id)
    data_for_surprise = data_for_surprise.dropna(subset=['ticker_id'])

    if data_for_surprise.empty:
        return None

    reader = Reader(rating_scale=(0, 1))
    dataset = Dataset.load_from_df(data_for_surprise[['user_id', 'ticker_id', 'liked']], reader)
    trainset = dataset.build_full_trainset()

    algo = SVD(
        n_factors=SVD_N_FACTORS,
        n_epochs=SVD_N_EPOCHS,
        lr_all=SVD_LR,
        reg_all=SVD_REG
    )
    algo.fit(trainset)

    user_likes = set(all_likes[all_likes['user_id'] == user_id]['ticker'])
    if not user_likes:
        return None
    candidates = [ticker for ticker in all_tickers if ticker not in user_likes]

    predictions = []
    for ticker in candidates:
        ticker_id = ticker_to_id.get(ticker)
        if ticker_id is not None:
            pred = algo.predict(user_id, ticker_id).est
            predictions.append((ticker, pred))

    predictions.sort(key=lambda x: x[1], reverse=True)
    top_tickers = [ticker for ticker, _ in predictions[:top_n]]

    return df[df['Тикер'].isin(top_tickers)]