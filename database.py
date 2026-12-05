import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subscriptions.db")
TRASH_RETENTION_DAYS = 30


@contextmanager
def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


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
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_email TEXT NOT NULL DEFAULT '',
                subscription_id INTEGER,
                notif_key TEXT NOT NULL,
                name TEXT NOT NULL,
                price REAL NOT NULL DEFAULT 0,
                currency TEXT NOT NULL DEFAULT 'IDR',
                due_date TEXT NOT NULL,
                milestone TEXT NOT NULL,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                is_read INTEGER NOT NULL DEFAULT 0,
                is_dismissed INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                UNIQUE(user_email, notif_key)
            )
            """
        )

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
            SET status = 'archived', ended_at = ?, deleted_at = NULL, previous_status = NULL,
                gcal_event_id = NULL, sync_status = 'Local Only'
            WHERE id = ? AND user_email = ? AND COALESCE(status, 'active') = 'active'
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
                deleted_at = ?,
                gcal_event_id = NULL,
                sync_status = 'Local Only'
            WHERE id = ? AND user_email = ? AND COALESCE(status, 'active') != 'trashed'
            """,
            (today_iso, sub_id, user_email),
        )
        conn.commit()


def restore_from_trash(sub_id, user_email):
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE subscriptions
            SET status = CASE
                    WHEN previous_status IN ('active', 'archived') THEN previous_status
                    ELSE 'active'
                END,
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
            DELETE FROM notifications
            WHERE subscription_id = ? AND user_email = ?
            """,
            (sub_id, user_email),
        )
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
            DELETE FROM notifications
            WHERE user_email = ?
              AND subscription_id IN (
                  SELECT id FROM subscriptions
                  WHERE user_email = ? AND status = 'trashed'
              )
            """,
            (user_email, user_email),
        )
        conn.execute(
            """
            DELETE FROM subscriptions
            WHERE user_email = ? AND status = 'trashed'
            """,
            (user_email,),
        )
        conn.commit()


def restore_user_records(user_email, records):
    """Replace all subscription records for user_email from a validated backup list."""
    with get_connection() as conn:
        conn.execute(
            "DELETE FROM notifications WHERE user_email = ?",
            (user_email,),
        )
        conn.execute(
            "DELETE FROM subscriptions WHERE user_email = ?",
            (user_email,),
        )
        inserted = 0
        for rec in records:
            status = rec.get("status")
            if status not in ("active", "archived", "trashed"):
                status = "active"
            prev_status = rec.get("previous_status")
            if prev_status not in ("active", "archived", None):
                prev_status = None
            conn.execute(
                """
                INSERT INTO subscriptions (
                    user_email, name, price, currency, category, billing_cycle,
                    next_billing_date, gcal_event_id, status, ended_at,
                    deleted_at, previous_status, sync_status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, 'Local Only')
                """,
                (
                    user_email,
                    rec["name"],
                    rec["price"],
                    rec["currency"],
                    rec["category"],
                    rec["billing_cycle"],
                    rec["next_billing_date"],
                    status,
                    rec.get("ended_at"),
                    rec.get("deleted_at"),
                    prev_status,
                ),
            )
            inserted += 1
        conn.commit()
        return inserted


NOTIFICATION_MILESTONES = (
    (0, "due_today", "Due Today (0 days)", "Payment is due today!"),
    (1, "day_1", "1 Day Away", "Payment is due tomorrow (1 day away)."),
    (2, "day_2", "2 Days Away", "Payment is due in 2 days."),
    (3, "day_3", "3 Days Away", "Payment is due in 3 days."),
    (7, "day_7", "7 Days Away", "Payment is due in 7 days."),
)
OVERDUE_MILESTONE = ("overdue", "Overdue", "Payment is overdue!")

try:
    from reminder import CURRENCY_RATES_IDR as _CURRENCY_RATES
except ImportError:
    _CURRENCY_RATES = {
        "IDR": 1.0,
        "USD": 18100.0,
        "EUR": 21000.0,
        "GBP": 24300.0,
        "CNY": 2650.0,
        "JPY": 116.0,
    }

_CURRENCY_SYMBOLS = {
    "IDR": "Rp ",
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "CNY": "¥",
    "JPY": "¥",
}


def _format_notif_money(price, from_currency="IDR", to_currency="IDR"):
    src = (from_currency or "IDR").upper()
    dst = (to_currency or "IDR").upper()
    if dst not in _CURRENCY_RATES:
        dst = "IDR"
    try:
        val = float(price or 0)
    except (TypeError, ValueError):
        val = 0.0
    if src != dst:
        val = val * (_CURRENCY_RATES.get(src, 1.0) / _CURRENCY_RATES[dst])
    sym = _CURRENCY_SYMBOLS.get(dst, f"{dst} ")
    if dst == "IDR":
        return f"{sym}{int(round(val)):,}".replace(",", ".")
    if dst == "JPY":
        return f"{sym}{int(round(val)):,}"
    return f"{sym}{val:,.2f}"


def delete_notifications_for_subscription(sub_id, user_email):
    with get_connection() as conn:
        conn.execute(
            "DELETE FROM notifications WHERE subscription_id = ? AND user_email = ?",
            (sub_id, user_email),
        )
        conn.commit()


def sync_notifications_for_user(user_email, subscriptions, today_date=None, display_currency="IDR"):
    """Create persistent notification records for upcoming subscription milestones."""
    today = today_date or date.today()
    now_iso = datetime.now().isoformat(timespec="seconds")

    with get_connection() as conn:
        for sub in subscriptions or []:
            due_str = sub.get("next_billing_date") or ""
            sub_id = sub.get("id")
            if sub_id is not None and due_str:
                conn.execute(
                    """
                    DELETE FROM notifications
                    WHERE user_email = ? AND subscription_id = ? AND due_date != ?
                    """,
                    (user_email, sub_id, due_str),
                )

        existing_rows = conn.execute(
            "SELECT notif_key FROM notifications WHERE user_email = ?",
            (user_email,),
        ).fetchall()
        existing = {row["notif_key"] for row in existing_rows}

        for sub in subscriptions or []:
            due_str = sub.get("next_billing_date") or ""
            try:
                due_d = datetime.strptime(due_str[:10], "%Y-%m-%d").date()
            except ValueError:
                continue
            diff_days = (due_d - today).days
            matched = []
            if diff_days < 0:
                matched.append(OVERDUE_MILESTONE)
            else:
                for m_days, m_id, m_title, m_label in NOTIFICATION_MILESTONES:
                    if diff_days == m_days:
                        matched.append((m_id, m_title, m_label))

            for m_id, m_title, m_label in matched:
                notif_key = f"{sub['id']}:{m_id}:{due_str}"
                fmt_price = _format_notif_money(
                    sub.get("price", 0), sub.get("currency", "IDR"), display_currency
                )
                message = f"{sub['name']} ({fmt_price}) — {m_label}"
                if notif_key in existing:
                    conn.execute(
                        """
                        UPDATE notifications
                        SET name = ?, price = ?, currency = ?, message = ?
                        WHERE user_email = ? AND notif_key = ?
                        """,
                        (
                            sub.get("name", ""),
                            float(sub.get("price") or 0),
                            sub.get("currency") or "IDR",
                            message,
                            user_email,
                            notif_key,
                        ),
                    )
                    continue
                conn.execute(
                    """
                    INSERT OR IGNORE INTO notifications (
                        user_email, subscription_id, notif_key, name, price,
                        currency, due_date, milestone, title, message,
                        is_read, is_dismissed, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?)
                    """,
                    (
                        user_email,
                        sub.get("id"),
                        notif_key,
                        sub.get("name", ""),
                        float(sub.get("price") or 0),
                        sub.get("currency") or "IDR",
                        due_str,
                        m_id,
                        m_title,
                        message,
                        now_iso,
                    ),
                )
                existing.add(notif_key)
        conn.commit()


def get_notifications(user_email, include_dismissed=False):
    with get_connection() as conn:
        active_filter = """
            AND (
                subscription_id IS NULL
                OR EXISTS (
                    SELECT 1 FROM subscriptions s
                    WHERE s.id = notifications.subscription_id
                      AND s.user_email = notifications.user_email
                      AND (s.status IS NULL OR s.status = 'active')
                )
            )
        """
        if include_dismissed:
            rows = conn.execute(
                f"""
                SELECT * FROM notifications
                WHERE user_email = ? {active_filter}
                ORDER BY id DESC
                """,
                (user_email,),
            ).fetchall()
        else:
            rows = conn.execute(
                f"""
                SELECT * FROM notifications
                WHERE user_email = ? AND is_dismissed = 0 {active_filter}
                ORDER BY id DESC
                """,
                (user_email,),
            ).fetchall()
    return [dict(row) for row in rows]


def mark_notification_read(notif_id, user_email):
    with get_connection() as conn:
        cursor = conn.execute(
            """
            UPDATE notifications
            SET is_read = 1
            WHERE id = ? AND user_email = ? AND is_dismissed = 0
            """,
            (notif_id, user_email),
        )
        conn.commit()
        return cursor.rowcount


def mark_all_notifications_read(user_email):
    with get_connection() as conn:
        cursor = conn.execute(
            """
            UPDATE notifications
            SET is_read = 1
            WHERE user_email = ? AND is_dismissed = 0 AND is_read = 0
            """,
            (user_email,),
        )
        conn.commit()
        return cursor.rowcount


def dismiss_notifications_bulk(notif_ids, user_email):
    if not notif_ids:
        return 0
    placeholders = ",".join("?" for _ in notif_ids)
    params = [user_email, *notif_ids]
    with get_connection() as conn:
        cursor = conn.execute(
            f"""
            UPDATE notifications
            SET is_dismissed = 1, is_read = 1
            WHERE user_email = ? AND is_dismissed = 0 AND id IN ({placeholders})
            """,
            params,
        )
        conn.commit()
        return cursor.rowcount
