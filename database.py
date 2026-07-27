import sqlite3, os
import pandas as pd

from security import hash_password

DB = os.path.join(os.path.dirname(__file__), 'velosipeddrive.db')


def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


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
        role_ru = str(row.iloc[0]).strip()
        role = role_map.get(role_ru, 'client')
        full_name = str(row.iloc[1]).strip()
        login = str(row.iloc[2]).strip()
        password = str(row.iloc[3]).strip()
        c.execute("INSERT OR IGNORE INTO users (full_name, login, password, role) VALUES (?,?,?,?)",
                  (full_name, login, hash_password(password), role))

    # --- Пункты выдачи ---
    df_p = pd.read_excel(os.path.join(base, 'Пункты выдачи_import.xlsx'), header=None)
    for _, row in df_p.iterrows():
        addr = str(row.iloc[0]).strip()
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
                   str(row.iloc[1]).strip() if pd.notna(row.iloc[1]) else '',
                   str(row.iloc[2]).strip() if pd.notna(row.iloc[2]) else 'шт.',
                   float(row.iloc[3]) if pd.notna(row.iloc[3]) else 0,
                   str(row.iloc[4]).strip() if pd.notna(row.iloc[4]) else '',
                   str(row.iloc[5]).strip() if pd.notna(row.iloc[5]) else '',
                   str(row.iloc[6]).strip() if pd.notna(row.iloc[6]) else '',
                   float(row.iloc[7]) if pd.notna(row.iloc[7]) else 0,
                   int(row.iloc[8]) if pd.notna(row.iloc[8]) else 0,
                   str(row.iloc[9]).strip() if pd.notna(row.iloc[9]) else '',
                   str(row.iloc[10]).strip() if pd.notna(row.iloc[10]) else ''))

    # --- Заказы ---
    df_o = pd.read_excel(os.path.join(base, 'Заказ_import.xlsx'))
    for _, row in df_o.iterrows():
        order_num = row.iloc[0]
        if pd.isna(order_num):
            continue
        order_date = str(row.iloc[2])[:10] if pd.notna(row.iloc[2]) else ''
        delivery_date = str(row.iloc[3])[:10] if pd.notna(row.iloc[3]) else ''
        c.execute("""INSERT INTO orders
                     (order_number, order_articles, order_date, delivery_date, pickup_point_id, client_name, pickup_code, status)
                     VALUES (?,?,?,?,?,?,?,?)""",
                  (int(order_num),
                   str(row.iloc[1]).strip() if pd.notna(row.iloc[1]) else '',
                   order_date,
                   delivery_date,
                   int(row.iloc[4]) if pd.notna(row.iloc[4]) else None,
                   str(row.iloc[5]).strip() if pd.notna(row.iloc[5]) else '',
                   int(row.iloc[6]) if pd.notna(row.iloc[6]) else None,
                   str(row.iloc[7]).strip() if pd.notna(row.iloc[7]) else 'Новый'))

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
