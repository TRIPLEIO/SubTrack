import sqlite3
from datetime import datetime, timedelta

# Nama file database SQLite (otomatis dibuat saat kode dijalankan)
DB_NAME = "subscriptions.db"
TRASH_RETENTION_DAYS = 30


def get_db_connection():
    """Membuka koneksi ke database SQLite."""
    conn = sqlite3.connect(DB_NAME)
    # Mengubah hasil query agar bisa diakses seperti dictionary (misal: row['name'])
    conn.row_factory = sqlite3.Row
    return conn


def _parse_iso_datetime(value):
    """Mengubah string ISO timestamp/tanggal menjadi datetime, atau None jika tidak valid."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None


def _current_timestamp(now=None):
    """Mengembalikan string timestamp ISO (presisi detik) untuk saat ini."""
    dt = now or datetime.now()
    return dt.isoformat(timespec="seconds")


def init_db():
    """Membuat tabel 'subscriptions' jika belum ada dan melakukan migrasi kolom baru."""
    conn = get_db_connection()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            price REAL NOT NULL,
            currency TEXT NOT NULL DEFAULT 'IDR',
            category TEXT NOT NULL,
            billing_cycle TEXT NOT NULL,
            next_billing_date TEXT NOT NULL,
            ended_at TEXT DEFAULT NULL,
            deleted_at TEXT DEFAULT NULL,
            google_event_id TEXT DEFAULT NULL,
            sync_status TEXT NOT NULL DEFAULT 'Local Only'
        )
        """
    )

    existing_cols = {
        row["name"]
        for row in conn.execute("PRAGMA table_info(subscriptions)").fetchall()
    }
    if "currency" not in existing_cols:
        conn.execute(
            "ALTER TABLE subscriptions ADD COLUMN currency TEXT NOT NULL DEFAULT 'IDR'"
        )
    if "ended_at" not in existing_cols:
        conn.execute("ALTER TABLE subscriptions ADD COLUMN ended_at TEXT DEFAULT NULL")
    if "deleted_at" not in existing_cols:
        conn.execute("ALTER TABLE subscriptions ADD COLUMN deleted_at TEXT DEFAULT NULL")
    if "google_event_id" not in existing_cols:
        conn.execute("ALTER TABLE subscriptions ADD COLUMN google_event_id TEXT DEFAULT NULL")
    if "sync_status" not in existing_cols:
        conn.execute(
            "ALTER TABLE subscriptions ADD COLUMN sync_status TEXT NOT NULL DEFAULT 'Local Only'"
        )

    conn.commit()
    conn.close()


def purge_expired_trash(now=None):
    """Menghapus permanen data di sampah yang sudah melewati batas 30 hari."""
    ref_now = now or datetime.now()
    cutoff = ref_now - timedelta(days=TRASH_RETENTION_DAYS)

    conn = get_db_connection()
    rows = conn.execute(
        "SELECT id, deleted_at FROM subscriptions WHERE deleted_at IS NOT NULL"
    ).fetchall()

    expired_ids = []
    for row in rows:
        deleted_dt = _parse_iso_datetime(row["deleted_at"])
        if deleted_dt is not None and deleted_dt <= cutoff:
            expired_ids.append(row["id"])

    if expired_ids:
        placeholders = ",".join("?" for _ in expired_ids)
        conn.execute(
            f"DELETE FROM subscriptions WHERE id IN ({placeholders})", expired_ids
        )
        conn.commit()

    conn.close()
    return len(expired_ids)


def add_subscription(
    name, price, category, billing_cycle, next_billing_date, currency="IDR"
):
    """CREATE: Menambahkan data langganan baru ke database dan mengembalikan ID."""
    conn = get_db_connection()
    cur = conn.execute(
        """
        INSERT INTO subscriptions (name, price, currency, category, billing_cycle, next_billing_date)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (name, price, currency or "IDR", category, billing_cycle, next_billing_date),
    )
    new_id = cur.lastrowid
    conn.commit()
    conn.close()
    return new_id


def get_all_subscriptions():
    """READ: Mengambil semua data langganan aktif dalam bentuk list of dictionary."""
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT * FROM subscriptions
        WHERE deleted_at IS NULL AND ended_at IS NULL
        ORDER BY next_billing_date ASC
        """
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_history_subscriptions():
    """READ (History): Mengambil semua langganan terdahulu (berakhir/dihentikan)."""
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT * FROM subscriptions
        WHERE deleted_at IS NULL AND ended_at IS NOT NULL
        ORDER BY ended_at DESC, id DESC
        """
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_trash_subscriptions(now=None):
    """READ (Trashbin): Membersihkan sampah kedaluwarsa lalu mengambil data di sampah."""
    ref_now = now or datetime.now()
    purge_expired_trash(now=ref_now)

    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT * FROM subscriptions
        WHERE deleted_at IS NOT NULL
        ORDER BY deleted_at DESC, id DESC
        """
    ).fetchall()
    conn.close()

    result = []
    for row in rows:
        item = dict(row)
        deleted_dt = _parse_iso_datetime(item.get("deleted_at"))
        if deleted_dt is not None:
            purge_dt = deleted_dt + timedelta(days=TRASH_RETENTION_DAYS)
            remaining = max(0, (purge_dt.date() - ref_now.date()).days)
            item["days_until_purge"] = remaining
            item["purge_date"] = purge_dt.date().isoformat()
        else:
            item["days_until_purge"] = TRASH_RETENTION_DAYS
            item["purge_date"] = ""
        result.append(item)
    return result


def count_history():
    """Menghitung jumlah langganan di riwayat."""
    conn = get_db_connection()
    row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM subscriptions WHERE deleted_at IS NULL AND ended_at IS NOT NULL"
    ).fetchone()
    conn.close()
    return row["cnt"] if row else 0


def count_trash(now=None):
    """Membersihkan sampah kedaluwarsa lalu menghitung jumlah item di sampah."""
    purge_expired_trash(now=now)
    conn = get_db_connection()
    row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM subscriptions WHERE deleted_at IS NOT NULL"
    ).fetchone()
    conn.close()
    return row["cnt"] if row else 0


def get_subscription_by_id(sub_id):
    """READ (Single): Mengambil 1 data langganan berdasarkan ID (untuk fitur Edit)."""
    conn = get_db_connection()
    row = conn.execute(
        "SELECT * FROM subscriptions WHERE id = ? AND deleted_at IS NULL", (sub_id,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def update_subscription(
    sub_id, name, price, category, billing_cycle, next_billing_date, currency="IDR"
):
    """UPDATE: Memperbarui data langganan yang sudah ada berdasarkan ID."""
    conn = get_db_connection()
    conn.execute(
        """
        UPDATE subscriptions
        SET name = ?, price = ?, currency = ?, category = ?, billing_cycle = ?, next_billing_date = ?
        WHERE id = ?
        """,
        (
            name,
            price,
            currency or "IDR",
            category,
            billing_cycle,
            next_billing_date,
            sub_id,
        ),
    )
    conn.commit()
    conn.close()


def archive_subscription(sub_id, ended_at=None):
    """HISTORY: Memindahkan langganan aktif ke riwayat (past subscription)."""
    ts = ended_at or _current_timestamp()
    conn = get_db_connection()
    conn.execute(
        "UPDATE subscriptions SET ended_at = ? WHERE id = ? AND deleted_at IS NULL",
        (ts, sub_id),
    )
    conn.commit()
    conn.close()


def restore_from_history(sub_id):
    """HISTORY: Mengaktifkan kembali langganan dari riwayat ke daftar aktif."""
    conn = get_db_connection()
    conn.execute(
        "UPDATE subscriptions SET ended_at = NULL WHERE id = ? AND deleted_at IS NULL",
        (sub_id,),
    )
    conn.commit()
    conn.close()


def delete_subscription(sub_id, deleted_at=None):
    """SOFT DELETE: Memindahkan langganan ke sampah (disimpan 30 hari)."""
    ts = deleted_at or _current_timestamp()
    conn = get_db_connection()
    conn.execute(
        "UPDATE subscriptions SET deleted_at = ? WHERE id = ?",
        (ts, sub_id),
    )
    conn.commit()
    conn.close()


def restore_subscription(sub_id):
    """TRASHBIN: Memulihkan langganan dari sampah."""
    conn = get_db_connection()
    conn.execute(
        "UPDATE subscriptions SET deleted_at = NULL WHERE id = ?",
        (sub_id,),
    )
    conn.commit()
    conn.close()


def permanent_delete_subscription(sub_id):
    """HARD DELETE: Menghapus permanen 1 data langganan dari sampah."""
    conn = get_db_connection()
    conn.execute("DELETE FROM subscriptions WHERE id = ?", (sub_id,))
    conn.commit()
    conn.close()


def empty_trash():
    """HARD DELETE: Mengosongkan seluruh isi sampah secara permanen."""
    conn = get_db_connection()
    conn.execute("DELETE FROM subscriptions WHERE deleted_at IS NOT NULL")
    conn.commit()
    conn.close()


def batch_archive_subscriptions(sub_ids, ended_at=None):
    """HISTORY (Batch): Memindahkan banyak langganan aktif ke riwayat sekaligus."""
    if not sub_ids:
        return 0
    ts = ended_at or _current_timestamp()
    placeholders = ",".join("?" for _ in sub_ids)
    conn = get_db_connection()
    cur = conn.execute(
        f"UPDATE subscriptions SET ended_at = ? WHERE id IN ({placeholders}) AND deleted_at IS NULL",
        [ts, *sub_ids],
    )
    conn.commit()
    count = cur.rowcount
    conn.close()
    return count


def batch_delete_subscriptions(sub_ids, deleted_at=None):
    """SOFT DELETE (Batch): Memindahkan banyak langganan ke sampah sekaligus."""
    if not sub_ids:
        return 0
    ts = deleted_at or _current_timestamp()
    placeholders = ",".join("?" for _ in sub_ids)
    conn = get_db_connection()
    cur = conn.execute(
        f"UPDATE subscriptions SET deleted_at = ? WHERE id IN ({placeholders})",
        [ts, *sub_ids],
    )
    conn.commit()
    count = cur.rowcount
    conn.close()
    return count


def export_all_records():
    """BACKUP: Mengambil seluruh data langganan (aktif, riwayat, sampah) untuk ekspor offline."""
    conn = get_db_connection()
    rows = conn.execute("SELECT * FROM subscriptions ORDER BY id ASC").fetchall()
    conn.close()
    return [dict(row) for row in rows]


def restore_all_records(records):
    """RESTORE: Mengimpor ulang seluruh data langganan dari file backup JSON lokal."""
    required = {"name", "price", "category", "billing_cycle", "next_billing_date"}
    cleaned = []
    for item in records:
        if not isinstance(item, dict) or not required.issubset(item.keys()):
            raise ValueError("Format data backup tidak valid")
        cleaned.append(
            (
                str(item["name"]),
                float(item["price"]),
                str(item.get("currency") or "IDR"),
                str(item["category"]),
                str(item["billing_cycle"]),
                str(item["next_billing_date"]),
                item.get("ended_at"),
                item.get("deleted_at"),
            )
        )

    conn = get_db_connection()
    try:
        conn.execute("DELETE FROM subscriptions")
        conn.executemany(
            """
            INSERT INTO subscriptions (
                name, price, currency, category, billing_cycle, next_billing_date, ended_at, deleted_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            cleaned,
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return len(cleaned)


def update_sync_state(sub_id, google_event_id, sync_status):
    """SYNC: Memperbarui google_event_id dan sync_status untuk 1 langganan."""
    conn = get_db_connection()
    conn.execute(
        "UPDATE subscriptions SET google_event_id = ?, sync_status = ? WHERE id = ?",
        (google_event_id, sync_status, sub_id),
    )
    conn.commit()
    conn.close()


def clear_all_sync_states():
    """SYNC: Mengembalikan status sync semua langganan ke 'Local Only' saat keluar ke Guest Mode."""
    conn = get_db_connection()
    conn.execute(
        "UPDATE subscriptions SET google_event_id = NULL, sync_status = 'Local Only'"
    )
    conn.commit()
    conn.close()


# Blok ini hanya jalan kalau kamu mengetes file database.py secara langsung
if __name__ == "__main__":
    init_db()
    print("Database dan tabel 'subscriptions' berhasil dibuat!")
