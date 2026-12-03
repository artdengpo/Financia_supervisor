"""Загрузка котировок и базовой информации об акциях из Yahoo Finance."""

import logging

import pandas as pd
import yfinance as yf


LOGGER = logging.getLogger(__name__)
STOCK_COLUMNS = [
    'Тикер',
    'Название',
    'Страна',
    'Регион',
    'Сектор',
    'Цена',
    'Валюта',
    'Изменение %',
    'Объём',
    'Капитализация (млрд)',
]


def load_stock_data(tickers_dict):
    """Возвращает доступные котировки; ошибки отдельных тикеров не прерывают загрузку."""
    data = []
    for ticker, meta in tickers_dict.items():
        try:
            stock = yf.Ticker(ticker)
            info = stock.info
            history = stock.history(period='5d')
            closes = history['Close'].dropna() if not history.empty else pd.Series(dtype=float)

            price = info.get('regularMarketPrice') or info.get('currentPrice')
            if price is None and not closes.empty:
                price = closes.iloc[-1]

            change = info.get('regularMarketChangePercent')
            if change is None and len(closes) >= 2 and closes.iloc[-2] != 0:
                change = ((closes.iloc[-1] - closes.iloc[-2]) / closes.iloc[-2]) * 100

            if price is None or change is None or pd.isna(price) or pd.isna(change):
                LOGGER.warning("Нет актуальной цены или изменения для %s", ticker)
                continue

            market_cap = info.get('marketCap')
            data.append({
                'Тикер': ticker,
                'Название': meta['name'],
                'Страна': meta['country'],
                'Регион': meta['region'],
                'Сектор': info.get('sector') or 'N/A',
                'Цена': round(float(price), 2),
                'Валюта': info.get('currency') or 'N/A',
                'Изменение %': round(float(change), 2),
                'Объём': info.get('volume'),
                'Капитализация (млрд)': round(market_cap / 1e9, 2) if market_cap else None,
            })
        except Exception:
            LOGGER.exception("Не удалось загрузить данные для %s", ticker)

    return pd.DataFrame(data, columns=STOCK_COLUMNS)