
import os
import sqlite3
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

DEFAULT_DB_PATH = Path(__file__).parent / "kirana.db"


def _database_path_from_env() -> Path:
    configured_path = os.getenv("DATABASE_PATH", "").strip()
    return Path(configured_path).expanduser() if configured_path else DEFAULT_DB_PATH


DB_PATH = _database_path_from_env()

# Fixed hackathon MVP rules
CUSTOMER_POINTS_PER_100 = 5
REDEMPTION_POINTS = 100
REDEMPTION_VALUE = 10  # ₹10 discount
SHOPKEEPER_POINTS_PER_ORDER = 1
SHOPKEEPER_ID = "S001"


def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=10.0)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    return connection


def _ensure_order_columns(conn: sqlite3.Connection) -> None:
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(orders)").fetchall()}
    if "subtotal" not in cols:
        conn.execute("ALTER TABLE orders ADD COLUMN subtotal REAL")
    if "discount" not in cols:
        conn.execute("ALTER TABLE orders ADD COLUMN discount REAL NOT NULL DEFAULT 0")
    if "points_redeemed" not in cols:
        conn.execute("ALTER TABLE orders ADD COLUMN points_redeemed INTEGER NOT NULL DEFAULT 0")
    if "customer_approved_at" not in cols:
        conn.execute("ALTER TABLE orders ADD COLUMN customer_approved_at TEXT")


def _ensure_whatsapp_schema(conn: sqlite3.Connection) -> None:
    customer_cols = {row["name"] for row in conn.execute("PRAGMA table_info(customers)").fetchall()}
    if "whatsapp_opt_in" not in customer_cols:
        conn.execute(
            "ALTER TABLE customers ADD COLUMN whatsapp_opt_in INTEGER NOT NULL DEFAULT 0 "
            "CHECK (whatsapp_opt_in IN (0, 1))"
        )

    existing_columns = conn.execute(
        "PRAGMA table_info(whatsapp_notifications)"
    ).fetchall()
    existing_column_names = {row["name"] for row in existing_columns}
    primary_key = {row["name"]: row["pk"] for row in existing_columns if row["pk"]}
    needs_migration = bool(existing_columns) and (
        primary_key != {"order_id": 1, "event_type": 2}
        or "event_type" not in existing_column_names
    )
    if needs_migration:
        conn.execute(
            "ALTER TABLE whatsapp_notifications RENAME TO whatsapp_notifications_legacy"
        )

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS whatsapp_notifications (
            order_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            status TEXT NOT NULL CHECK (
                status IN ('simulated', 'skipped_opt_out', 'sending', 'sent', 'failed', 'uncertain')
            ),
            mode TEXT NOT NULL CHECK (mode IN ('simulated', 'real')),
            provider_message_id TEXT,
            error_code TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (order_id, event_type),
            FOREIGN KEY (order_id) REFERENCES orders(id)
        )
        """
    )

    if needs_migration:
        if "event_type" in existing_column_names:
            conn.execute(
                """
                INSERT INTO whatsapp_notifications (
                    order_id, event_type, status, mode, provider_message_id, error_code,
                    created_at, updated_at
                )
                SELECT order_id, event_type, status, mode, provider_message_id, error_code,
                       created_at, updated_at
                FROM whatsapp_notifications_legacy
                """
            )
        else:
            conn.execute(
                """
                INSERT INTO whatsapp_notifications (
                    order_id, event_type, status, mode, provider_message_id, error_code,
                    created_at, updated_at
                )
                SELECT order_id, 'ORDER_CONFIRMED', status, mode, provider_message_id, error_code,
                       created_at, updated_at
                FROM whatsapp_notifications_legacy
                """
            )
        conn.execute("DROP TABLE whatsapp_notifications_legacy")


def ensure_whatsapp_schema() -> None:
    with get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        _ensure_whatsapp_schema(conn)


def _seed_sample_history(conn: sqlite3.Connection) -> None:
    existing_orders = conn.execute("SELECT COUNT(*) AS cnt FROM orders").fetchone()["cnt"]
    if existing_orders > 0:
        return

    products = {
        row["name"]: dict(row)
        for row in conn.execute("SELECT id, name, price FROM products").fetchall()
    }
    required = ["Rice 1kg", "Sugar 1kg", "Maggi 2-Minute Noodles", "Milk 1L", "Parle-G Biscuits"]
    if not all(name in products for name in required):
        return

    cust_acct = conn.execute(
        "SELECT id FROM reward_accounts WHERE owner_type = 'CUSTOMER' AND owner_id = 'C001'"
    ).fetchone()
    shop_acct = conn.execute(
        "SELECT id FROM reward_accounts WHERE owner_type = 'SHOPKEEPER' AND owner_id = 'S001'"
    ).fetchone()
    if cust_acct is None or shop_acct is None:
        return

    seeded_orders = [
        (
            "ORD-SEED-001",
            "2026-11-25 18:15:00",
            [
                ("Rice 1kg", 20),
                ("Sugar 1kg", 10),
                ("Maggi 2-Minute Noodles", 10),
                ("Milk 1L", 3),
            ],
        ),
        (
            "ORD-SEED-002",
            "2026-12-05 17:45:00",
            [
                ("Parle-G Biscuits", 2),
                ("Milk 1L", 1),
                ("Maggi 2-Minute Noodles", 4),
            ],
        ),
    ]

    total_cust_pts = 0
    total_shop_pts = 0

    for order_id, created_at, line_items in seeded_orders:
        subtotal = sum(products[name]["price"] * qty for name, qty in line_items)
        conn.execute(
            """
            INSERT INTO orders (id, customer_id, subtotal, discount, points_redeemed, total, status, created_at)
            VALUES (?, 'C001', ?, 0, 0, ?, 'CONFIRMED', ?)
            """,
            (order_id, subtotal, subtotal, created_at),
        )
        for name, qty in line_items:
            p = products[name]
            conn.execute(
                """
                INSERT INTO order_items (order_id, product_id, quantity, unit_price)
                VALUES (?, ?, ?, ?)
                """,
                (order_id, p["id"], qty, p["price"]),
            )

        cust_pts = int(subtotal // 100) * CUSTOMER_POINTS_PER_100
        if cust_pts > 0:
            conn.execute(
                """
                INSERT INTO reward_transactions
                (account_id, order_id, transaction_type, points, description, created_at)
                VALUES (?, ?, 'EARN', ?, ?, ?)
                """,
                (
                    cust_acct["id"],
                    order_id,
                    cust_pts,
                    f"Earned {cust_pts} points on ₹{subtotal:.0f} order {order_id}",
                    created_at,
                ),
            )
            total_cust_pts += cust_pts

        conn.execute(
            """
            INSERT INTO reward_transactions
            (account_id, order_id, transaction_type, points, description, created_at)
            VALUES (?, ?, 'SHOPKEEPER_BONUS', ?, ?, ?)
            """,
            (
                shop_acct["id"],
                order_id,
                SHOPKEEPER_POINTS_PER_ORDER,
                f"Business point for completed order {order_id}",
                created_at,
            ),
        )
        total_shop_pts += SHOPKEEPER_POINTS_PER_ORDER

    conn.execute(
        "UPDATE reward_accounts SET points = points + ? WHERE id = ?",
        (total_cust_pts, cust_acct["id"]),
    )
    conn.execute(
        "UPDATE reward_accounts SET points = points + ? WHERE id = ?",
        (total_shop_pts, shop_acct["id"]),
    )


def init_db():
    with get_connection() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            category TEXT,
            price REAL NOT NULL,
            stock INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS customers (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            phone TEXT UNIQUE
        );

        CREATE TABLE IF NOT EXISTS orders (
            id TEXT PRIMARY KEY,
            customer_id TEXT NOT NULL,
            total REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'PENDING',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (customer_id) REFERENCES customers(id)
        );

        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id TEXT NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(id),
            FOREIGN KEY (product_id) REFERENCES products(id)
        );

        CREATE TABLE IF NOT EXISTS reward_accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_type TEXT NOT NULL,
            owner_id TEXT NOT NULL,
            points INTEGER NOT NULL DEFAULT 0,
            UNIQUE(owner_type, owner_id)
        );

        CREATE TABLE IF NOT EXISTS reward_transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id INTEGER NOT NULL,
            order_id TEXT,
            transaction_type TEXT NOT NULL,
            points INTEGER NOT NULL,
            description TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (account_id) REFERENCES reward_accounts(id),
            FOREIGN KEY (order_id) REFERENCES orders(id),
            UNIQUE(account_id, order_id, transaction_type)
        );

        CREATE TABLE IF NOT EXISTS reward_rules (
            id INTEGER PRIMARY KEY,
            rule_name TEXT NOT NULL UNIQUE,
            rule_value REAL NOT NULL,
            description TEXT
        );
        """)

        # Seed products only if they do not already exist.
        products = [
            ("Maggi 2-Minute Noodles", "Instant Food", 14, 30),
            ("Milk 1L", "Dairy", 32, 10),
            ("Parle-G Biscuits", "Biscuits", 10, 0),
            ("Good Day Biscuits", "Biscuits", 20, 8),
            ("Sugar 1kg", "Grocery", 48, 5),
            ("Rice 1kg", "Grocery", 65, 20),
        ]

        conn.executemany("""
            INSERT OR IGNORE INTO products
            (name, category, price, stock)
            VALUES (?, ?, ?, ?)
        """, products)

        conn.execute("""
            INSERT OR IGNORE INTO customers (id, name, phone)
            VALUES ('C001', 'Rahul', '9000000001')
        """)

        conn.execute("""
            INSERT OR IGNORE INTO reward_accounts
            (owner_type, owner_id, points)
            VALUES ('CUSTOMER', 'C001', 0)
        """)

        conn.execute("""
            INSERT OR IGNORE INTO reward_accounts
            (owner_type, owner_id, points)
            VALUES ('SHOPKEEPER', 'S001', 0)
        """)

        rules = [
            (
                "CUSTOMER_EARN_RATE",
                CUSTOMER_POINTS_PER_100,
                "Customer earns 5 points per ₹100 spent."
            ),
            (
                "REDEMPTION_RATE",
                REDEMPTION_VALUE,
                "100 points can be redeemed for ₹10."
            ),
            (
                "SHOPKEEPER_ORDER_POINTS",
                1,
                "Shopkeeper earns 1 business point per completed order."
            )
        ]

        conn.executemany("""
            INSERT OR IGNORE INTO reward_rules
            (rule_name, rule_value, description)
            VALUES (?, ?, ?)
        """, rules)

        _ensure_order_columns(conn)
        _ensure_whatsapp_schema(conn)
        _seed_sample_history(conn)

    print(f"Database initialized: {DB_PATH}")


if __name__ == "__main__":
    init_db()

