import asyncio
from contextlib import contextmanager
import gc
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import AsyncMock, patch

from database import db
import main
from servers import billing_server


@contextmanager
def _connection():
    conn = db.get_connection()
    try:
        with conn:
            yield conn
    finally:
        conn.close()


class OrderLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_db_path = db.DB_PATH
        db.DB_PATH = Path(self.temp_dir.name) / "lifecycle.sqlite3"
        db.init_db()
        notifier_patch = patch(
            "servers.billing_server.notify_confirmed_order",
            new=AsyncMock(return_value={"status": "simulated", "simulated": True}),
        )
        notifier_patch.start()
        self.addCleanup(notifier_patch.stop)

    def tearDown(self):
        db.DB_PATH = self.original_db_path
        gc.collect()
        self.temp_dir.cleanup()

    def _create_order(self, quantity=2, items=None):
        with _connection() as conn:
            product_id = conn.execute(
                "SELECT id FROM products WHERE name = ?",
                ("Rice 1kg",),
            ).fetchone()["id"]
        result = billing_server.create_pending_order(
            "C001",
            items or [{"product_id": product_id, "quantity": quantity}],
        )
        self.assertTrue(result["created"], result)
        return result["order"]["id"]

    def _approve(self, order_id):
        result = billing_server.confirm_order(order_id, customer_approved=True)
        self.assertTrue(result["approved"], result)
        return result

    def _stock(self, product_name="Rice 1kg"):
        with _connection() as conn:
            return conn.execute(
                "SELECT stock FROM products WHERE name = ?",
                (product_name,),
            ).fetchone()["stock"]

    def _points(self, owner_type, owner_id):
        with _connection() as conn:
            return conn.execute(
                "SELECT points FROM reward_accounts WHERE owner_type = ? AND owner_id = ?",
                (owner_type, owner_id),
            ).fetchone()["points"]

    def _reward_transaction_count(self, order_id):
        with _connection() as conn:
            return conn.execute(
                "SELECT COUNT(*) FROM reward_transactions WHERE order_id = ?",
                (order_id,),
            ).fetchone()[0]

    def test_customer_approval_does_not_deduct_stock_or_award_rewards(self):
        order_id = self._create_order()
        initial_stock = self._stock()
        initial_customer_points = self._points("CUSTOMER", "C001")
        initial_shopkeeper_points = self._points("SHOPKEEPER", "S001")

        approved = self._approve(order_id)

        self.assertEqual(approved["order"]["status"], "AWAITING_SHOPKEEPER")
        self.assertTrue(approved["order"]["customer_approved_at"])
        self.assertEqual(self._stock(), initial_stock)
        self.assertEqual(self._points("CUSTOMER", "C001"), initial_customer_points)
        self.assertEqual(self._points("SHOPKEEPER", "S001"), initial_shopkeeper_points)
        self.assertEqual(self._reward_transaction_count(order_id), 0)

        repeated = self._approve(order_id)
        self.assertTrue(repeated["duplicate"])
        self.assertEqual(self._stock(), initial_stock)
        self.assertEqual(self._reward_transaction_count(order_id), 0)

    def test_acceptance_deducts_stock_and_awards_rewards_exactly_once(self):
        order_id = self._create_order()
        self._approve(order_id)
        initial_stock = self._stock()
        initial_customer_points = self._points("CUSTOMER", "C001")
        initial_shopkeeper_points = self._points("SHOPKEEPER", "S001")

        accepted = asyncio.run(billing_server.accept_order(order_id))
        repeated = asyncio.run(billing_server.accept_order(order_id))

        self.assertTrue(accepted["accepted"], accepted)
        self.assertEqual(accepted["order"]["status"], "CONFIRMED")
        self.assertEqual(
            accepted["whatsapp_notification"],
            {"status": "simulated", "simulated": True},
        )
        self.assertFalse(repeated["accepted"])
        self.assertTrue(repeated["duplicate"])
        self.assertEqual(self._stock(), initial_stock - 2)
        self.assertEqual(
            self._points("CUSTOMER", "C001"),
            initial_customer_points + accepted["kiranacircle_rewards"]["customer_points_earned"],
        )
        self.assertEqual(self._points("SHOPKEEPER", "S001"), initial_shopkeeper_points + 1)
        self.assertEqual(self._reward_transaction_count(order_id), 2)

    def test_shopkeeper_accept_api_uses_billing_lifecycle_and_exposes_status(self):
        order_id = self._create_order()
        self._approve(order_id)
        initial_stock = self._stock()

        async def dispatch_billing(_server, tool_name, arguments):
            if tool_name == "accept_order":
                return await billing_server.accept_order(arguments["order_id"])
            if tool_name == "get_order_status":
                return billing_server.get_order_status(arguments["order_id"])
            raise AssertionError(f"Unexpected billing tool: {tool_name}")

        with patch(
            "main.call_single_mcp_tool",
            new=AsyncMock(side_effect=dispatch_billing),
        ):
            accepted = asyncio.run(main.shopkeeper_accept_order(order_id))
            current = asyncio.run(main.get_order(order_id))

        self.assertTrue(accepted["accepted"], accepted)
        self.assertEqual(current["order"]["status"], "CONFIRMED")
        self.assertEqual(self._stock(), initial_stock - 2)
        self.assertEqual(self._reward_transaction_count(order_id), 2)

    def test_shopkeeper_reject_api_does_not_change_stock_or_rewards(self):
        order_id = self._create_order()
        self._approve(order_id)
        initial_stock = self._stock()
        initial_customer_points = self._points("CUSTOMER", "C001")
        initial_shopkeeper_points = self._points("SHOPKEEPER", "S001")

        async def dispatch_billing(_server, tool_name, arguments):
            if tool_name == "reject_order":
                return billing_server.reject_order(arguments["order_id"])
            if tool_name == "get_order_status":
                return billing_server.get_order_status(arguments["order_id"])
            raise AssertionError(f"Unexpected billing tool: {tool_name}")

        with patch(
            "main.call_single_mcp_tool",
            new=AsyncMock(side_effect=dispatch_billing),
        ):
            rejected = asyncio.run(main.shopkeeper_reject_order(order_id))
            current = asyncio.run(main.get_order(order_id))

        self.assertTrue(rejected["rejected"], rejected)
        self.assertEqual(current["order"]["status"], "REJECTED")
        self.assertEqual(self._stock(), initial_stock)
        self.assertEqual(self._points("CUSTOMER", "C001"), initial_customer_points)
        self.assertEqual(self._points("SHOPKEEPER", "S001"), initial_shopkeeper_points)
        self.assertEqual(self._reward_transaction_count(order_id), 0)

    def test_shopkeeper_api_rejects_decision_before_customer_approval(self):
        order_id = self._create_order()
        initial_stock = self._stock()

        async def dispatch_billing(_server, tool_name, arguments):
            if tool_name == "accept_order":
                return await billing_server.accept_order(arguments["order_id"])
            raise AssertionError(f"Unexpected billing tool: {tool_name}")

        with patch(
            "main.call_single_mcp_tool",
            new=AsyncMock(side_effect=dispatch_billing),
        ):
            with self.assertRaises(main.HTTPException) as raised:
                asyncio.run(main.shopkeeper_accept_order(order_id))

        self.assertEqual(raised.exception.status_code, 409)
        self.assertEqual(self._stock(), initial_stock)
        self.assertEqual(self._reward_transaction_count(order_id), 0)

    def test_concurrent_acceptance_finalizes_once(self):
        order_id = self._create_order()
        self._approve(order_id)
        initial_stock = self._stock()
        barrier = threading.Barrier(2)

        def accept():
            barrier.wait(timeout=5)
            return asyncio.run(billing_server.accept_order(order_id))

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: accept(), range(2)))

        self.assertEqual(sum(bool(result["accepted"]) for result in results), 1)
        self.assertEqual(sum(bool(result.get("duplicate")) for result in results), 1)
        self.assertEqual(self._stock(), initial_stock - 2)
        self.assertEqual(self._reward_transaction_count(order_id), 2)

    def test_rejection_leaves_stock_and_rewards_unchanged(self):
        order_id = self._create_order()
        self._approve(order_id)
        initial_stock = self._stock()
        initial_customer_points = self._points("CUSTOMER", "C001")
        initial_shopkeeper_points = self._points("SHOPKEEPER", "S001")

        rejected = billing_server.reject_order(order_id)

        self.assertTrue(rejected["rejected"], rejected)
        self.assertEqual(rejected["order"]["status"], "REJECTED")
        self.assertEqual(self._stock(), initial_stock)
        self.assertEqual(self._points("CUSTOMER", "C001"), initial_customer_points)
        self.assertEqual(self._points("SHOPKEEPER", "S001"), initial_shopkeeper_points)
        self.assertEqual(self._reward_transaction_count(order_id), 0)

    def test_insufficient_current_stock_prevents_acceptance(self):
        order_id = self._create_order(
            items=[
                {"product_name": "Rice 1kg", "quantity": 2},
                {"product_name": "Milk 1L", "quantity": 2},
            ]
        )
        self._approve(order_id)
        initial_rice_stock = self._stock("Rice 1kg")
        with _connection() as conn:
            conn.execute(
                "UPDATE products SET stock = 1 WHERE name = ?",
                ("Milk 1L",),
            )
        initial_customer_points = self._points("CUSTOMER", "C001")
        initial_shopkeeper_points = self._points("SHOPKEEPER", "S001")

        accepted = asyncio.run(billing_server.accept_order(order_id))

        self.assertFalse(accepted["accepted"])
        self.assertIn("Insufficient stock", accepted["error"])
        self.assertEqual(self._stock("Rice 1kg"), initial_rice_stock)
        self.assertEqual(self._stock("Milk 1L"), 1)
        self.assertEqual(self._points("CUSTOMER", "C001"), initial_customer_points)
        self.assertEqual(self._points("SHOPKEEPER", "S001"), initial_shopkeeper_points)
        self.assertEqual(self._reward_transaction_count(order_id), 0)
        with _connection() as conn:
            status = conn.execute(
                "SELECT status FROM orders WHERE id = ?",
                (order_id,),
            ).fetchone()["status"]
        self.assertEqual(status, "AWAITING_SHOPKEEPER")

    def test_invalid_lifecycle_transitions_are_rejected(self):
        pending_order_id = self._create_order()
        self.assertFalse(
            asyncio.run(billing_server.accept_order(pending_order_id))["accepted"]
        )
        self.assertFalse(billing_server.reject_order(pending_order_id)["rejected"])
        self.assertFalse(
            billing_server.confirm_order(
                pending_order_id,
                customer_approved=False,
            )["approved"]
        )

        self._approve(pending_order_id)
        rejected = billing_server.reject_order(pending_order_id)
        self.assertTrue(rejected["rejected"])
        self.assertFalse(
            asyncio.run(billing_server.accept_order(pending_order_id))["accepted"]
        )
        self.assertFalse(
            billing_server.confirm_order(
                pending_order_id,
                customer_approved=True,
            )["approved"]
        )

    def test_notification_failure_does_not_undo_acceptance(self):
        order_id = self._create_order()
        self._approve(order_id)
        initial_stock = self._stock()
        with patch(
            "servers.billing_server.notify_confirmed_order",
            new=AsyncMock(side_effect=RuntimeError("notification unavailable")),
        ):
            accepted = asyncio.run(billing_server.accept_order(order_id))

        self.assertTrue(accepted["accepted"])
        self.assertEqual(accepted["whatsapp_notification"]["status"], "unavailable")
        self.assertEqual(self._stock(), initial_stock - 2)
        with _connection() as conn:
            order = conn.execute(
                "SELECT status FROM orders WHERE id = ?",
                (order_id,),
            ).fetchone()
        self.assertEqual(order["status"], "CONFIRMED")

    def test_notification_migration_preserves_rows_and_allows_event_keys(self):
        order_id = self._create_order()
        with _connection() as conn:
            conn.execute("DROP TABLE whatsapp_notifications")
            conn.execute(
                """
                CREATE TABLE whatsapp_notifications (
                    order_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    provider_message_id TEXT,
                    error_code TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (order_id) REFERENCES orders(id)
                )
                """
            )
            conn.execute(
                """
                INSERT INTO whatsapp_notifications (
                    order_id, status, mode, provider_message_id
                ) VALUES (?, 'sent', 'real', ?)
                """,
                (order_id, "provider-id"),
            )

        db.ensure_whatsapp_schema()

        with _connection() as conn:
            migrated = conn.execute(
                """
                SELECT event_type, status, mode, provider_message_id
                FROM whatsapp_notifications
                WHERE order_id = ?
                """,
                (order_id,),
            ).fetchone()
            self.assertEqual(migrated["event_type"], "ORDER_CONFIRMED")
            self.assertEqual(migrated["status"], "sent")
            self.assertEqual(migrated["mode"], "real")
            self.assertEqual(migrated["provider_message_id"], "provider-id")
            conn.execute(
                """
                INSERT INTO whatsapp_notifications (order_id, event_type, status, mode)
                VALUES (?, ?, 'simulated', 'simulated')
                """,
                (order_id, "AWAITING_SHOPKEEPER"),
            )
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM whatsapp_notifications WHERE order_id = ?",
                    (order_id,),
                ).fetchone()[0],
                2,
            )

    def test_existing_order_data_survives_additive_migration(self):
        test_db_path = db.DB_PATH
        legacy_db_path = Path(self.temp_dir.name) / "legacy.sqlite3"
        db.DB_PATH = legacy_db_path
        try:
            with _connection() as conn:
                conn.executescript(
                    """
                    CREATE TABLE customers (
                        id TEXT PRIMARY KEY,
                        name TEXT NOT NULL,
                        phone TEXT UNIQUE
                    );
                    CREATE TABLE orders (
                        id TEXT PRIMARY KEY,
                        customer_id TEXT NOT NULL,
                        total REAL NOT NULL,
                        status TEXT NOT NULL DEFAULT 'PENDING',
                        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY (customer_id) REFERENCES customers(id)
                    );
                    INSERT INTO customers (id, name) VALUES ('C001', 'Legacy Customer');
                    INSERT INTO orders (id, customer_id, total, status)
                    VALUES ('ORD-LEGACY', 'C001', 42.0, 'PENDING');
                    """
                )

            db.init_db()
            with _connection() as conn:
                order = conn.execute(
                    """
                    SELECT id, customer_id, total, status, customer_approved_at
                    FROM orders WHERE id = ?
                    """,
                    ("ORD-LEGACY",),
                ).fetchone()
                self.assertEqual(order["id"], "ORD-LEGACY")
                self.assertEqual(order["customer_id"], "C001")
                self.assertEqual(order["total"], 42.0)
                self.assertEqual(order["status"], "PENDING")
                self.assertIsNone(order["customer_approved_at"])
        finally:
            db.DB_PATH = test_db_path


if __name__ == "__main__":
    unittest.main()
