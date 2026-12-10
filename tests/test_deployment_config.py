import asyncio
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import database.db as db
from main import app, _cors_origins, lifespan


def test_database_path_uses_environment_variable(monkeypatch, tmp_path):
    configured_path = tmp_path / "persistent" / "nearly.sqlite3"
    monkeypatch.setenv("DATABASE_PATH", str(configured_path))

    assert db._database_path_from_env() == configured_path


def test_app_startup_initializes_new_database_and_preserves_existing_rows(
    monkeypatch,
    tmp_path,
):
    database_path = tmp_path / "persistent" / "nearly.sqlite3"
    monkeypatch.setattr(db, "DB_PATH", database_path)

    async def start_application():
        async with lifespan(app):
            assert database_path.exists()

    asyncio.run(start_application())

    with db.get_connection() as connection:
        connection.execute(
            "UPDATE products SET stock = ? WHERE name = ?",
            (17, "Rice 1kg"),
        )
        connection.execute(
            "INSERT INTO products (name, category, price, stock) VALUES (?, ?, ?, ?)",
            ("Deployment Test Product", "Test", 1.0, 3),
        )

    db.init_db()

    with db.get_connection() as connection:
        rice = connection.execute(
            "SELECT stock FROM products WHERE name = ?",
            ("Rice 1kg",),
        ).fetchone()
        custom_product = connection.execute(
            "SELECT price, stock FROM products WHERE name = ?",
            ("Deployment Test Product",),
        ).fetchone()

    assert rice["stock"] == 17
    assert tuple(custom_product) == (1.0, 3)


def test_cors_defaults_include_vercel_and_local_origins(monkeypatch):
    monkeypatch.delenv("CORS_ORIGINS", raising=False)

    origins = _cors_origins()

    assert "https://frontend-1tx9.vercel.app" in origins
    assert "http://localhost:5173" in origins
    assert "http://127.0.0.1:5173" in origins
    assert "*" not in origins


def test_cors_origins_are_parsed_and_wildcard_rejected(monkeypatch):
    monkeypatch.setenv(
        "CORS_ORIGINS",
        " https://frontend-1tx9.vercel.app/ , http://localhost:5173 ",
    )
    assert _cors_origins() == [
        "https://frontend-1tx9.vercel.app",
        "http://localhost:5173",
    ]

    monkeypatch.setenv("CORS_ORIGINS", "*")
    try:
        _cors_origins()
    except ValueError as error:
        assert "must not contain" in str(error)
    else:
        raise AssertionError("Wildcard CORS must be rejected.")
