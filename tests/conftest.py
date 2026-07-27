import os

import pandas as pd
import pytest

import database


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    """Point the database module at an isolated temp SQLite file."""
    db_path = tmp_path / "test.db"
    monkeypatch.setattr(database, "DB", str(db_path))
    return str(db_path)


@pytest.fixture
def import_dir(tmp_path, monkeypatch):
    """Create the Excel import fixtures in a temp dir and make database
    read from it (import_data uses os.path.dirname(__file__) as its base)."""
    real_dirname = os.path.dirname

    def fake_dirname(path):
        if path == database.__file__:
            return str(tmp_path)
        return real_dirname(path)

    monkeypatch.setattr(database.os.path, "dirname", fake_dirname)

    # Users: role, full_name, login, password (has header row)
    pd.DataFrame(
        [
            ["Администратор", "Иванов Иван", "admin@test.ru", "pass1"],
            ["Менеджер", "Петров Петр", "manager@test.ru", "pass2"],
            ["Авторизированный клиент", "Сидоров Сидор", "client@test.ru", "pass3"],
            ["Неизвестная роль", "Кто То", "other@test.ru", "pass4"],
        ],
        columns=["role", "full_name", "login", "password"],
    ).to_excel(tmp_path / "user_import.xlsx", index=False)

    # Pickup points: single column, no header
    pd.DataFrame([["ул. Ленина, 1"], ["пр. Мира, 5"], ["nan"], [""]]).to_excel(
        tmp_path / "Пункты выдачи_import.xlsx", index=False, header=False
    )

    # Products (has header row)
    pd.DataFrame(
        [
            ["ART1", "Велосипед A", "шт.", 15000.0, "Поставщик1",
             "Производитель1", "Горные", 10.0, 5, "Описание A", "a.png"],
            ["ART2", "Велосипед B", "шт.", 20000.0, "Поставщик2",
             "Производитель2", "Городские", 0.0, 0, "Описание B", "b.png"],
            [None, "Пропущенный", "шт.", 100.0, "", "", "", 0, 0, "", ""],
        ],
        columns=[
            "article", "name", "unit", "price", "supplier", "manufacturer",
            "category", "discount", "stock", "description", "photo",
        ],
    ).to_excel(tmp_path / "Tovar.xlsx", index=False)

    # Orders (has header row)
    pd.DataFrame(
        [
            [1, "ART1,ART2", "2024-01-01 00:00:00", "2024-01-05 00:00:00",
             1, "Сидоров Сидор", 1234, "Новый"],
            [2, "ART1", "2024-02-01 00:00:00", "2024-02-03 00:00:00",
             2, "Сидоров Сидор", 5678, "Завершен"],
        ],
        columns=[
            "order_number", "order_articles", "order_date", "delivery_date",
            "pickup_point_id", "client_name", "pickup_code", "status",
        ],
    ).to_excel(tmp_path / "Заказ_import.xlsx", index=False)

    return tmp_path
