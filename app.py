import csv
import hmac
import io
import json
import math
import os
from datetime import date, datetime
from functools import wraps
from urllib.parse import urlparse
from flask import (
    Flask,
    Response,
    render_template,
    request,
    redirect,
    url_for,
    jsonify,
    session,
)
from werkzeug.middleware.proxy_fix import ProxyFix
import database as db
import gcal_service as gcal

try:
    import reminder
except ImportError:
    reminder = None

DEFAULT_DEV_SECRET_KEY = "subtrack-dev-secret-key"


def _is_production_https():
    """Aktifkan Secure cookie hanya saat production/HTTPS agar localhost HTTP tetap lancar."""
    explicit = (os.environ.get("SESSION_COOKIE_SECURE") or "").strip().lower()
    if explicit in ("1", "true", "yes"):
        return True
    if explicit in ("0", "false", "no"):
        return False
    return bool(
        os.environ.get("RENDER")
        or os.environ.get("PYTHONANYWHERE_DOMAIN")
        or (os.environ.get("FLASK_ENV") or "").strip().lower() == "production"
        or (os.environ.get("ENV") or "").strip().lower() == "production"
    )


app = Flask(__name__)
app.secret_key = (
    os.environ.get("SECRET_KEY")
    or os.environ.get("FLASK_SECRET_KEY")
    or DEFAULT_DEV_SECRET_KEY
)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=_is_production_https(),
)
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

db.init_db()

CURRENCY_SYMBOLS = {
    "IDR": "Rp ",
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "CNY": "¥",
    "JPY": "¥",
}

TRANSLATIONS = {
    "id": {
        "tagline": "Langganan rapi, dompet terkendali.",
        "monthly_spending": "Total pengeluaran bulanan",
        "per_month": "/ bln",
        "yearly_estimate": "Estimasi per tahun:",
        "active_subs": "Langganan aktif:",
        "services": "layanan",
        "fx_note": "Termasuk mata uang asing, dikonversi dengan kurs perkiraan.",
        "empty_meta": "Rp 0 / tahun • 0 langganan aktif",
        "search_placeholder": "Cari langganan...",
        "all_categories": "Semua kategori",
        "sort_date": "Jatuh tempo terdekat",
        "sort_price_desc": "Biaya termahal",
        "sort_price_asc": "Biaya termurah",
        "sort_name": "Nama (A–Z)",
        "filter_all": "Semua",
        "filter_monthly": "Bulanan",
        "filter_yearly": "Tahunan",
        "due_soon": "Jatuh Tempo ≤ 3 Hari",
        "needs_attention": "perlu perhatian",
        "your_subs": "Langganan kamu",
        "no_results": "Tidak ada langganan yang cocok. Coba kata kunci atau filter lain.",
        "empty_title": "Belum ada langganan tercatat",
        "empty_desc": "Mulai dari Spotify, Netflix, atau layanan favoritmu. Semua tagihan, satu tempat.",
        "empty_note": "Lebih teratur, tanpa biaya tersembunyi.",
        "add_sub": "Tambah langganan",
        "add_first_sub": "Tambah langganan pertama",
        "edit_sub": "Edit Langganan",
        "form_sub": "Catat sekali. Jangan lewatkan tagihan lagi.",
        "back": "Kembali",
        "service_name": "Nama Layanan",
        "price_cost": "Harga / Biaya",
        "billing_cycle": "Siklus Tagihan",
        "monthly": "Bulanan",
        "yearly": "Tahunan",
        "next_billing": "Tanggal Tagihan Berikutnya",
        "category": "Kategori",
        "auto_reminder": "Pengingat otomatis H-3 sebelum tagihan berikutnya.",
        "cancel": "Batal",
        "save": "Simpan",
        "history_title": "Riwayat Langganan",
        "history_sub": "Catatan langganan terdahulu yang sudah berakhir atau dihentikan.",
        "past_subs": "Langganan Terdahulu",
        "history_empty_title": "Belum ada riwayat langganan",
        "history_empty_desc": "Langganan yang kamu akhiri dari dashboard akan tersimpan di sini sebagai arsip.",
        "trash_title": "Sampah",
        "trash_sub_pre": "Langganan yang dihapus disimpan selama",
        "trash_sub_post": "hari sebelum dihapus permanen.",
        "trash_empty_btn": "Kosongkan Sampah",
        "trash_empty_title": "Sampah kosong",
        "trash_empty_desc_pre": "Tidak ada langganan yang dihapus. Item yang kamu hapus akan muncul di sini selama",
        "trash_empty_desc_post": "hari.",
        "prefs_title": "Preferensi",
        "appearance": "Tampilan",
        "light_mode": "Mode Terang",
        "dark_mode": "Mode Gelap",
        "accent_color": "Warna Aksen",
        "language": "Bahasa / Language",
        "lang_id": "Bahasa Indonesia",
        "lang_en": "English",
        "notif_title": "Notifikasi Tagihan",
        "notif_sub": "Hari Ini, H-1, H-3 & H-7",
        "desktop_notif": "Notifikasi desktop",
        "mark_all_read": "Tandai semua dibaca",
        "select_all": "Pilih Semua",
        "dismiss_selected": "Tutup Terpilih",
        "notif_empty": "Tidak ada pengingat tagihan untuk Hari Ini, 1, 3, atau 7 hari lagi.",
        "sign_out": "Keluar",
        "calendar_active": "Calendar aktif",
        "guest_mode": "Mode Guest",
        "guest_banner_desc": "Data lokal aktif · Google Calendar sync nonaktif",
        "sign_in_google": "Masuk dengan Google",
        "continue_guest": "Lanjut sebagai Guest",
        "login_desc": "Catat semua langgananmu di satu tempat. Masuk dengan Google untuk sinkronisasi otomatis ke Google Calendar, atau coba langsung dalam Mode Guest.",
        "login_guest_note": "Semua langganan & pengingat tersimpan lokal di perangkat. Sinkronisasi Google Calendar dilewati hingga kamu masuk dengan Google.",
        "login_hint": "Jika muncul peringatan Google saat login, klik Advanced → Go to SubTrack untuk melanjutkan.",
        "select": "Pilih",
        "reset": "Reset",
        "archive": "Arsipkan",
        "delete": "Hapus",
        "restore_selected": "Pulihkan Terpilih",
        "ended_on": "Berakhir",
        "ended_badge": "Selesai",
        "deleted_on": "Dihapus",
        "trash_items_suffix": "item di Sampah",
        "trash_notice_pre": "Item di Sampah akan otomatis terhapus permanen setelah",
        "trash_notice_post": "hari.",
        "selected_word": "dipilih",
    },
    "en": {
        "tagline": "Tidy subscriptions, controlled wallet.",
        "monthly_spending": "Total monthly spending",
        "per_month": "/ mo",
        "yearly_estimate": "Yearly estimate:",
        "active_subs": "Active subscriptions:",
        "services": "services",
        "fx_note": "Includes foreign currencies, converted using estimated rates.",
        "empty_meta": "Rp 0 / year • 0 active subscriptions",
        "search_placeholder": "Search subscriptions...",
        "all_categories": "All categories",
        "sort_date": "Soonest due date",
        "sort_price_desc": "Highest cost",
        "sort_price_asc": "Lowest cost",
        "sort_name": "Name (A–Z)",
        "filter_all": "All",
        "filter_monthly": "Monthly",
        "filter_yearly": "Yearly",
        "due_soon": "Due ≤ 3 Days",
        "needs_attention": "need attention",
        "your_subs": "Your subscriptions",
        "no_results": "No matching subscriptions. Try a different keyword or filter.",
        "empty_title": "No subscriptions recorded yet",
        "empty_desc": "Start with Spotify, Netflix, or your favorite service. All bills in one place.",
        "empty_note": "Better organized, no hidden fees.",
        "add_sub": "Add subscription",
        "add_first_sub": "Add first subscription",
        "edit_sub": "Edit Subscription",
        "form_sub": "Log it once. Never miss a bill again.",
        "back": "Back",
        "service_name": "Service Name",
        "price_cost": "Price / Cost",
        "billing_cycle": "Billing Cycle",
        "monthly": "Monthly",
        "yearly": "Yearly",
        "next_billing": "Next Billing Date",
        "category": "Category",
        "auto_reminder": "Automatic reminder 3 days before the next due date.",
        "cancel": "Cancel",
        "save": "Save",
        "history_title": "Subscription History",
        "history_sub": "Record of past subscriptions that have ended or been stopped.",
        "past_subs": "Past Subscriptions",
        "history_empty_title": "No subscription history yet",
        "history_empty_desc": "Subscriptions you end from the dashboard are archived here.",
        "trash_title": "Trash",
        "trash_sub_pre": "Deleted subscriptions are kept for",
        "trash_sub_post": "days before permanent deletion.",
        "trash_empty_btn": "Empty Trash",
        "trash_empty_title": "Trash is empty",
        "trash_empty_desc_pre": "No deleted subscriptions. Deleted items appear here for",
        "trash_empty_desc_post": "days.",
        "prefs_title": "Preferences",
        "appearance": "Appearance",
        "light_mode": "Light Mode",
        "dark_mode": "Dark Mode",
        "accent_color": "Accent Color",
        "language": "Language / Bahasa",
        "lang_id": "Bahasa Indonesia",
        "lang_en": "English",
        "notif_title": "Payment Notifications",
        "notif_sub": "Due Today, 1 Day, 3 Days & 7 Days Away",
        "desktop_notif": "Desktop notifications",
        "mark_all_read": "Mark all read",
        "select_all": "Select All",
        "dismiss_selected": "Dismiss Selected",
        "notif_empty": "No upcoming payment alerts for Today, 1, 3, or 7 days away.",
        "sign_out": "Sign out",
        "calendar_active": "Calendar active",
        "guest_mode": "Guest Mode",
        "guest_banner_desc": "Local storage active · Google Calendar sync off",
        "sign_in_google": "Sign in with Google",
        "continue_guest": "Continue as Guest",
        "login_desc": "Track all your subscriptions in one place. Sign in with Google for automatic Google Calendar sync, or try it right away in Guest Mode.",
        "login_guest_note": "All subscriptions & reminders stay stored locally on this device. Google Calendar sync is skipped until you sign in with Google.",
        "login_hint": "If Google shows a verification warning on sign-in, click Advanced → Go to SubTrack to continue.",
        "select": "Select",
        "reset": "Reset",
        "archive": "Archive",
        "delete": "Delete",
        "restore_selected": "Restore Selected",
        "ended_on": "Ended",
        "ended_badge": "Ended",
        "deleted_on": "Deleted",
        "trash_items_suffix": "items in Trash",
        "trash_notice_pre": "Items in Trash are permanently deleted automatically after",
        "trash_notice_post": "days.",
        "selected_word": "selected",
    },
}


def get_current_lang():
    lang = session.get("lang", "id")
    return lang if lang in TRANSLATIONS else "id"


@app.context_processor
def inject_auth_state():
    """Menyediakan variabel auth_state dan terjemahan (lang, t) untuk seluruh template V3."""
    user = gcal.get_current_user()
    signed_in = gcal.is_connected() and bool(user)
    is_guest = gcal.is_guest() if hasattr(gcal, "is_guest") else (bool(session.get("is_guest")) and not signed_in)
    lang = get_current_lang()
    return {
        "auth_state": {
            "signed_in": signed_in,
            "is_guest": is_guest,
            "oauth_configured": gcal.is_configured(),
            "user": user,
        },
        "lang": lang,
        "t": TRANSLATIONS[lang],
    }


@app.template_filter("format_currency")
def format_currency(amount, currency="IDR"):
    code = (currency or "IDR").upper()
    sym = CURRENCY_SYMBOLS.get(code, f"{code} ")
    try:
        val = float(amount)
    except (TypeError, ValueError):
        return f"{sym}0"
    if code in ("IDR", "JPY"):
        return f"{sym}{int(round(val)):,}".replace(",", ".")
    return f"{sym}{val:,.2f}"


def login_required(f):
    """Melindungi halaman agar hanya bisa diakses oleh user yang sudah login."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not gcal.get_current_user():
            if request.path.startswith("/api/"):
                return jsonify({"ok": False, "error": "Authentication required"}), 401
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function


@app.route("/login")
def login():
    if gcal.get_current_user():
        return redirect(url_for("index"))
    return render_template("login.html")


@app.route("/logout", methods=["GET", "POST"])
def logout():
    gcal.logout()
    return redirect(url_for("login"))


@app.route("/auth/guest", methods=["POST"])
def auth_guest():
    gcal.set_guest_session()
    if request.is_json:
        return jsonify({"ok": True, "mode": "guest"})
    return redirect(url_for("index"))


@app.route("/")
@login_required
def index():
    current_user = gcal.get_current_user()
    email = current_user["email"]
    subscriptions = db.get_all_subscriptions(email)
    history_count = len(db.get_history_subscriptions(email))
    trash_count = len(db.get_trash_subscriptions(email))

    if reminder:
        subscriptions = reminder.process_subscriptions(subscriptions)
        total_monthly = reminder.calculate_monthly_total(subscriptions)
        total_yearly = reminder.calculate_yearly_total(subscriptions)
        due_count = reminder.count_due(subscriptions)
    else:
        total_monthly = sum(sub["price"] for sub in subscriptions)
        total_yearly = total_monthly * 12
        due_count = 0

    categories = sorted({sub["category"] for sub in subscriptions})

    return render_template(
        "index.html",
        subscriptions=subscriptions,
        total_monthly=total_monthly,
        total_yearly=total_yearly,
        due_count=due_count,
        categories=categories,
        current_user=current_user,
        history_count=history_count,
        trash_count=trash_count,
    )


@app.route("/connect-calendar")
def connect_calendar():
    if not gcal.is_configured():
        return redirect(url_for("login"))
    redirect_uri = url_for("oauth2callback", _external=True)
    auth_url, state, code_verifier = gcal.get_auth_url(redirect_uri)
    session["oauth_state"] = state
    session["code_verifier"] = code_verifier
    return redirect(auth_url)


@app.route("/oauth2callback")
def oauth2callback():
    expected_state = session.pop("oauth_state", None)
    code_verifier = session.pop("code_verifier", None)
    provided_state = request.args.get("state") or ""
    state_valid = bool(expected_state) and hmac.compare_digest(
        str(expected_state), str(provided_state)
    )
    if (
        not gcal.is_configured()
        or request.args.get("error")
        or not request.args.get("code")
        or not state_valid
    ):
        return redirect(url_for("index" if gcal.get_current_user() else "login"))
    was_guest = bool(session.get("is_guest"))
    redirect_uri = url_for("oauth2callback", _external=True)
    try:
        gcal.save_token_from_callback(
            request.url,
            redirect_uri,
            expected_state,
            code_verifier,
        )
    except Exception as e:
        print("Gagal menyelesaikan Google OAuth callback:", e)
        return redirect(url_for("index" if gcal.get_current_user() else "login"))
    if was_guest:
        new_user = gcal.get_current_user()
        guest_email = getattr(gcal, "GUEST_USER", {}).get("email", "guest@subtrack.local")
        if new_user and new_user.get("email") and new_user["email"] != guest_email:
            with db.get_connection() as conn:
                conn.execute(
                    "UPDATE subscriptions SET user_email = ? WHERE user_email = ?",
                    (new_user["email"], guest_email),
                )
                conn.execute(
                    "UPDATE OR IGNORE notifications SET user_email = ? WHERE user_email = ?",
                    (new_user["email"], guest_email),
                )
                conn.execute(
                    "DELETE FROM notifications WHERE user_email = ?",
                    (guest_email,),
                )
                conn.commit()
    return redirect(url_for("index"))


def _parse_subscription_form(form, default_currency="IDR"):
    name = (form.get("name") or "").strip()[:80]
    if not name:
        return None, "Nama layanan wajib diisi." if get_current_lang() == "id" else "Service name is required."

    raw_price = (form.get("price") or "").strip().replace(",", ".")
    try:
        price = float(raw_price)
    except (TypeError, ValueError):
        return None, "Harga tidak valid." if get_current_lang() == "id" else "Invalid price."
    if not math.isfinite(price) or price < 0:
        return None, "Harga tidak boleh negatif atau tak terhingga." if get_current_lang() == "id" else "Price must be a valid non-negative number."

    currency = (form.get("currency") or default_currency or "IDR").strip().upper()
    if currency not in CURRENCY_SYMBOLS:
        currency = "IDR"

    category = (form.get("category") or "Lainnya").strip()[:50] or "Lainnya"
    billing_cycle = (form.get("billing_cycle") or "Bulanan").strip()
    if billing_cycle not in ("Bulanan", "Tahunan", "Monthly", "Yearly"):
        billing_cycle = "Bulanan"

    next_billing_date = (form.get("next_billing_date") or "").strip()[:10]
    try:
        datetime.strptime(next_billing_date, "%Y-%m-%d")
    except ValueError:
        return None, "Tanggal tagihan tidak valid." if get_current_lang() == "id" else "Invalid billing date."

    return {
        "name": name,
        "price": price,
        "currency": currency,
        "category": category,
        "billing_cycle": billing_cycle,
        "next_billing_date": next_billing_date,
    }, None


def _delete_gcal_event_best_effort(subscription):
    if subscription and gcal.is_connected() and subscription.get("gcal_event_id"):
        try:
            gcal.delete_calendar_event(subscription["gcal_event_id"])
        except Exception as e:
            print("Gagal sync hapus ke Google Calendar:", e)


def _extract_form_values(form, fallback_currency="IDR"):
    return {
        "name": (form.get("name") or "").strip(),
        "price": (form.get("price") or "").strip(),
        "currency": (form.get("currency") or fallback_currency or "IDR").strip().upper(),
        "category": (form.get("category") or "Lainnya").strip() or "Lainnya",
        "billing_cycle": (form.get("billing_cycle") or "Bulanan").strip() or "Bulanan",
        "next_billing_date": (form.get("next_billing_date") or "").strip(),
    }


@app.route("/add", methods=["GET", "POST"])
@login_required
def add():
    user_email = gcal.get_current_user()["email"]

    if request.method == "POST":
        parsed, error = _parse_subscription_form(request.form)
        if error:
            return render_template(
                "form.html",
                subscription=None,
                form_values=_extract_form_values(request.form),
                form_error=error,
            ), 400

        name = parsed["name"]
        price = parsed["price"]
        currency = parsed["currency"]
        category = parsed["category"]
        billing_cycle = parsed["billing_cycle"]
        next_billing_date = parsed["next_billing_date"]

        gcal_event_id = None
        sync_status = "Local Only"
        if gcal.is_connected():
            try:
                gcal_event_id = gcal.create_calendar_event(
                    name, price, category, billing_cycle, next_billing_date, currency=currency
                )
                sync_status = "Synced" if gcal_event_id else "Sync Failed"
            except Exception as e:
                print("Gagal sync tambah ke Google Calendar:", e)
                sync_status = "Sync Failed"

        db.add_subscription(
            user_email,
            name,
            price,
            category,
            billing_cycle,
            next_billing_date,
            gcal_event_id,
            currency=currency,
            sync_status=sync_status,
        )
        return redirect(url_for("index"))

    return render_template("form.html", subscription=None)


@app.route("/edit/<int:sub_id>", methods=["GET", "POST"])
@login_required
def edit(sub_id):
    user_email = gcal.get_current_user()["email"]
    subscription = db.get_subscription_by_id(sub_id, user_email)
    if not subscription:
        return "Langganan tidak ditemukan", 404

    if request.method == "POST":
        parsed, error = _parse_subscription_form(
            request.form, default_currency=subscription.get("currency", "IDR")
        )
        if error:
            return render_template(
                "form.html",
                subscription=subscription,
                form_values=_extract_form_values(
                    request.form, fallback_currency=subscription.get("currency", "IDR")
                ),
                form_error=error,
            ), 400

        name = parsed["name"]
        price = parsed["price"]
        currency = parsed["currency"]
        category = parsed["category"]
        billing_cycle = parsed["billing_cycle"]
        next_billing_date = parsed["next_billing_date"]
        sync_status = subscription.get("sync_status", "Local Only")

        if gcal.is_connected() and subscription.get("gcal_event_id"):
            try:
                gcal.update_calendar_event(
                    subscription["gcal_event_id"],
                    name,
                    price,
                    category,
                    billing_cycle,
                    next_billing_date,
                    currency=currency,
                )
                sync_status = "Synced"
            except Exception as e:
                print("Gagal sync edit ke Google Calendar:", e)
                sync_status = "Sync Failed"

        db.update_subscription(
            sub_id,
            user_email,
            name,
            price,
            category,
            billing_cycle,
            next_billing_date,
            subscription.get("gcal_event_id"),
            currency=currency,
            sync_status=sync_status,
        )
        return redirect(url_for("index"))

    return render_template("form.html", subscription=subscription)


@app.route("/archive/<int:sub_id>", methods=["POST"])
@login_required
def archive(sub_id):
    user_email = gcal.get_current_user()["email"]
    subscription = db.get_subscription_by_id(sub_id, user_email)
    _delete_gcal_event_best_effort(subscription)
    db.archive_subscription(sub_id, user_email)
    return redirect(url_for("index"))


@app.route("/batch/archive", methods=["POST"])
@login_required
def batch_archive():
    user_email = gcal.get_current_user()["email"]
    for raw_id in request.form.getlist("ids"):
        if raw_id.isdigit():
            sid = int(raw_id)
            _delete_gcal_event_best_effort(db.get_subscription_by_id(sid, user_email))
            db.archive_subscription(sid, user_email)
    return redirect(url_for("index"))


@app.route("/batch/delete", methods=["POST"])
@login_required
def batch_delete():
    user_email = gcal.get_current_user()["email"]
    for raw_id in request.form.getlist("ids"):
        if raw_id.isdigit():
            sid = int(raw_id)
            _delete_gcal_event_best_effort(db.get_subscription_by_id(sid, user_email))
            db.move_to_trash(sid, user_email)
    return redirect(url_for("index"))


@app.route("/delete/<int:sub_id>", methods=["POST"])
@login_required
def delete(sub_id):
    user_email = gcal.get_current_user()["email"]
    subscription = db.get_subscription_by_id(sub_id, user_email)
    _delete_gcal_event_best_effort(subscription)
    db.move_to_trash(sub_id, user_email)
    if request.form.get("next") == "history":
        return redirect(url_for("history"))
    return redirect(url_for("index"))


@app.route("/history")
@login_required
def history():
    user_email = gcal.get_current_user()["email"]
    subs = db.get_history_subscriptions(user_email)
    for sub in subs:
        sub["ended_label"] = sub.get("ended_at") or "-"
    trash_count = len(db.get_trash_subscriptions(user_email))
    return render_template("history.html", subscriptions=subs, trash_count=trash_count)


@app.route("/history/restore/<int:sub_id>", methods=["POST"])
@login_required
def history_restore(sub_id):
    user_email = gcal.get_current_user()["email"]
    db.restore_from_history(sub_id, user_email)
    return redirect(url_for("history"))


@app.route("/history/batch-restore", methods=["POST"])
@login_required
def history_batch_restore():
    user_email = gcal.get_current_user()["email"]
    for raw_id in request.form.getlist("ids"):
        if raw_id.isdigit():
            db.restore_from_history(int(raw_id), user_email)
    return redirect(url_for("history"))


@app.route("/trash")
@login_required
def trash():
    user_email = gcal.get_current_user()["email"]
    subs = db.get_trash_subscriptions(user_email)
    today = date.today()
    for sub in subs:
        del_str = sub.get("deleted_at") or today.isoformat()
        sub["deleted_label"] = del_str
        try:
            del_date = datetime.strptime(del_str, "%Y-%m-%d").date()
            elapsed = (today - del_date).days
        except ValueError:
            elapsed = 0
        days_left = max(0, db.TRASH_RETENTION_DAYS - elapsed)
        sub["days_until_purge"] = days_left
        sub["purge_countdown"] = (
            f"{days_left} days left" if get_current_lang() == "en" else f"{days_left} hari lagi"
        )
    return render_template(
        "trash.html",
        subscriptions=subs,
        retention_days=db.TRASH_RETENTION_DAYS,
    )


@app.route("/trash/restore/<int:sub_id>", methods=["POST"])
@login_required
def trash_restore(sub_id):
    user_email = gcal.get_current_user()["email"]
    db.restore_from_trash(sub_id, user_email)
    return redirect(url_for("trash"))


@app.route("/trash/batch-restore", methods=["POST"])
@login_required
def trash_batch_restore():
    user_email = gcal.get_current_user()["email"]
    for raw_id in request.form.getlist("ids"):
        if raw_id.isdigit():
            db.restore_from_trash(int(raw_id), user_email)
    return redirect(url_for("trash"))


@app.route("/trash/delete/<int:sub_id>", methods=["POST"])
@login_required
def trash_delete(sub_id):
    user_email = gcal.get_current_user()["email"]
    db.delete_subscription(sub_id, user_email)
    return redirect(url_for("trash"))


@app.route("/trash/empty", methods=["POST"])
@login_required
def trash_empty():
    user_email = gcal.get_current_user()["email"]
    db.empty_trash(user_email)
    return redirect(url_for("trash"))


@app.route("/api/calendar/sync", methods=["POST"])
@login_required
def api_calendar_sync():
    if gcal.is_guest() or not gcal.is_connected():
        return jsonify({
            "ok": False,
            "error": "Sign in with Google to use Google Calendar sync.",
            "requires_google_auth": True,
        }), 403
    user_email = gcal.get_current_user()["email"]
    subs = db.get_all_subscriptions(user_email)
    synced = 0
    for sub in subs:
        try:
            if sub.get("gcal_event_id"):
                ok = gcal.update_calendar_event(
                    sub["gcal_event_id"],
                    sub["name"],
                    sub["price"],
                    sub["category"],
                    sub["billing_cycle"],
                    sub["next_billing_date"],
                    currency=sub.get("currency", "IDR"),
                )
                if ok:
                    if sub.get("sync_status") != "Synced":
                        db.update_subscription(
                            sub["id"],
                            user_email,
                            sub["name"],
                            sub["price"],
                            sub["category"],
                            sub["billing_cycle"],
                            sub["next_billing_date"],
                            sub["gcal_event_id"],
                            currency=sub.get("currency", "IDR"),
                            sync_status="Synced",
                        )
                    synced += 1
                else:
                    db.update_subscription(
                        sub["id"],
                        user_email,
                        sub["name"],
                        sub["price"],
                        sub["category"],
                        sub["billing_cycle"],
                        sub["next_billing_date"],
                        sub["gcal_event_id"],
                        currency=sub.get("currency", "IDR"),
                        sync_status="Sync Failed",
                    )
            else:
                evt_id = gcal.create_calendar_event(
                    sub["name"],
                    sub["price"],
                    sub["category"],
                    sub["billing_cycle"],
                    sub["next_billing_date"],
                    currency=sub.get("currency", "IDR"),
                )
                if evt_id:
                    db.update_subscription(
                        sub["id"],
                        user_email,
                        sub["name"],
                        sub["price"],
                        sub["category"],
                        sub["billing_cycle"],
                        sub["next_billing_date"],
                        evt_id,
                        currency=sub.get("currency", "IDR"),
                        sync_status="Synced",
                    )
                    synced += 1
                else:
                    db.update_subscription(
                        sub["id"],
                        user_email,
                        sub["name"],
                        sub["price"],
                        sub["category"],
                        sub["billing_cycle"],
                        sub["next_billing_date"],
                        None,
                        currency=sub.get("currency", "IDR"),
                        sync_status="Sync Failed",
                    )
        except Exception:
            db.update_subscription(
                sub["id"],
                user_email,
                sub["name"],
                sub["price"],
                sub["category"],
                sub["billing_cycle"],
                sub["next_billing_date"],
                sub.get("gcal_event_id"),
                currency=sub.get("currency", "IDR"),
                sync_status="Sync Failed",
            )
    return jsonify({"ok": True, "synced": synced, "total": len(subs)})


def _safe_local_redirect(target):
    if not target:
        return url_for("index")
    parsed = urlparse(target)
    host = urlparse(request.host_url)
    if parsed.scheme in ("", "http", "https") and (
        not parsed.netloc or parsed.netloc == host.netloc
    ):
        path = parsed.path or "/"
        if path.startswith("/") and not path.startswith("//"):
            return f"{path}?{parsed.query}" if parsed.query else path
    return url_for("index")


@app.route("/api/language", methods=["POST"])
def api_set_language():
    payload = request.get_json(silent=True) or {}
    lang = (payload.get("lang") or request.form.get("lang") or "id").lower()
    if lang not in TRANSLATIONS:
        return jsonify({"ok": False, "error": "Unsupported language"}), 400
    session["lang"] = lang
    if request.is_json:
        return jsonify({"ok": True, "lang": lang})
    return redirect(_safe_local_redirect(request.referrer))


@app.route("/api/subscriptions", methods=["GET"])
@login_required
def api_get_subscriptions():
    user_email = gcal.get_current_user()["email"]
    subscriptions = db.get_all_subscriptions(user_email)
    if reminder:
        subscriptions = reminder.process_subscriptions(subscriptions)
    return jsonify(subscriptions)


@app.route("/api/backup", methods=["GET"])
@login_required
def api_backup():
    user_email = gcal.get_current_user()["email"]
    records = db.get_all_user_records(user_email)
    payload = json.dumps({"subscriptions": records}, indent=2)
    return Response(
        payload,
        mimetype="application/json",
        headers={"Content-Disposition": "attachment; filename=subtrack-backup.json"},
    )


@app.route("/api/restore", methods=["POST"])
@login_required
def api_restore():
    user_email = gcal.get_current_user()["email"]
    payload = None
    uploaded = request.files.get("file")
    if uploaded is not None:
        try:
            raw_bytes = uploaded.read(2 * 1024 * 1024)
            payload = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return jsonify({"ok": False, "error": "Invalid JSON backup file."}), 400
    else:
        payload = request.get_json(silent=True)

    if not isinstance(payload, dict) or not isinstance(payload.get("subscriptions"), list):
        return jsonify({"ok": False, "error": "Backup must contain a 'subscriptions' array."}), 400

    cleaned = []
    for item in payload["subscriptions"]:
        if not isinstance(item, dict):
            return jsonify({"ok": False, "error": "Each subscription entry must be an object."}), 400
        name = str(item.get("name") or "").strip()[:80]
        if not name:
            return jsonify({"ok": False, "error": "Subscription name is required."}), 400
        try:
            price = float(item.get("price"))
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": f"Invalid price for '{name}'."}), 400
        if not math.isfinite(price) or price < 0:
            return jsonify({"ok": False, "error": f"Invalid or negative price for '{name}'."}), 400
        due_str = str(item.get("next_billing_date") or "").strip()[:10]
        try:
            datetime.strptime(due_str, "%Y-%m-%d")
        except ValueError:
            return jsonify({"ok": False, "error": f"Invalid billing date for '{name}'."}), 400

        currency = str(item.get("currency") or "IDR").strip().upper()
        if currency not in CURRENCY_SYMBOLS:
            currency = "IDR"
        category = str(item.get("category") or "Lainnya").strip()[:50] or "Lainnya"
        billing_cycle = str(item.get("billing_cycle") or "Bulanan").strip() or "Bulanan"
        cleaned.append(
            {
                "name": name,
                "price": price,
                "currency": currency,
                "category": category,
                "billing_cycle": billing_cycle,
                "next_billing_date": due_str,
                "status": item.get("status"),
                "ended_at": item.get("ended_at"),
                "deleted_at": item.get("deleted_at"),
                "previous_status": item.get("previous_status"),
            }
        )

    count = db.restore_user_records(user_email, cleaned)
    return jsonify({"ok": True, "count": count})


@app.route("/api/export-report", methods=["GET"])
@login_required
def api_export_report():
    user_email = gcal.get_current_user()["email"]
    fmt = request.args.get("format", "json").lower()
    records = db.get_all_subscriptions(user_email)
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Name", "Price", "Currency", "Category", "Cycle", "Next Billing Date"])
        for r in records:
            writer.writerow([
                r["name"], r["price"], r.get("currency", "IDR"),
                r["category"], r["billing_cycle"], r["next_billing_date"],
            ])
        return Response(
            buf.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=subtrack-report.csv"},
        )
    return Response(
        json.dumps({"subscriptions": records}, indent=2),
        mimetype="application/json",
        headers={"Content-Disposition": "attachment; filename=subtrack-report.json"},
    )


def _parse_notification_ids(payload):
    if not isinstance(payload, dict) or "ids" not in payload:
        return None, "Request body must be JSON with an 'ids' array."
    raw_ids = payload.get("ids")
    if not isinstance(raw_ids, list) or len(raw_ids) == 0:
        return None, "'ids' must be a non-empty list of notification IDs."
    clean_ids = []
    seen = set()
    for item in raw_ids:
        if isinstance(item, bool):
            return None, "Notification IDs must be positive integers."
        if isinstance(item, int):
            val = item
        elif isinstance(item, str) and item.strip().isdigit():
            val = int(item.strip())
        else:
            return None, "Notification IDs must be positive integers."
        if val <= 0:
            return None, "Notification IDs must be positive integers."
        if val not in seen:
            seen.add(val)
            clean_ids.append(val)
    return clean_ids, None


@app.route("/api/notifications", methods=["GET"])
@login_required
def api_get_notifications():
    user_email = gcal.get_current_user()["email"]
    subscriptions = db.get_all_subscriptions(user_email)
    db.sync_notifications_for_user(user_email, subscriptions)
    notifications = db.get_notifications(user_email)
    return jsonify({"notifications": notifications})


@app.route("/api/notifications/read-all", methods=["POST"])
@login_required
def api_notifications_read_all():
    user_email = gcal.get_current_user()["email"]
    updated = db.mark_all_notifications_read(user_email)
    return jsonify({"success": True, "updated_count": updated})


@app.route("/api/notifications/<int:notif_id>/read", methods=["POST"])
@login_required
def api_notification_mark_read(notif_id):
    user_email = gcal.get_current_user()["email"]
    updated = db.mark_notification_read(notif_id, user_email)
    return jsonify({"success": True, "updated_count": updated})


@app.route("/api/notifications/bulk-dismiss", methods=["POST"])
@login_required
def api_notifications_bulk_dismiss():
    payload = request.get_json(silent=True)
    ids, err = _parse_notification_ids(payload)
    if err:
        return jsonify({"success": False, "error": err}), 400
    user_email = gcal.get_current_user()["email"]
    updated = db.dismiss_notifications_bulk(ids, user_email)
    return jsonify({"success": True, "updated_count": updated})


if __name__ == "__main__":
    app.run(debug=True)