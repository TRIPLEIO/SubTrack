import os
import sqlite3
from datetime import date, datetime, timedelta

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subscriptions.db")
TRASH_RETENTION_DAYS = 30


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS subscriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_email TEXT NOT NULL DEFAULT '',
                name TEXT NOT NULL,
                price REAL NOT NULL,
                currency TEXT NOT NULL DEFAULT 'IDR',
                category TEXT NOT NULL,
                billing_cycle TEXT NOT NULL,
                next_billing_date TEXT NOT NULL,
                gcal_event_id TEXT,
                status TEXT NOT NULL DEFAULT 'active',
                ended_at TEXT,
                deleted_at TEXT,
                previous_status TEXT,
                sync_status TEXT NOT NULL DEFAULT 'Local Only'
            )
            """
        )

        # Migrasi aman jika tabel lama sudah ada sebelumnya
        for alter_sql in (
            "ALTER TABLE subscriptions ADD COLUMN gcal_event_id TEXT",
            "ALTER TABLE subscriptions ADD COLUMN user_email TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE subscriptions ADD COLUMN currency TEXT NOT NULL DEFAULT 'IDR'",
            "ALTER TABLE subscriptions ADD COLUMN status TEXT NOT NULL DEFAULT 'active'",
            "ALTER TABLE subscriptions ADD COLUMN ended_at TEXT",
            "ALTER TABLE subscriptions ADD COLUMN deleted_at TEXT",
            "ALTER TABLE subscriptions ADD COLUMN previous_status TEXT",
            "ALTER TABLE subscriptions ADD COLUMN sync_status TEXT NOT NULL DEFAULT 'Local Only'",
        ):
            try:
                conn.execute(alter_sql)
            except sqlite3.OperationalError:
                pass

        conn.commit()


def purge_expired_trash(user_email):
    cutoff = (date.today() - timedelta(days=TRASH_RETENTION_DAYS)).isoformat()
    with get_connection() as conn:
        conn.execute(
            """
            DELETE FROM subscriptions
            WHERE user_email = ? AND status = 'trashed' AND deleted_at IS NOT NULL AND deleted_at <= ?
            """,
            (user_email, cutoff),
        )
        conn.commit()


def get_all_subscriptions(user_email):
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM subscriptions
            WHERE user_email = ? AND (status IS NULL OR status = 'active')
            ORDER BY next_billing_date ASC
            """,
            (user_email,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_history_subscriptions(user_email):
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM subscriptions
            WHERE user_email = ? AND status = 'archived'
            ORDER BY ended_at DESC, id DESC
            """,
            (user_email,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_trash_subscriptions(user_email):
    purge_expired_trash(user_email)
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM subscriptions
            WHERE user_email = ? AND status = 'trashed'
            ORDER BY deleted_at DESC, id DESC
            """,
            (user_email,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_all_user_records(user_email):
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM subscriptions
            WHERE user_email = ?
            ORDER BY id ASC
            """,
            (user_email,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_subscription_by_id(sub_id, user_email):
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM subscriptions
            WHERE id = ? AND user_email = ?
            """,
            (sub_id, user_email),
        ).fetchone()
    return dict(row) if row else None


def add_subscription(
    user_email,
    name,
    price,
    category,
    billing_cycle,
    next_billing_date,
    gcal_event_id=None,
    currency="IDR",
    sync_status="Local Only",
):
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO subscriptions (
                user_email, name, price, currency, category, billing_cycle,
                next_billing_date, gcal_event_id, status, sync_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?)
            """,
            (
                user_email,
                name,
                price,
                currency or "IDR",
                category,
                billing_cycle,
                next_billing_date,
                gcal_event_id,
                sync_status,
            ),
        )
        conn.commit()
        return cursor.lastrowid


def update_subscription(
    sub_id,
    user_email,
    name,
    price,
    category,
    billing_cycle,
    next_billing_date,
    gcal_event_id=None,
    currency="IDR",
    sync_status=None,
):
    with get_connection() as conn:
        if sync_status is not None:
            conn.execute(
                """
                UPDATE subscriptions
                SET name = ?, price = ?, currency = ?, category = ?,
                    billing_cycle = ?, next_billing_date = ?,
                    gcal_event_id = ?, sync_status = ?
                WHERE id = ? AND user_email = ?
                """,
                (
                    name,
                    price,
                    currency or "IDR",
                    category,
                    billing_cycle,
                    next_billing_date,
                    gcal_event_id,
                    sync_status,
                    sub_id,
                    user_email,
                ),
            )
        else:
            conn.execute(
                """
                UPDATE subscriptions
                SET name = ?, price = ?, currency = ?, category = ?,
                    billing_cycle = ?, next_billing_date = ?, gcal_event_id = ?
                WHERE id = ? AND user_email = ?
                """,
                (
                    name,
                    price,
                    currency or "IDR",
                    category,
                    billing_cycle,
                    next_billing_date,
                    gcal_event_id,
                    sub_id,
                    user_email,
                ),
            )
        conn.commit()


def archive_subscription(sub_id, user_email):
    today_iso = date.today().isoformat()
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE subscriptions
            SET status = 'archived', ended_at = ?
            WHERE id = ? AND user_email = ?
            """,
            (today_iso, sub_id, user_email),
        )
        conn.commit()


def restore_from_history(sub_id, user_email):
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE subscriptions
            SET status = 'active', ended_at = NULL
            WHERE id = ? AND user_email = ? AND status = 'archived'
            """,
            (sub_id, user_email),
        )
        conn.commit()


def move_to_trash(sub_id, user_email):
    today_iso = date.today().isoformat()
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE subscriptions
            SET previous_status = COALESCE(status, 'active'),
                status = 'trashed',
                deleted_at = ?
            WHERE id = ? AND user_email = ?
            """,
            (today_iso, sub_id, user_email),
        )
        conn.commit()


def restore_from_trash(sub_id, user_email):
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE subscriptions
            SET status = COALESCE(previous_status, 'active'),
                deleted_at = NULL,
                previous_status = NULL
            WHERE id = ? AND user_email = ? AND status = 'trashed'
            """,
            (sub_id, user_email),
        )
        conn.commit()


def delete_subscription(sub_id, user_email):
    with get_connection() as conn:
        conn.execute(
            """
            DELETE FROM subscriptions
            WHERE id = ? AND user_email = ?
            """,
            (sub_id, user_email),
        )
        conn.commit()


def empty_trash(user_email):
    with get_connection() as conn:
        conn.execute(
            """
            DELETE FROM subscriptions
            WHERE user_email = ? AND status = 'trashed'
            """,
            (user_email,),
        )
        conn.commit()