import sqlite3, os
from contextlib import closing

import pandas as pd

DB = os.path.join(os.path.dirname(__file__), 'velosipeddrive.db')

TABLES = ('users', 'pickup_points', 'products', 'orders')


def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _check_table(table):
    if table not in TABLES:
        raise ValueError(f'Unknown table: {table}')
    return table


def query_all(sql, params=()):
    with closing(get_db()) as conn:
        return conn.execute(sql, params).fetchall()


def query_one(sql, params=()):
    with closing(get_db()) as conn:
        return conn.execute(sql, params).fetchone()


def query_df(sql, params=None):
    with closing(get_db()) as conn:
        return pd.read_sql_query(sql, conn, params=params)


def execute(sql, params=()):
    with closing(get_db()) as conn:
        cur = conn.execute(sql, params)
        conn.commit()
        return cur.lastrowid


def get_row(table, row_id):
    return query_one(f'SELECT * FROM {_check_table(table)} WHERE id=?', (row_id,))


def delete_row(table, row_id):
    execute(f'DELETE FROM {_check_table(table)} WHERE id=?', (row_id,))


def save_row(table, columns, values, row_id=None):
    """INSERT новой записи или UPDATE существующей по row_id."""
    _check_table(table)
    if row_id:
        assignments = ','.join(f'{c}=?' for c in columns)
        execute(f'UPDATE {table} SET {assignments} WHERE id=?', tuple(values) + (row_id,))
    else:
        placeholders = ','.join('?' * len(columns))
        execute(f'INSERT INTO {table}({",".join(columns)}) VALUES({placeholders})', tuple(values))


def init_db():
    conn = get_db()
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
    conn.commit()
    return conn


def _text(row, i, default=''):
    return str(row.iloc[i]).strip() if pd.notna(row.iloc[i]) else default


def _float(row, i, default=0.0):
    return float(row.iloc[i]) if pd.notna(row.iloc[i]) else default


def _int(row, i, default=0):
    return int(row.iloc[i]) if pd.notna(row.iloc[i]) else default


def import_data(conn):
    base = os.path.dirname(__file__)
    c = conn.cursor()

    # --- Пользователи ---
    df_u = pd.read_excel(os.path.join(base, 'user_import.xlsx'))
    role_map = {
        'Администратор': 'admin',
        'Менеджер': 'manager',
        'Авторизированный клиент': 'client'
    }
    for _, row in df_u.iterrows():
        role = role_map.get(_text(row, 0), 'client')
        c.execute("INSERT OR IGNORE INTO users (full_name, login, password, role) VALUES (?,?,?,?)",
                  (_text(row, 1), _text(row, 2), _text(row, 3), role))

    # --- Пункты выдачи ---
    df_p = pd.read_excel(os.path.join(base, 'Пункты выдачи_import.xlsx'), header=None)
    for _, row in df_p.iterrows():
        addr = _text(row, 0)
        if addr and addr != 'nan':
            c.execute("INSERT INTO pickup_points (address) VALUES (?)", (addr,))

    # --- Товары ---
    df_t = pd.read_excel(os.path.join(base, 'Tovar.xlsx'))
    for _, row in df_t.iterrows():
        article = row.iloc[0]
        if pd.isna(article) or str(article).strip() == '':
            continue
        c.execute("""INSERT OR IGNORE INTO products
                     (article, name, unit, price, supplier, manufacturer, category, discount, stock, description, photo)
                     VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                  (str(article).strip(),
                   _text(row, 1),
                   _text(row, 2, 'шт.'),
                   _float(row, 3),
                   _text(row, 4),
                   _text(row, 5),
                   _text(row, 6),
                   _float(row, 7),
                   _int(row, 8),
                   _text(row, 9),
                   _text(row, 10)))

    # --- Заказы ---
    df_o = pd.read_excel(os.path.join(base, 'Заказ_import.xlsx'))
    for _, row in df_o.iterrows():
        order_num = row.iloc[0]
        if pd.isna(order_num):
            continue
        c.execute("""INSERT INTO orders
                     (order_number, order_articles, order_date, delivery_date, pickup_point_id, client_name, pickup_code, status)
                     VALUES (?,?,?,?,?,?,?,?)""",
                  (int(order_num),
                   _text(row, 1),
                   _text(row, 2)[:10],
                   _text(row, 3)[:10],
                   _int(row, 4, None),
                   _text(row, 5),
                   _int(row, 6, None),
                   _text(row, 7, 'Новый')))

    conn.commit()


if __name__ == '__main__':
    if os.path.exists(DB):
        os.remove(DB)
    conn = init_db()
    import_data(conn)
    print(f"DB created: {DB}")
    print(f"Users: {conn.execute('SELECT COUNT(*) FROM users').fetchone()[0]}")
    print(f"Pickup points: {conn.execute('SELECT COUNT(*) FROM pickup_points').fetchone()[0]}")
    print(f"Products: {conn.execute('SELECT COUNT(*) FROM products').fetchone()[0]}")
    print(f"Orders: {conn.execute('SELECT COUNT(*) FROM orders').fetchone()[0]}")
    conn.close()
