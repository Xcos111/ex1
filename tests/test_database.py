import sqlite3

import pytest

import database


def _table_names(conn):
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()
    return {r[0] for r in rows}


class TestGetDb:
    def test_returns_connection(self, temp_db):
        conn = database.get_db()
        try:
            assert isinstance(conn, sqlite3.Connection)
        finally:
            conn.close()

    def test_row_factory_is_row(self, temp_db):
        database.init_db().close()
        conn = database.get_db()
        try:
            conn.execute(
                "INSERT INTO users(full_name, login, password, role) "
                "VALUES('N', 'l@x', 'p', 'admin')"
            )
            row = conn.execute("SELECT full_name, role FROM users").fetchone()
            # sqlite3.Row supports mapping-style access by column name
            assert row["full_name"] == "N"
            assert row["role"] == "admin"
        finally:
            conn.close()

    def test_foreign_keys_enabled(self, temp_db):
        conn = database.get_db()
        try:
            assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        finally:
            conn.close()

    def test_uses_module_db_path(self, temp_db):
        conn = database.get_db()
        try:
            (path,) = conn.execute("PRAGMA database_list").fetchone()[2:]
            assert path == temp_db
        finally:
            conn.close()


class TestInitDb:
    def test_creates_all_tables(self, temp_db):
        conn = database.init_db()
        try:
            assert {
                "users",
                "pickup_points",
                "products",
                "orders",
            } <= _table_names(conn)
        finally:
            conn.close()

    def test_returns_open_connection(self, temp_db):
        conn = database.init_db()
        try:
            assert conn.execute("SELECT 1").fetchone()[0] == 1
        finally:
            conn.close()

    def test_idempotent(self, temp_db):
        database.init_db().close()
        # Second call must not raise even though tables already exist.
        conn = database.init_db()
        try:
            assert "users" in _table_names(conn)
        finally:
            conn.close()

    def test_role_check_constraint(self, temp_db):
        conn = database.init_db()
        try:
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute(
                    "INSERT INTO users(full_name, login, password, role) "
                    "VALUES('X', 'x@x', 'p', 'superuser')"
                )
        finally:
            conn.close()

    def test_login_unique_constraint(self, temp_db):
        conn = database.init_db()
        try:
            conn.execute(
                "INSERT INTO users(full_name, login, password, role) "
                "VALUES('A', 'dup@x', 'p', 'admin')"
            )
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute(
                    "INSERT INTO users(full_name, login, password, role) "
                    "VALUES('B', 'dup@x', 'p', 'client')"
                )
        finally:
            conn.close()

    def test_article_unique_constraint(self, temp_db):
        conn = database.init_db()
        try:
            conn.execute(
                "INSERT INTO products(article, name, price) VALUES('A1', 'n', 1)"
            )
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute(
                    "INSERT INTO products(article, name, price) "
                    "VALUES('A1', 'other', 2)"
                )
        finally:
            conn.close()

    def test_product_column_defaults(self, temp_db):
        conn = database.init_db()
        try:
            conn.execute(
                "INSERT INTO products(article, name, price) VALUES('A2', 'n', 5)"
            )
            row = conn.execute(
                "SELECT unit, discount, stock FROM products WHERE article='A2'"
            ).fetchone()
            assert row["unit"] == "шт."
            assert row["discount"] == 0
            assert row["stock"] == 0
        finally:
            conn.close()

    def test_order_status_default(self, temp_db):
        conn = database.init_db()
        try:
            conn.execute("INSERT INTO orders(order_number) VALUES(7)")
            row = conn.execute(
                "SELECT status FROM orders WHERE order_number=7"
            ).fetchone()
            assert row["status"] == "Новый"
        finally:
            conn.close()


class TestImportData:
    @pytest.fixture
    def populated(self, temp_db, import_dir):
        conn = database.init_db()
        database.import_data(conn)
        yield conn
        conn.close()

    def test_imports_users_with_role_mapping(self, populated):
        rows = populated.execute(
            "SELECT login, role FROM users ORDER BY login"
        ).fetchall()
        roles = {r["login"]: r["role"] for r in rows}
        assert roles["admin@test.ru"] == "admin"
        assert roles["manager@test.ru"] == "manager"
        assert roles["client@test.ru"] == "client"
        # Unknown Russian role label falls back to 'client'.
        assert roles["other@test.ru"] == "client"

    def test_imports_pickup_points_skipping_blanks(self, populated):
        rows = populated.execute(
            "SELECT address FROM pickup_points ORDER BY id"
        ).fetchall()
        addrs = [r["address"] for r in rows]
        assert addrs == ["ул. Ленина, 1", "пр. Мира, 5"]

    def test_imports_products_skipping_blank_article(self, populated):
        rows = populated.execute(
            "SELECT article, name, price, discount, stock FROM products "
            "ORDER BY article"
        ).fetchall()
        assert [r["article"] for r in rows] == ["ART1", "ART2"]
        art1 = rows[0]
        assert art1["name"] == "Велосипед A"
        assert art1["price"] == 15000.0
        assert art1["discount"] == 10.0
        assert art1["stock"] == 5

    def test_imports_orders_truncating_dates(self, populated):
        rows = populated.execute(
            "SELECT order_number, order_date, delivery_date, status "
            "FROM orders ORDER BY order_number"
        ).fetchall()
        assert [r["order_number"] for r in rows] == [1, 2]
        # Datetime strings are truncated to the first 10 chars (YYYY-MM-DD).
        assert rows[0]["order_date"] == "2024-01-01"
        assert rows[0]["delivery_date"] == "2024-01-05"
        assert rows[1]["status"] == "Завершен"

    def test_import_is_committed(self, temp_db, import_dir):
        conn = database.init_db()
        database.import_data(conn)
        conn.close()
        # A fresh connection sees the committed data.
        other = database.get_db()
        try:
            count = other.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            assert count == 4
        finally:
            other.close()

    def test_import_or_ignore_users_duplicate(self, temp_db, import_dir):
        conn = database.init_db()
        database.import_data(conn)
        # Re-importing must not raise or duplicate rows (INSERT OR IGNORE).
        database.import_data(conn)
        count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        conn.close()
        assert count == 4
