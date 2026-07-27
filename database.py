import logging
import os
import sqlite3
from contextlib import contextmanager

import pandas as pd

DB = os.path.join(os.path.dirname(__file__), 'velosipeddrive.db')

logger = logging.getLogger(__name__)


class DatabaseError(Exception):
    """Ошибка работы с базой данных."""


class DataImportError(Exception):
    """Ошибка импорта данных из Excel-файлов."""


def get_db():
    try:
        conn = sqlite3.connect(DB)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn
    except sqlite3.Error as exc:
        raise DatabaseError(f'Не удалось подключиться к базе данных: {exc}') from exc


@contextmanager
def db(commit=False):
    """Соединение с БД: коммит при успехе, откат и понятная ошибка при сбое."""
    conn = get_db()
    try:
        yield conn
        if commit:
            conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        logger.exception('Ошибка запроса к базе данных')
        raise DatabaseError(str(exc)) from exc
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with db(commit=True) as conn:
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                login TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('admin','manager','client'))
            );
            CREATE TABLE IF NOT EXISTS pickup_points (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                address TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                article TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                unit TEXT DEFAULT 'шт.',
                price REAL NOT NULL,
                supplier TEXT,
                manufacturer TEXT,
                category TEXT,
                discount REAL DEFAULT 0,
                stock INTEGER DEFAULT 0,
                description TEXT,
                photo TEXT
            );
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_number INTEGER NOT NULL,
                order_articles TEXT,
                order_date TEXT,
                delivery_date TEXT,
                pickup_point_id INTEGER REFERENCES pickup_points(id),
                client_name TEXT,
                pickup_code INTEGER,
                status TEXT DEFAULT 'Новый'
            );
        ''')


def _read_excel(name, **kwargs):
    path = os.path.join(os.path.dirname(__file__), name)
    if not os.path.exists(path):
        raise DataImportError(f'Файл импорта не найден: {name}')
    try:
        return pd.read_excel(path, **kwargs)
    except Exception as exc:
        raise DataImportError(f'Не удалось прочитать файл {name}: {exc}') from exc


def _text(value, default=''):
    return str(value).strip() if pd.notna(value) else default


def import_data(conn=None):
    """Импортирует данные из Excel.

    Возвращает список сообщений о пропущенных строках. Строка пропускается
    только при ошибке разбора или конфликте уникальности, и каждый пропуск
    попадает в лог и в возвращаемый список — молча ничего не теряется.
    Ошибки уровня файла или БД пробрасываются вызывающему коду.
    """
    if conn is None:
        with db(commit=True) as own_conn:
            return _import_data(own_conn)
    try:
        result = _import_data(conn)
        conn.commit()
        return result
    except sqlite3.Error as exc:
        conn.rollback()
        logger.exception('Ошибка импорта данных')
        raise DatabaseError(str(exc)) from exc
    except Exception:
        conn.rollback()
        raise


def _import_data(conn):
    skipped = []
    c = conn.cursor()

    # --- Пользователи ---
    df_u = _read_excel('user_import.xlsx')
    role_map = {
        'Администратор': 'admin',
        'Менеджер': 'manager',
        'Авторизированный клиент': 'client'
    }
    for i, row in df_u.iterrows():
        login = _text(row.iloc[2])
        if not login:
            skipped.append(f'Пользователи, строка {i + 2}: пустой логин')
            continue
        c.execute("INSERT OR IGNORE INTO users (full_name, login, password, role) VALUES (?,?,?,?)",
                  (_text(row.iloc[1]), login, _text(row.iloc[3]),
                   role_map.get(_text(row.iloc[0]), 'client')))
        if c.rowcount == 0:
            skipped.append(f'Пользователи, строка {i + 2}: логин "{login}" уже существует')

    # --- Пункты выдачи ---
    df_p = _read_excel('Пункты выдачи_import.xlsx', header=None)
    for i, row in df_p.iterrows():
        addr = _text(row.iloc[0])
        if not addr:
            skipped.append(f'Пункты выдачи, строка {i + 1}: пустой адрес')
            continue
        c.execute("INSERT INTO pickup_points (address) VALUES (?)", (addr,))

    # --- Товары ---
    df_t = _read_excel('Tovar.xlsx')
    for i, row in df_t.iterrows():
        article = _text(row.iloc[0])
        if not article:
            skipped.append(f'Товары, строка {i + 2}: пустой артикул')
            continue
        try:
            values = (article,
                      _text(row.iloc[1]),
                      _text(row.iloc[2], 'шт.'),
                      float(row.iloc[3]) if pd.notna(row.iloc[3]) else 0.0,
                      _text(row.iloc[4]),
                      _text(row.iloc[5]),
                      _text(row.iloc[6]),
                      float(row.iloc[7]) if pd.notna(row.iloc[7]) else 0.0,
                      int(row.iloc[8]) if pd.notna(row.iloc[8]) else 0,
                      _text(row.iloc[9]),
                      _text(row.iloc[10]))
        except (TypeError, ValueError) as exc:
            skipped.append(f'Товары, строка {i + 2} (артикул {article}): некорректные данные — {exc}')
            logger.warning('Пропущена строка товара %s: %s', article, exc)
            continue
        c.execute("""INSERT OR IGNORE INTO products
                     (article, name, unit, price, supplier, manufacturer, category, discount, stock, description, photo)
                     VALUES (?,?,?,?,?,?,?,?,?,?,?)""", values)
        if c.rowcount == 0:
            skipped.append(f'Товары, строка {i + 2}: артикул "{article}" уже существует')

    # --- Заказы ---
    df_o = _read_excel('Заказ_import.xlsx')
    for i, row in df_o.iterrows():
        if pd.isna(row.iloc[0]):
            skipped.append(f'Заказы, строка {i + 2}: пустой номер заказа')
            continue
        try:
            values = (int(row.iloc[0]),
                      _text(row.iloc[1]),
                      str(row.iloc[2])[:10] if pd.notna(row.iloc[2]) else '',
                      str(row.iloc[3])[:10] if pd.notna(row.iloc[3]) else '',
                      int(row.iloc[4]) if pd.notna(row.iloc[4]) else None,
                      _text(row.iloc[5]),
                      int(row.iloc[6]) if pd.notna(row.iloc[6]) else None,
                      _text(row.iloc[7], 'Новый'))
        except (TypeError, ValueError) as exc:
            skipped.append(f'Заказы, строка {i + 2}: некорректные данные — {exc}')
            logger.warning('Пропущена строка заказа %s: %s', i + 2, exc)
            continue
        c.execute("""INSERT INTO orders
                     (order_number, order_articles, order_date, delivery_date, pickup_point_id, client_name, pickup_code, status)
                     VALUES (?,?,?,?,?,?,?,?)""", values)

    if skipped:
        logger.warning('Импорт завершён с пропусками: %d строк', len(skipped))
    return skipped


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    try:
        if os.path.exists(DB):
            os.remove(DB)
        init_db()
        skipped = import_data()
    except (OSError, DatabaseError, DataImportError) as exc:
        raise SystemExit(f'Инициализация базы данных не удалась: {exc}')

    with db() as conn:
        print(f"DB created: {DB}")
        print(f"Users: {conn.execute('SELECT COUNT(*) FROM users').fetchone()[0]}")
        print(f"Pickup points: {conn.execute('SELECT COUNT(*) FROM pickup_points').fetchone()[0]}")
        print(f"Products: {conn.execute('SELECT COUNT(*) FROM products').fetchone()[0]}")
        print(f"Orders: {conn.execute('SELECT COUNT(*) FROM orders').fetchone()[0]}")
    if skipped:
        print(f'Пропущено строк: {len(skipped)}')
        for line in skipped:
            print(f'  - {line}')
