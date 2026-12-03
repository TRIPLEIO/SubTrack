import csv
import io
import json
import os
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, jsonify, Response, session
import database as db
import auth
import calendar_sync

# Coba impor modul reminder.py dari Anggota 3.
# Jika belum ada (belum di-merge), pakai fungsi sementara agar backend tetap jalan.
try:
    import reminder
except ImportError:
    reminder = None

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or "subtrack-local-dev-secret-key"

# Pastikan tabel database sudah siap saat server dinyalakan
db.init_db()


@app.context_processor
def inject_auth_state():
    """Menyediakan status Guest Mode vs. Signed-In Mode di seluruh template."""
    return {"auth_state": auth.get_auth_state(session)}


CURRENCY_RATES = {
    "IDR": 1,
    "USD": 18100,
    "EUR": 21000,
    "GBP": 24300,
    "CNY": 2650,
    "JPY": 116,
}


@app.template_filter("format_currency")
def format_currency_filter(amount, code="IDR"):
    """Memformat nominal uang secara konsisten dalam Rupiah (Rp), mis. Rp 365.000."""
    rate = CURRENCY_RATES.get((code or "IDR").upper(), 1)
    val = round(float(amount or 0) * rate)
    sign = "-" if val < 0 else ""
    int_part = f"{abs(val):,}".replace(",", ".")
    return f"{sign}Rp {int_part}"


def _sync_if_signed_in(sub_id):
    """Helper: menyinkronkan 1 langganan jika pengguna sedang Signed-In Mode."""
    token = auth.get_valid_access_token(session)
    if not token:
        return
    sub = db.get_subscription_by_id(sub_id)
    if sub:
        calendar_sync.sync_subscription(sub, token, db)


def _unsync_if_signed_in(sub_id):
    """Helper: menghapus event Google Calendar terkait jika sedang Signed-In Mode."""
    token = auth.get_valid_access_token(session)
    if not token:
        return
    sub = db.get_subscription_by_id(sub_id)
    if sub and sub.get("google_event_id"):
        calendar_sync.delete_calendar_event(sub, token, db)


MONTH_NAMES = [
    "Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
    "Jul", "Agu", "Sep", "Okt", "Nov", "Des",
]


def format_date_id(iso_str):
    """Memformat string tanggal/datetime ISO menjadi '5 Des 2026'."""
    if not iso_str:
        return "-"
    try:
        dt = datetime.fromisoformat(str(iso_str)[:19])
        return f"{dt.day} {MONTH_NAMES[dt.month - 1]} {dt.year}"
    except ValueError:
        return str(iso_str)[:10]


@app.route("/")
def index():
    """Halaman utama: menampilkan semua daftar langganan aktif & ringkasan biaya."""
    trash_count = db.count_trash()
    history_count = db.count_history()
    subscriptions = db.get_all_subscriptions()

    # Jika modul reminder.py sudah tersedia, proses data untuk status H-3 & total biaya
    if reminder:
        subscriptions = reminder.process_subscriptions(subscriptions)
        total_monthly = reminder.calculate_monthly_total(subscriptions)
        total_yearly = reminder.calculate_yearly_total(subscriptions)
        due_count = reminder.count_due(subscriptions)
    else:
        total_monthly = sum(sub["price"] for sub in subscriptions)
        total_yearly = total_monthly * 12
        due_count = 0

    # Daftar kategori unik untuk dropdown filter di halaman utama
    categories = sorted({sub["category"] for sub in subscriptions})

    return render_template(
        "index.html",
        subscriptions=subscriptions,
        total_monthly=total_monthly,
        total_yearly=total_yearly,
        due_count=due_count,
        categories=categories,
        history_count=history_count,
        trash_count=trash_count,
    )


@app.route("/add", methods=["GET", "POST"])
def add():
    """Halaman & proses tambah langganan baru."""
    if request.method == "POST":
        name = request.form["name"]
        price = float(request.form["price"])
        currency = request.form.get("currency", "IDR")
        category = request.form["category"]
        billing_cycle = request.form["billing_cycle"]
        next_billing_date = request.form["next_billing_date"]

        new_id = db.add_subscription(
            name, price, category, billing_cycle, next_billing_date, currency=currency
        )
        _sync_if_signed_in(new_id)
        return redirect(url_for("index"))

    # Jika GET, tampilkan halaman form kosong
    return render_template("form.html", subscription=None)


@app.route("/edit/<int:sub_id>", methods=["GET", "POST"])
def edit(sub_id):
    """Halaman & proses edit langganan berdasarkan ID."""
    subscription = db.get_subscription_by_id(sub_id)
    if not subscription:
        return "Langganan tidak ditemukan", 404

    if request.method == "POST":
        name = request.form["name"]
        price = float(request.form["price"])
        currency = request.form.get("currency", "IDR")
        category = request.form["category"]
        billing_cycle = request.form["billing_cycle"]
        next_billing_date = request.form["next_billing_date"]

        db.update_subscription(
            sub_id,
            name,
            price,
            category,
            billing_cycle,
            next_billing_date,
            currency=currency,
        )
        _sync_if_signed_in(sub_id)
        return redirect(url_for("index"))

    # Jika GET, tampilkan form yang sudah terisi data lama
    return render_template("form.html", subscription=subscription)


@app.route("/archive/<int:sub_id>", methods=["POST"])
def archive(sub_id):
    """Memindahkan langganan aktif ke riwayat (past subscription)."""
    _unsync_if_signed_in(sub_id)
    db.archive_subscription(sub_id)
    return redirect(url_for("index"))


@app.route("/history")
def history():
    """Halaman riwayat langganan terdahulu (past subscriptions)."""
    trash_count = db.count_trash()
    items = db.get_history_subscriptions()
    for item in items:
        item["ended_label"] = format_date_id(item.get("ended_at"))
        item["billing_label"] = format_date_id(item.get("next_billing_date"))
    return render_template(
        "history.html",
        subscriptions=items,
        trash_count=trash_count,
    )


@app.route("/history/restore/<int:sub_id>", methods=["POST"])
def history_restore(sub_id):
    """Mengaktifkan kembali langganan dari riwayat."""
    db.restore_from_history(sub_id)
    _sync_if_signed_in(sub_id)
    return redirect(url_for("history"))


@app.route("/delete/<int:sub_id>", methods=["POST"])
def delete(sub_id):
    """Soft delete: memindahkan langganan ke sampah (30 hari sebelum dihapus permanen)."""
    _unsync_if_signed_in(sub_id)
    db.delete_subscription(sub_id)
    next_page = request.form.get("next")
    if next_page == "history":
        return redirect(url_for("history"))
    return redirect(url_for("index"))


@app.route("/trash")
def trash():
    """Halaman sampah (Trashbin): menampilkan item yang akan dihapus permanen dalam 30 hari."""
    items = db.get_trash_subscriptions()
    for item in items:
        item["deleted_label"] = format_date_id(item.get("deleted_at"))
        item["purge_label"] = format_date_id(item.get("purge_date"))
        days = item.get("days_until_purge", db.TRASH_RETENTION_DAYS)
        if days == 0:
            item["purge_countdown"] = "Dihapus hari ini"
        elif days == 1:
            item["purge_countdown"] = "1 hari lagi"
        else:
            item["purge_countdown"] = f"{days} hari lagi"
    return render_template(
        "trash.html",
        subscriptions=items,
        retention_days=db.TRASH_RETENTION_DAYS,
    )


@app.route("/trash/restore/<int:sub_id>", methods=["POST"])
def trash_restore(sub_id):
    """Memulihkan langganan dari sampah."""
    db.restore_subscription(sub_id)
    return redirect(url_for("trash"))


@app.route("/trash/delete/<int:sub_id>", methods=["POST"])
def trash_delete(sub_id):
    """Menghapus permanen 1 langganan dari sampah."""
    db.permanent_delete_subscription(sub_id)
    return redirect(url_for("trash"))


@app.route("/trash/empty", methods=["POST"])
def trash_empty():
    """Mengosongkan seluruh isi sampah secara permanen."""
    db.empty_trash()
    return redirect(url_for("trash"))


@app.route("/batch/archive", methods=["POST"])
def batch_archive():
    """Memindahkan beberapa langganan terpilih ke riwayat sekaligus."""
    raw_ids = request.form.getlist("ids")
    sub_ids = [int(i) for i in raw_ids if str(i).isdigit()]
    for sid in sub_ids:
        _unsync_if_signed_in(sid)
    db.batch_archive_subscriptions(sub_ids)
    return redirect(url_for("index"))


@app.route("/batch/delete", methods=["POST"])
def batch_delete():
    """Memindahkan beberapa langganan terpilih ke sampah sekaligus."""
    raw_ids = request.form.getlist("ids")
    sub_ids = [int(i) for i in raw_ids if str(i).isdigit()]
    for sid in sub_ids:
        _unsync_if_signed_in(sid)
    db.batch_delete_subscriptions(sub_ids)
    return redirect(url_for("index"))


@app.route("/api/backup", methods=["GET"])
def api_backup():
    """Ekspor seluruh data lokal (aktif, riwayat, sampah) sebagai file JSON portabel."""
    db.purge_expired_trash()
    payload = {
        "app": "SubTrack",
        "version": 1,
        "offline": True,
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "subscriptions": db.export_all_records(),
    }
    filename = f"subtrack-backup-{datetime.now().strftime('%Y-%m-%d')}.json"
    return Response(
        json.dumps(payload, indent=2, ensure_ascii=False),
        mimetype="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.route("/api/restore", methods=["POST"])
def api_restore():
    """Impor ulang data lokal dari file JSON backup tanpa koneksi internet."""
    try:
        if "file" in request.files and request.files["file"].filename:
            raw = request.files["file"].read().decode("utf-8")
            payload = json.loads(raw)
        else:
            payload = request.get_json(silent=True) or {}

        if isinstance(payload, list):
            records = payload
        elif isinstance(payload, dict) and isinstance(payload.get("subscriptions"), list):
            records = payload["subscriptions"]
        else:
            return jsonify({"ok": False, "error": "Format file backup tidak dikenali"}), 400

        count = db.restore_all_records(records)
        return jsonify({"ok": True, "count": count})
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400


@app.route("/api/export/report", methods=["GET"])
def api_export_report():
    """Ekspor ringkasan laporan lokal dalam format CSV atau JSON."""
    fmt = (request.args.get("format") or "csv").lower()
    db.purge_expired_trash()
    active = db.get_all_subscriptions()
    history_items = db.get_history_subscriptions()
    trash_items = db.get_trash_subscriptions()

    total_monthly = (
        reminder.calculate_monthly_total(active)
        if reminder
        else round(sum(s["price"] for s in active), 2)
    )
    total_yearly = (
        reminder.calculate_yearly_total(active)
        if reminder
        else round(total_monthly * 12, 2)
    )
    date_tag = datetime.now().strftime("%Y-%m-%d")

    def _status_of(item):
        if item.get("deleted_at"):
            return "trash"
        if item.get("ended_at"):
            return "history"
        return "active"

    all_rows = db.export_all_records()

    if fmt == "json":
        report = {
            "app": "SubTrack",
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "summary": {
                "active_count": len(active),
                "history_count": len(history_items),
                "trash_count": len(trash_items),
                "total_monthly_estimate": total_monthly,
                "total_yearly_estimate": total_yearly,
            },
            "items": [{**row, "state": _status_of(row)} for row in all_rows],
        }
        return Response(
            json.dumps(report, indent=2, ensure_ascii=False),
            mimetype="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="subtrack-report-{date_tag}.json"'
            },
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["ID", "Name", "Price", "Currency", "Category", "Billing Cycle", "Next Billing Date", "State", "Ended At", "Deleted At"]
    )
    for row in all_rows:
        writer.writerow(
            [
                row.get("id"),
                row.get("name"),
                row.get("price"),
                row.get("currency") or "IDR",
                row.get("category"),
                row.get("billing_cycle"),
                row.get("next_billing_date"),
                _status_of(row),
                row.get("ended_at") or "",
                row.get("deleted_at") or "",
            ]
        )
    return Response(
        buf.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="subtrack-report-{date_tag}.csv"'
        },
    )


@app.route("/api/subscriptions", methods=["GET"])
def api_get_subscriptions():
    """Endpoint JSON untuk tes mandiri backend & kebutuhan JavaScript (Anggota 3)."""
    subscriptions = db.get_all_subscriptions()
    if reminder:
        subscriptions = reminder.process_subscriptions(subscriptions)
    return jsonify(subscriptions)


@app.route("/auth/status", methods=["GET"])
def auth_status():
    """Mengembalikan status Guest Mode vs. Signed-In Mode."""
    return jsonify(auth.get_auth_state(session))


@app.route("/auth/guest", methods=["POST"])
def auth_guest():
    """Beralih ke Guest Mode (offline/lokal) tanpa menghapus langganan lokal."""
    clear_data = request.form.get("clear_data") == "1" or (
        request.is_json and (request.get_json(silent=True) or {}).get("clear_data")
    )
    auth.set_guest_mode(session)
    if clear_data:
        db.restore_all_records([])
    else:
        db.clear_all_sync_states()
    if request.is_json:
        return jsonify({"ok": True, **auth.get_auth_state(session)})
    return redirect(url_for("index"))


@app.route("/auth/google/login", methods=["GET"])
def auth_google_login():
    """Memulai alur Google OAuth 2.0 dengan scope minimal calendar.events."""
    if not auth.is_oauth_configured():
        return redirect(url_for("index", auth_error="unconfigured"))
    redirect_uri = url_for("auth_google_callback", _external=True)
    return redirect(auth.build_authorization_url(session, redirect_uri))


@app.route("/auth/google/callback", methods=["GET"])
def auth_google_callback():
    """Menangani callback Google OAuth 2.0 dan menyimpan token sesi."""
    expected_state = session.get("oauth_state")
    got_state = request.args.get("state")
    code = request.args.get("code")
    if not code or not expected_state or got_state != expected_state:
        return redirect(url_for("index", auth_error="invalid_state"))

    redirect_uri = url_for("auth_google_callback", _external=True)
    try:
        tokens = auth.exchange_code_for_tokens(code, redirect_uri)
        auth.set_signed_in_session(session, tokens)
        session.pop("oauth_state", None)
        return redirect(url_for("index", auth="signed_in"))
    except Exception:
        return redirect(url_for("index", auth_error="token_exchange"))


@app.route("/auth/logout", methods=["POST"])
def auth_logout():
    """Keluar dari Google Account ke Guest Mode tanpa menghapus data lokal."""
    auth.set_guest_mode(session)
    db.clear_all_sync_states()
    if request.is_json:
        return jsonify({"ok": True, **auth.get_auth_state(session)})
    return redirect(url_for("index"))


@app.route("/api/calendar/sync", methods=["POST"])
def api_calendar_sync_all():
    """Menyinkronkan seluruh langganan aktif ke Google Calendar (Signed-In Mode only)."""
    if not auth.is_signed_in(session):
        return (
            jsonify(
                {
                    "ok": False,
                    "error": "Sign-in required for Google Calendar sync",
                }
            ),
            401,
        )
    token = auth.get_valid_access_token(session)
    if not token:
        return (
            jsonify(
                {
                    "ok": False,
                    "error": "Session expired or offline. Please sign in again.",
                }
            ),
            401,
        )
    summary = calendar_sync.sync_all_subscriptions(token, db)
    return jsonify({"ok": True, **summary})


@app.route("/api/calendar/sync/<int:sub_id>", methods=["POST"])
def api_calendar_sync_one(sub_id):
    """Menyinkronkan 1 langganan ke Google Calendar (Signed-In Mode only)."""
    if not auth.is_signed_in(session):
        return (
            jsonify(
                {
                    "ok": False,
                    "error": "Sign-in required for Google Calendar sync",
                }
            ),
            401,
        )
    sub = db.get_subscription_by_id(sub_id)
    if not sub:
        return jsonify({"ok": False, "error": "Subscription not found"}), 404
    token = auth.get_valid_access_token(session)
    if not token:
        return jsonify({"ok": False, "error": "Session expired or offline."}), 401
    status, event_id = calendar_sync.sync_subscription(sub, token, db)
    return jsonify({"ok": status == "Synced", "status": status, "event_id": event_id})


if __name__ == "__main__":
    # debug=True agar server otomatis restart setiap kali kode diubah
    app.run(debug=True)
