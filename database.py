# database.py
# Работа с базой данных SQLite (пользователи, лайки)

import sqlite3
import pandas as pd
from contextlib import contextmanager
from pathlib import Path
import math
from config import DB_NAME
from config import PAPER_TRADING_STARTING_CASH_USD

@contextmanager
def get_connection():
    conn = sqlite3.connect(Path(__file__).resolve().with_name(DB_NAME))
    try:
        yield conn
    finally:
        conn.close()

def init_db():
    with get_connection() as conn:
        c = conn.cursor()
        c.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE
            )
        ''')
        c.execute('''
            CREATE TABLE IF NOT EXISTS likes (
                user_id INTEGER,
                ticker TEXT,
                liked INTEGER DEFAULT 1,
                PRIMARY KEY (user_id, ticker),
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        ''')
        c.execute('''
            CREATE TABLE IF NOT EXISTS paper_accounts (
                user_id INTEGER PRIMARY KEY,
                cash_usd REAL NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        ''')
        c.execute('''
            CREATE TABLE IF NOT EXISTS paper_trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                ticker TEXT NOT NULL,
                side TEXT NOT NULL CHECK (side IN ('BUY', 'SELL')),
                shares REAL NOT NULL CHECK (shares > 0),
                price_usd REAL NOT NULL CHECK (price_usd > 0),
                rationale TEXT,
                risk_note TEXT,
                expected_direction TEXT,
                outcome_price REAL,
                outcome_change_pct REAL,
                outcome_direction TEXT,
                outcome_correct INTEGER,
                outcome_date TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        ''')
        trade_columns = {
            row[1] for row in c.execute("PRAGMA table_info(paper_trades)").fetchall()
        }
        if 'rationale' not in trade_columns:
            c.execute("ALTER TABLE paper_trades ADD COLUMN rationale TEXT")
        if 'risk_note' not in trade_columns:
            c.execute("ALTER TABLE paper_trades ADD COLUMN risk_note TEXT")
        for column, definition in (
            ('expected_direction', 'TEXT'),
            ('outcome_price', 'REAL'),
            ('outcome_change_pct', 'REAL'),
            ('outcome_direction', 'TEXT'),
            ('outcome_correct', 'INTEGER'),
            ('outcome_date', 'TEXT'),
        ):
            if column not in trade_columns:
                c.execute(f"ALTER TABLE paper_trades ADD COLUMN {column} {definition}")
        conn.commit()

def get_or_create_user(username):
    with get_connection() as conn:
        c = conn.cursor()
        c.execute("SELECT id FROM users WHERE username = ?", (username,))
        row = c.fetchone()
        if row:
            return row[0]
        else:
            c.execute("INSERT INTO users (username) VALUES (?)", (username,))
            conn.commit()
            return c.lastrowid

def get_username_by_id(user_id):
    with get_connection() as conn:
        c = conn.cursor()
        c.execute("SELECT username FROM users WHERE id = ?", (user_id,))
        row = c.fetchone()
        return row[0] if row else None

def add_like(user_id, ticker, liked=1):
    with get_connection() as conn:
        c = conn.cursor()
        c.execute('''
            INSERT INTO likes (user_id, ticker, liked)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id, ticker) DO UPDATE SET liked = ?
        ''', (user_id, ticker, liked, liked))
        conn.commit()

def remove_like(user_id, ticker):
    with get_connection() as conn:
        c = conn.cursor()
        c.execute("DELETE FROM likes WHERE user_id = ? AND ticker = ?", (user_id, ticker))
        conn.commit()

def get_user_likes(user_id):
    with get_connection() as conn:
        c = conn.cursor()
        c.execute("SELECT ticker FROM likes WHERE user_id = ? AND liked = 1", (user_id,))
        return [row[0] for row in c.fetchall()]

def get_all_likes():
    with get_connection() as conn:
        return pd.read_sql_query("SELECT user_id, ticker, liked FROM likes", conn)

def get_or_create_paper_account(user_id):
    """Возвращает бумажный счёт пользователя, создавая его с начальным балансом."""
    with get_connection() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO paper_accounts (user_id, cash_usd) VALUES (?, ?)",
            (user_id, PAPER_TRADING_STARTING_CASH_USD),
        )
        conn.commit()
        return conn.execute(
            "SELECT cash_usd FROM paper_accounts WHERE user_id = ?",
            (user_id,),
        ).fetchone()[0]

def get_paper_holdings(user_id):
    """Количество акций на счёте после всех исполненных покупок и продаж."""
    with get_connection() as conn:
        return pd.read_sql_query(
            '''
            SELECT ticker,
                   SUM(CASE WHEN side = 'BUY' THEN shares ELSE -shares END) AS shares
            FROM paper_trades
            WHERE user_id = ?
            GROUP BY ticker
            HAVING SUM(CASE WHEN side = 'BUY' THEN shares ELSE -shares END) > 0.00000001
            ORDER BY ticker
            ''',
            conn,
            params=(user_id,),
        )

def get_paper_trade_history(user_id, limit=100):
    with get_connection() as conn:
        return pd.read_sql_query(
            '''
            SELECT ticker, side, shares, price_usd, rationale, risk_note,
                   expected_direction, outcome_price, outcome_change_pct,
                   outcome_direction, outcome_correct, outcome_date, created_at
            FROM paper_trades
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT ?
            ''',
            conn,
            params=(user_id, limit),
        )

def get_pending_paper_predictions(user_id):
    with get_connection() as conn:
        return pd.read_sql_query(
            '''
            SELECT id, ticker, price_usd, expected_direction, created_at
            FROM paper_trades
            WHERE user_id = ?
              AND side = 'BUY'
              AND expected_direction IS NOT NULL
              AND outcome_price IS NULL
            ORDER BY id
            ''',
            conn,
            params=(user_id,),
        )

def record_paper_trade_outcome(
    user_id,
    trade_id,
    outcome_price,
    outcome_change_pct,
    outcome_direction,
    outcome_date,
    outcome_correct,
):
    if not math.isfinite(outcome_price) or outcome_price <= 0:
        raise ValueError("Цена результата должна быть больше нуля.")
    if not math.isfinite(outcome_change_pct):
        raise ValueError("Изменение цены должно быть конечным числом.")
    if outcome_direction not in ('UP', 'DOWN', 'FLAT'):
        raise ValueError("Неизвестное направление результата.")
    if not isinstance(outcome_date, str) or not outcome_date:
        raise ValueError("Не указана дата результата.")

    with get_connection() as conn:
        cursor = conn.execute(
            '''
            UPDATE paper_trades
            SET outcome_price = ?,
                outcome_change_pct = ?,
                outcome_direction = ?,
                outcome_correct = ?,
                outcome_date = ?
            WHERE id = ?
              AND user_id = ?
              AND side = 'BUY'
              AND outcome_price IS NULL
            ''',
            (
                outcome_price,
                outcome_change_pct,
                outcome_direction,
                int(bool(outcome_correct)),
                outcome_date,
                trade_id,
                user_id,
            ),
        )
        conn.commit()
        return cursor.rowcount == 1

def execute_paper_trade(
    user_id,
    ticker,
    side,
    shares,
    price_usd,
    rationale='',
    risk_note='',
    expected_direction=None,
):
    """Исполняет демо-сделку атомарно и обновляет доступный остаток USD."""
    if side not in ('BUY', 'SELL'):
        raise ValueError("Неизвестный тип сделки.")
    if not isinstance(ticker, str) or not ticker.strip():
        raise ValueError("Не указан тикер.")
    if not math.isfinite(shares) or shares <= 0:
        raise ValueError("Количество акций должно быть больше нуля.")
    if not math.isfinite(price_usd) or price_usd <= 0:
        raise ValueError("Цена акции должна быть больше нуля.")

    ticker = ticker.strip().upper()
    rationale = rationale.strip() if isinstance(rationale, str) else ''
    risk_note = risk_note.strip() if isinstance(risk_note, str) else ''
    if side == 'BUY' and not rationale:
        raise ValueError("Перед покупкой запишите причину решения.")
    if side == 'BUY' and not risk_note:
        raise ValueError("Перед покупкой укажите риск, который вы учитываете.")
    if side == 'BUY' and expected_direction not in ('UP', 'DOWN', 'FLAT'):
        raise ValueError("Перед покупкой выберите ожидание по цене.")
    trade_value = shares * price_usd
    with get_connection() as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "INSERT OR IGNORE INTO paper_accounts (user_id, cash_usd) VALUES (?, ?)",
                (user_id, PAPER_TRADING_STARTING_CASH_USD),
            )
            cash = conn.execute(
                "SELECT cash_usd FROM paper_accounts WHERE user_id = ?",
                (user_id,),
            ).fetchone()[0]

            if side == 'BUY':
                if trade_value > cash + 1e-8:
                    raise ValueError("Недостаточно виртуальных средств для покупки.")
                new_cash = cash - trade_value
            else:
                owned = conn.execute(
                    '''
                    SELECT COALESCE(SUM(
                        CASE WHEN side = 'BUY' THEN shares ELSE -shares END
                    ), 0)
                    FROM paper_trades
                    WHERE user_id = ? AND ticker = ?
                    ''',
                    (user_id, ticker),
                ).fetchone()[0]
                if shares > owned + 1e-8:
                    raise ValueError("Нельзя продать больше акций, чем есть в портфеле.")
                new_cash = cash + trade_value

            conn.execute(
                "UPDATE paper_accounts SET cash_usd = ? WHERE user_id = ?",
                (new_cash, user_id),
            )
            conn.execute(
                '''
                INSERT INTO paper_trades (
                    user_id, ticker, side, shares, price_usd, rationale,
                    risk_note, expected_direction
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ''',
                (
                    user_id,
                    ticker,
                    side,
                    shares,
                    price_usd,
                    rationale or None,
                    risk_note or None,
                    expected_direction if side == 'BUY' else None,
                ),
            )
            conn.commit()
            return new_cash
        except Exception:
            conn.rollback()
            raise

# Инициализация при импорте
init_db()