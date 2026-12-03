"""Local HTTP server and JSON API for the Financia Supervisor web interface."""

import json
import logging
import math
import secrets
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pandas as pd
import yfinance as yf

from config import (
    CACHE_TTL,
    FLAT_RETURN_THRESHOLD_PCT,
    PAPER_TRADING_STARTING_CASH_USD,
    TICKERS,
    TRADING_LEARNING_HORIZON,
)
from data_loader import load_stock_data
from database import (
    add_like,
    execute_paper_trade,
    get_or_create_paper_account,
    get_or_create_user,
    get_paper_holdings,
    get_paper_trade_history,
    get_pending_paper_predictions,
    get_user_likes,
    record_paper_trade_outcome,
    remove_like,
)
from ml_engine import get_technical_signal, predict_next_price


LOGGER = logging.getLogger("financia")
ROOT = Path(__file__).resolve().parent
WEB_ROOT = ROOT / "web"
SESSION_TOKENS = {}
SESSION_LOCK = threading.Lock()
MARKET_CACHE = {"expires_at": 0.0, "rows": None}
MARKET_LOCK = threading.Lock()
MARKET_REFRESHING = False
HISTORY_CACHE = {}
HISTORY_LOCK = threading.Lock()
HISTORY_TTL_SECONDS = 300


def json_safe(value):
    """Convert pandas and numpy values into JSON-safe Python primitives."""
    if value is None:
        return None
    if hasattr(value, "item"):
        value = value.item()
    if pd.isna(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def records_from_frame(frame):
    return [
        {str(key): json_safe(value) for key, value in row.items()}
        for row in frame.to_dict(orient="records")
    ]


def get_market_rows(force_refresh=False):
    global MARKET_REFRESHING
    with MARKET_LOCK:
        now = time.monotonic()
        is_fresh = (
            MARKET_CACHE["rows"] is not None
            and MARKET_CACHE["expires_at"] > now
        )
        if (force_refresh or not is_fresh) and not MARKET_REFRESHING:
            MARKET_REFRESHING = True
            threading.Thread(
                target=refresh_market_cache,
                daemon=True,
                name="market-refresh",
            ).start()
        return {
            "rows": MARKET_CACHE["rows"] or fallback_market_rows(),
            "loading": MARKET_REFRESHING,
        }


def fallback_market_rows():
    return [
        {
            "ticker": ticker,
            "name": meta["name"],
            "country": meta["country"],
            "region": meta["region"],
            "sector": "—",
            "price": None,
            "currency": "USD",
            "change_pct": None,
            "volume": None,
            "market_cap_bn": None,
        }
        for ticker, meta in TICKERS.items()
    ]


def refresh_market_cache():
    global MARKET_REFRESHING
    try:
        frame = load_stock_data(TICKERS)
        rows = []
        for row in records_from_frame(frame):
            rows.append({
                "ticker": row["Тикер"],
                "name": row["Название"],
                "country": row["Страна"],
                "region": row["Регион"],
                "sector": row["Сектор"],
                "price": row["Цена"],
                "currency": row["Валюта"],
                "change_pct": row["Изменение %"],
                "volume": row["Объём"],
                "market_cap_bn": row["Капитализация (млрд)"],
            })
        with MARKET_LOCK:
            if rows:
                MARKET_CACHE.update(
                    rows=rows,
                    expires_at=time.monotonic() + CACHE_TTL,
                )
            else:
                MARKET_CACHE["expires_at"] = time.monotonic() + 30
    except Exception:
        LOGGER.exception("Could not refresh market quotes")
        with MARKET_LOCK:
            MARKET_CACHE["expires_at"] = time.monotonic() + 30
    finally:
        with MARKET_LOCK:
            MARKET_REFRESHING = False


def get_price_history(ticker, period):
    periods = {
        "1D": ("1d", "5m"),
        "1W": ("5d", "30m"),
        "1M": ("1mo", "1d"),
        "3M": ("3mo", "1d"),
        "1Y": ("1y", "1d"),
        "5Y": ("5y", "1wk"),
    }
    if period not in periods:
        raise ValueError("Неизвестный период графика.")
    if ticker not in TICKERS:
        raise ValueError("Акция не найдена.")

    cache_key = (ticker, period)
    with HISTORY_LOCK:
        cached = HISTORY_CACHE.get(cache_key)
        if cached and cached[0] > time.monotonic():
            return cached[1]

    history_period, interval = periods[period]
    frame = yf.Ticker(ticker).history(period=history_period, interval=interval)
    if frame.empty:
        raise RuntimeError(f"Для {ticker} сейчас нет доступных котировок.")

    points = []
    for timestamp, row in frame.iterrows():
        close = json_safe(row.get("Close"))
        if close is None or close <= 0:
            continue
        points.append({
            "time": int(timestamp.timestamp()),
            "open": json_safe(row.get("Open")),
            "high": json_safe(row.get("High")),
            "low": json_safe(row.get("Low")),
            "close": close,
            "volume": json_safe(row.get("Volume")),
        })

    if not points:
        raise RuntimeError(f"Для {ticker} нет корректных котировок.")
    with HISTORY_LOCK:
        HISTORY_CACHE[cache_key] = (
            time.monotonic() + HISTORY_TTL_SECONDS,
            points,
        )
    return points


def evaluate_pending_predictions(user_id):
    pending = get_pending_paper_predictions(user_id)
    evaluated = 0
    errors = []
    histories = {}

    for prediction in pending.itertuples(index=False):
        if prediction.ticker not in histories:
            try:
                history = yf.Ticker(prediction.ticker).history(period="2y")
                histories[prediction.ticker] = (
                    history["Close"].dropna()
                    if not history.empty and "Close" in history
                    else pd.Series(dtype=float)
                )
            except Exception:
                LOGGER.exception(
                    "Could not load outcome history for %s",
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
            trade_time = trade_time.tz_localize("UTC")
        if closes.index.tz is not None:
            entry_date = trade_time.tz_convert(closes.index.tz).date()
        else:
            entry_date = trade_time.date()
        future_closes = closes[closes.index.date > entry_date]
        if len(future_closes) < TRADING_LEARNING_HORIZON:
            continue

        outcome_price = float(future_closes.iloc[TRADING_LEARNING_HORIZON - 1])
        change_pct = (outcome_price / float(prediction.price_usd) - 1) * 100
        if change_pct > FLAT_RETURN_THRESHOLD_PCT:
            direction = "UP"
        elif change_pct < -FLAT_RETURN_THRESHOLD_PCT:
            direction = "DOWN"
        else:
            direction = "FLAT"

        outcome_date = future_closes.index[
            TRADING_LEARNING_HORIZON - 1
        ].strftime("%Y-%m-%d")
        if record_paper_trade_outcome(
            user_id=user_id,
            trade_id=prediction.id,
            outcome_price=outcome_price,
            outcome_change_pct=change_pct,
            outcome_direction=direction,
            outcome_date=outcome_date,
            outcome_correct=prediction.expected_direction == direction,
        ):
            evaluated += 1
    return evaluated, sorted(set(errors))


class FinanceHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB_ROOT), **kwargs)

    def log_message(self, format_string, *args):
        LOGGER.info("%s - %s", self.address_string(), format_string % args)

    def send_json(self, payload, status=200):
        encoded = json.dumps(payload, ensure_ascii=False, default=json_safe).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def read_json(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as error:
            raise ValueError("Некорректный размер запроса.") from error
        if length <= 0 or length > 32_768:
            raise ValueError("Пустой запрос или слишком большой объём данных.")
        try:
            return json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ValueError("Не удалось прочитать данные формы.") from error

    def get_user_id(self):
        authorization = self.headers.get("Authorization", "")
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token:
            return None
        with SESSION_LOCK:
            return SESSION_TOKENS.get(token)

    def require_user(self):
        user_id = self.get_user_id()
        if user_id is None:
            self.send_json({"error": "Войди в профиль, чтобы продолжить."}, 401)
        return user_id

    def do_GET(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        try:
            if parsed.path == "/api/health":
                self.send_json({"ok": True, "version": "0.4.0-dev"})
                return
            if parsed.path == "/api/me":
                user_id = self.require_user()
                if user_id is not None:
                    self.send_json({"id": user_id})
                return
            if parsed.path == "/api/stocks":
                snapshot = get_market_rows(
                    force_refresh=query.get("refresh") == ["1"]
                )
                self.send_json({
                    "stocks": snapshot["rows"],
                    "loading": snapshot["loading"],
                    "updated_at": time.time(),
                })
                return
            if parsed.path == "/api/history":
                ticker = query.get("ticker", [""])[0].upper()
                period = query.get("period", ["1M"])[0].upper()
                self.send_json({
                    "ticker": ticker,
                    "period": period,
                    "points": get_price_history(ticker, period),
                })
                return
            if parsed.path == "/api/account":
                user_id = self.require_user()
                if user_id is None:
                    return
                cash = get_or_create_paper_account(user_id)
                quotes = {
                    row["ticker"]: row
                    for row in get_market_rows()["rows"]
                }
                holdings = records_from_frame(get_paper_holdings(user_id))
                positions = []
                positions_value = 0.0
                for holding in holdings:
                    quote = quotes.get(holding["ticker"])
                    price = quote["price"] if quote else None
                    value = (
                        float(holding["shares"]) * float(price)
                        if price is not None
                        else None
                    )
                    if value is not None:
                        positions_value += value
                    positions.append({
                        **holding,
                        "price": price,
                        "market_value": value,
                        "name": quote["name"] if quote else holding["ticker"],
                    })
                self.send_json({
                    "cash": cash,
                    "positions": positions,
                    "positions_value": positions_value,
                    "total_value": cash + positions_value,
                    "starting_cash": PAPER_TRADING_STARTING_CASH_USD,
                })
                return
            if parsed.path == "/api/favorites":
                user_id = self.require_user()
                if user_id is not None:
                    self.send_json({"tickers": get_user_likes(user_id)})
                return
            if parsed.path == "/api/journal":
                user_id = self.require_user()
                if user_id is None:
                    return
                evaluated, errors = evaluate_pending_predictions(user_id)
                history = get_paper_trade_history(user_id)
                self.send_json({
                    "trades": records_from_frame(history),
                    "evaluated": evaluated,
                    "errors": errors,
                })
                return
            if parsed.path == "/api/analysis":
                ticker = query.get("ticker", [""])[0].upper()
                if ticker not in TICKERS:
                    raise ValueError("Акция не найдена.")
                next_price, change, model_mae, baseline_mae = predict_next_price(ticker)
                self.send_json({
                    "ticker": ticker,
                    "technical_signal": get_technical_signal(ticker),
                    "predicted_price": json_safe(next_price),
                    "predicted_change_pct": json_safe(change),
                    "model_mae_pct": json_safe(model_mae),
                    "baseline_mae_pct": json_safe(baseline_mae),
                })
                return
            if parsed.path.startswith("/api/"):
                self.send_json({"error": "Адрес API не найден."}, 404)
                return
            if parsed.path == "/":
                self.path = "/index.html"
            super().do_GET()
        except ValueError as error:
            self.send_json({"error": str(error)}, 400)
        except Exception:
            LOGGER.exception("GET %s failed", parsed.path)
            self.send_json(
                {"error": "Не удалось выполнить запрос. Попробуй ещё раз позже."},
                502,
            )

    def do_POST(self):
        parsed = urlparse(self.path)
        try:
            body = self.read_json()
            if not isinstance(body, dict):
                raise ValueError("Ожидались данные формы в формате JSON-объекта.")
            if parsed.path == "/api/login":
                username = body.get("username", "")
                username = username.strip() if isinstance(username, str) else ""
                if not username or len(username) > 30:
                    raise ValueError("Имя должно содержать от 1 до 30 символов.")
                user_id = get_or_create_user(username)
                token = secrets.token_urlsafe(32)
                with SESSION_LOCK:
                    SESSION_TOKENS[token] = user_id
                self.send_json({
                    "token": token,
                    "user": {"id": user_id, "username": username},
                })
                return

            user_id = self.require_user()
            if user_id is None:
                return

            if parsed.path == "/api/logout":
                authorization = self.headers.get("Authorization", "")
                _, _, token = authorization.partition(" ")
                with SESSION_LOCK:
                    SESSION_TOKENS.pop(token, None)
                self.send_json({"ok": True})
                return
            if parsed.path == "/api/favorites":
                ticker = body.get("ticker", "").upper()
                if ticker not in TICKERS:
                    raise ValueError("Акция не найдена.")
                if body.get("favorite") is True:
                    add_like(user_id, ticker)
                elif body.get("favorite") is False:
                    remove_like(user_id, ticker)
                else:
                    raise ValueError("Не указано состояние избранного.")
                self.send_json({"tickers": get_user_likes(user_id)})
                return
            if parsed.path == "/api/trades":
                ticker = body.get("ticker", "").upper()
                side = body.get("side")
                quote = next(
                    (row for row in get_market_rows()["rows"] if row["ticker"] == ticker),
                    None,
                )
                if quote is None or quote["price"] is None:
                    raise ValueError("Котировки ещё загружаются. Попробуй через пару секунд.")
                if quote["currency"] != "USD":
                    raise ValueError("Для демо-сделок нужны доступные котировки в USD.")
                try:
                    shares = float(body.get("shares"))
                except (TypeError, ValueError) as error:
                    raise ValueError("Укажи корректное количество акций.") from error
                if not math.isfinite(shares) or shares <= 0:
                    raise ValueError("Количество акций должно быть больше нуля.")
                cash = execute_paper_trade(
                    user_id=user_id,
                    ticker=ticker,
                    side=side,
                    shares=shares,
                    price_usd=float(quote["price"]),
                    rationale=body.get("rationale", ""),
                    risk_note=body.get("risk_note", ""),
                    expected_direction=body.get("expected_direction"),
                )
                self.send_json({"ok": True, "cash": cash})
                return
            self.send_json({"error": "Адрес API не найден."}, 404)
        except ValueError as error:
            self.send_json({"error": str(error)}, 400)
        except Exception:
            LOGGER.exception("POST %s failed", parsed.path)
            self.send_json(
                {"error": "Не удалось выполнить запрос. Проверь данные и попробуй снова."},
                502,
            )

    def do_HEAD(self):
        if self.path.startswith("/api/"):
            self.send_json({"error": "Метод не поддерживается."}, 405)
            return
        if self.path == "/":
            self.path = "/index.html"
        super().do_HEAD()


class FinanceServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    server = FinanceServer(("127.0.0.1", 8502), FinanceHandler)
    get_market_rows()
    print("Financia Supervisor открыт: http://localhost:8502")
    print("Локальная версия. Для остановки нажми Ctrl+C.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nСервер остановлен.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
