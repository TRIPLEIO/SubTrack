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


@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


db.init_db()

CURRENCY_SYMBOLS = {
    "IDR": "Rp ",
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "CNY": "¥",
    "JPY": "¥",
}

CURRENCY_RATES_IDR = (
    dict(reminder.CURRENCY_RATES_IDR)
    if reminder and hasattr(reminder, "CURRENCY_RATES_IDR")
    else {
        "IDR": 1.0,
        "USD": 18100.0,
        "EUR": 21000.0,
        "GBP": 24300.0,
        "CNY": 2650.0,
        "JPY": 116.0,
    }
)

TRANSLATIONS = {
    "id": {
        "tagline": "",
        "login_title": "Kelola semua tagihan rutinmu.",
        "monthly_spending": "Pengeluaran bulan ini",
        "this_month": "bulan ini",
        "a_year": "per tahun",
        "per_month": "/bln",
        "per_year": "/thn",
        "yearly_estimate": "Estimasi per tahun",
        "active_subs": "Langganan aktif",
        "active_word": "aktif",
        "service_singular": "layanan",
        "services": "layanan",
        "fx_note": "Termasuk konversi mata uang dengan kurs perkiraan.",
        "search_placeholder": "Cari langganan...",
        "all_categories": "Semua kategori",
        "sort_date": "Jatuh tempo terdekat",
        "sort_price_desc": "Biaya termahal",
        "sort_price_asc": "Biaya termurah",
        "sort_name": "Nama (A–Z)",
        "filter_all": "Semua",
        "filter_monthly": "Bulanan",
        "filter_yearly": "Tahunan",
        "due_soon": "Jatuh tempo 3 hari",
        "needs_attention": "perlu perhatian",
        "your_subs": "Langganan kamu",
        "no_results": "Tidak ada langganan yang cocok. Coba kata kunci atau filter lain.",
        "empty_title": "Tambahkan langganan pertamamu untuk melihat jadwal tagihan",
        "empty_desc": "Catat Netflix, Spotify, iCloud, atau tagihan rutin lain di satu tempat.",
        "empty_note": "",
        "add_btn": "Tambah",
        "add_sub": "Tambah langganan",
        "add_first_sub": "Tambah langganan",
        "edit_sub": "Edit langganan",
        "form_sub": "Catat sekali. Jangan lewatkan tagihan lagi.",
        "back": "Kembali",
        "service_name": "Nama layanan",
        "price_cost": "Harga / biaya",
        "billing_cycle": "Siklus tagihan",
        "monthly": "Bulanan",
        "yearly": "Tahunan",
        "next_billing": "Tanggal tagihan berikutnya",
        "category": "Kategori",
        "auto_reminder": "Pengingat otomatis 3 hari sebelum tanggal tagihan berikutnya.",
        "cancel": "Batal",
        "save": "Simpan",
        "history_title": "Riwayat langganan",
        "history_sub": "Catatan langganan terdahulu yang sudah berakhir atau dihentikan.",
        "past_subs": "Langganan terdahulu",
        "history_empty_title": "Belum ada riwayat langganan",
        "history_empty_desc": "Langganan yang kamu akhiri dari dashboard akan tersimpan di sini sebagai arsip.",
        "trash_title": "Sampah",
        "trash_sub_pre": "Langganan yang dihapus disimpan selama",
        "trash_sub_post": "hari sebelum dihapus permanen.",
        "trash_empty_btn": "Kosongkan sampah",
        "trash_empty_title": "Sampah kosong",
        "trash_empty_desc_pre": "Tidak ada langganan yang dihapus. Item yang kamu hapus akan muncul di sini selama",
        "trash_empty_desc_post": "hari.",
        "prefs_title": "Pengaturan",
        "appearance": "Tampilan",
        "light_mode": "Light Mode",
        "dark_mode": "Dark Mode",
        "accent_color": "Warna aksen",
        "language": "Bahasa / Language",
        "display_currency": "Mata uang tampilan",
        "lang_id": "Bahasa Indonesia",
        "lang_en": "English",
        "notif_title": "Notifikasi tagihan",
        "notif_sub": "Terlewat, hari ini, 1–3 hari & 7 hari lagi",
        "desktop_notif": "Notifikasi desktop",
        "mark_all_read": "Tandai semua dibaca",
        "select_all": "Pilih semua",
        "dismiss_selected": "Tutup terpilih",
        "notif_empty": "Tidak ada pengingat tagihan terlewat atau dalam 7 hari ke depan.",
        "sign_out": "Keluar",
        "calendar_active": "Sinkronisasi Google Calendar aktif",
        "guest_mode": "Mode Guest",
        "guest_banner_pre": "Tersimpan hanya di perangkat ini.",
        "guest_banner_cta": "Masuk untuk sinkronisasi dengan Google Calendar.",
        "guest_banner_desc": "Tersimpan hanya di perangkat ini.",
        "sign_in_google": "Masuk dengan Google",
        "continue_guest": "Lanjut sebagai Guest",
        "login_desc": "Catat semua langgananmu di satu tempat. Masuk dengan Google untuk sinkronisasi otomatis ke Google Calendar, atau coba langsung dalam Mode Guest.",
        "login_guest_note": "Semua langganan & pengingat tersimpan lokal di perangkat. Sinkronisasi Google Calendar dilewati hingga kamu masuk dengan Google.",
        "login_hint": "Jika muncul peringatan Google saat login, klik Advanced → Go to SubTrack untuk melanjutkan.",
        "select": "Pilih beberapa",
        "reset": "Hapus filter",
        "archive": "Arsipkan",
        "mark_paid": "Tandai lunas",
        "edit": "Edit",
        "delete": "Hapus",
        "more_actions": "Menu lainnya",
        "account_sync": "Akun & sinkronisasi Google",
        "restore_selected": "Pulihkan terpilih",
        "ended_on": "Berakhir",
        "ended_badge": "Selesai",
        "deleted_on": "Dihapus",
        "trash_items_suffix": "item di Sampah",
        "trash_notice_pre": "Item di Sampah akan otomatis terhapus permanen setelah",
        "trash_notice_post": "hari.",
        "selected_word": "dipilih",
        "auth_panel_title": "Akun & Mode Sinkronisasi",
        "auth_signed_in_sub": "Mode Masuk (Google)",
        "auth_guest_sub": "Mode Guest (Offline / Lokal)",
        "prefs_signed_in_sub": "Mode Masuk",
        "prefs_guest_sub": "Mode Guest • Offline / Lokal",
        "choose_mode": "Pilih Mode",
        "choose_mode_desc": "Beralih antara Mode Guest offline dan Mode Masuk Google. Data Guest akan dipindahkan otomatis saat kamu masuk dengan Google.",
        "continue_guest_local": "Lanjut sebagai Guest (Lokal)",
        "sign_out_google": "Keluar dari Google",
        "gcal_sync_title": "Sinkronisasi Google Calendar",
        "gcal_sync_desc_pre": "Sinkronkan tanggal tagihan langganan aktif ke Google Calendar utamamu",
        "sync_now_btn": "Sinkronkan ke Google Calendar",
        "sync_locked_label": "Terkunci di Mode Guest:",
        "sync_locked_desc": "Perlu masuk dengan Google untuk sinkronisasi Google Calendar.",
        "signin_to_sync": "Masuk dengan Google untuk Sinkronisasi",
        "oauth_setup_title": "Pengaturan Google OAuth Diperlukan",
        "backup_restore_title": "Backup & Restore Offline",
        "backup_restore_desc": "Ekspor atau impor seluruh langganan lokal, riwayat, dan sampah sebagai file JSON portabel.",
        "export_report_title": "Ekspor Laporan Ringkasan",
        "export_report_desc": "Unduh laporan ringkasan CSV siap spreadsheet untuk langganan aktifmu.",
        "privacy_title": "Kebijakan Privasi",
        "privacy_guest_label": "Mode Guest (Lokal):",
        "privacy_guest_desc": "Seluruh langganan, riwayat, sampah, notifikasi, dan pengaturan tersimpan 100% lokal di perangkat tanpa koneksi internet.",
        "privacy_signed_label": "Mode Masuk (Sinkronisasi Google Calendar):",
        "privacy_signed_desc_pre": "Hanya saat kamu masuk dengan Google, SubTrack meminta scope minimal",
        "privacy_signed_desc_post": "untuk menyinkronkan tanggal tagihan ke Google Calendar utamamu.",
    },
    "en": {
        "tagline": "",
        "login_title": "Track every recurring charge.",
        "monthly_spending": "Monthly spending",
        "this_month": "this month",
        "a_year": "a year",
        "per_month": "/mo",
        "per_year": "/yr",
        "yearly_estimate": "Yearly estimate",
        "active_subs": "Active subscriptions",
        "active_word": "active",
        "service_singular": "service",
        "services": "services",
        "fx_note": "Includes currency conversions at estimated rates.",
        "search_placeholder": "Search subscriptions...",
        "all_categories": "All categories",
        "sort_date": "Soonest due date",
        "sort_price_desc": "Highest cost",
        "sort_price_asc": "Lowest cost",
        "sort_name": "Name (A–Z)",
        "filter_all": "All",
        "filter_monthly": "Monthly",
        "filter_yearly": "Yearly",
        "due_soon": "Due in 3 days",
        "needs_attention": "need attention",
        "your_subs": "Your subscriptions",
        "no_results": "No matching subscriptions. Try a different keyword or filter.",
        "empty_title": "Add your first subscription to see when it charges",
        "empty_desc": "Track Netflix, Spotify, iCloud, or any recurring bill in one timeline.",
        "empty_note": "",
        "add_btn": "Add",
        "add_sub": "Add subscription",
        "add_first_sub": "Add subscription",
        "edit_sub": "Edit subscription",
        "form_sub": "Log it once. Never miss a bill again.",
        "back": "Back",
        "service_name": "Service name",
        "price_cost": "Price / cost",
        "billing_cycle": "Billing cycle",
        "monthly": "Monthly",
        "yearly": "Yearly",
        "next_billing": "Next billing date",
        "category": "Category",
        "auto_reminder": "Automatic reminder 3 days before the next due date.",
        "cancel": "Cancel",
        "save": "Save",
        "history_title": "Subscription history",
        "history_sub": "Record of past subscriptions that have ended or been stopped.",
        "past_subs": "Past subscriptions",
        "history_empty_title": "No subscription history yet",
        "history_empty_desc": "Subscriptions you end from the dashboard are archived here.",
        "trash_title": "Trash",
        "trash_sub_pre": "Deleted subscriptions are kept for",
        "trash_sub_post": "days before permanent deletion.",
        "trash_empty_btn": "Empty trash",
        "trash_empty_title": "Trash is empty",
        "trash_empty_desc_pre": "No deleted subscriptions. Deleted items appear here for",
        "trash_empty_desc_post": "days.",
        "prefs_title": "Settings",
        "appearance": "Appearance",
        "light_mode": "Light Mode",
        "dark_mode": "Dark Mode",
        "accent_color": "Accent color",
        "language": "Language / Bahasa",
        "display_currency": "Display currency",
        "lang_id": "Bahasa Indonesia",
        "lang_en": "English",
        "notif_title": "Payment notifications",
        "notif_sub": "Overdue, today, 1–3 days & 7 days away",
        "desktop_notif": "Desktop notifications",
        "mark_all_read": "Mark all read",
        "select_all": "Select all",
        "dismiss_selected": "Dismiss selected",
        "notif_empty": "No overdue or upcoming payment alerts in the next 7 days.",
        "sign_out": "Sign out",
        "calendar_active": "Google Calendar sync active",
        "guest_mode": "Guest mode",
        "guest_banner_pre": "Saved on this device only.",
        "guest_banner_cta": "Sign in to sync with Google Calendar.",
        "guest_banner_desc": "Saved on this device only.",
        "sign_in_google": "Sign in with Google",
        "continue_guest": "Continue as Guest",
        "login_desc": "Track all your subscriptions in one place. Sign in with Google for automatic Google Calendar sync, or try it right away in Guest Mode.",
        "login_guest_note": "All subscriptions & reminders stay stored locally on this device. Google Calendar sync is skipped until you sign in with Google.",
        "login_hint": "If Google shows a verification warning on sign-in, click Advanced → Go to SubTrack to continue.",
        "select": "Select multiple",
        "reset": "Clear filters",
        "archive": "Archive",
        "mark_paid": "Mark paid",
        "edit": "Edit",
        "delete": "Delete",
        "more_actions": "More options",
        "account_sync": "Google account & sync",
        "restore_selected": "Restore selected",
        "ended_on": "Ended",
        "ended_badge": "Ended",
        "deleted_on": "Deleted",
        "trash_items_suffix": "items in Trash",
        "trash_notice_pre": "Items in Trash are permanently deleted automatically after",
        "trash_notice_post": "days.",
        "selected_word": "selected",
        "auth_panel_title": "Account & Sync Mode",
        "auth_signed_in_sub": "Signed-In Mode (Google)",
        "auth_guest_sub": "Guest Mode (Offline / Local-Only)",
        "prefs_signed_in_sub": "Signed-In Mode",
        "prefs_guest_sub": "Guest Mode • Offline / Local-Only",
        "choose_mode": "Choose Mode",
        "choose_mode_desc": "Switch between offline Guest Mode and Google Signed-In Mode. Guest subscriptions are migrated automatically when you sign in with Google.",
        "continue_guest_local": "Continue as Guest (Local-Only)",
        "sign_out_google": "Sign out of Google",
        "gcal_sync_title": "Google Calendar Sync",
        "gcal_sync_desc_pre": "Sync active subscription billing dates to your primary Google Calendar",
        "sync_now_btn": "Sync Now to Google Calendar",
        "sync_locked_label": "Locked in Guest Mode:",
        "sync_locked_desc": "Sign-in required for Google Calendar sync.",
        "signin_to_sync": "Sign in with Google to Sync",
        "oauth_setup_title": "Google OAuth Setup Required",
        "backup_restore_title": "Offline Backup & Restore",
        "backup_restore_desc": "Export or import all local subscriptions, history, and trash as a portable JSON file.",
        "export_report_title": "Export Summary Report",
        "export_report_desc": "Download a spreadsheet-ready CSV summary report of your active subscriptions.",
        "privacy_title": "Privacy Policy",
        "privacy_guest_label": "Guest Mode (Local-Only):",
        "privacy_guest_desc": "All subscriptions, history, trash, notifications, and preferences stay 100% local on this device with no internet connection required.",
        "privacy_signed_label": "Signed-In Mode (Google Calendar Sync):",
        "privacy_signed_desc_pre": "Only when you explicitly sign in with Google, SubTrack requests the minimal",
        "privacy_signed_desc_post": "scope to sync your billing dates to your primary Google Calendar.",
    },
}

CATEGORY_I18N = {
    "hiburan": {"id": "Hiburan", "en": "Entertainment"},
    "entertainment": {"id": "Hiburan", "en": "Entertainment"},
    "video": {"id": "Hiburan", "en": "Entertainment"},
    "musik": {"id": "Musik", "en": "Music"},
    "music": {"id": "Musik", "en": "Music"},
    "cloud": {"id": "Cloud", "en": "Cloud"},
    "penyimpanan": {"id": "Cloud", "en": "Cloud"},
    "storage": {"id": "Cloud", "en": "Cloud"},
    "produktivitas": {"id": "Produktivitas", "en": "Productivity"},
    "productivity": {"id": "Produktivitas", "en": "Productivity"},
    "pendidikan": {"id": "Pendidikan", "en": "Education"},
    "education": {"id": "Pendidikan", "en": "Education"},
    "kebugaran": {"id": "Kebugaran", "en": "Fitness"},
    "fitness": {"id": "Kebugaran", "en": "Fitness"},
    "health": {"id": "Kebugaran", "en": "Fitness"},
    "kesehatan": {"id": "Kebugaran", "en": "Fitness"},
    "utilitas": {"id": "Utilitas", "en": "Utilities"},
    "utilities": {"id": "Utilitas", "en": "Utilities"},
    "internet": {"id": "Internet", "en": "Internet"},
    "telekomunikasi": {"id": "Telekomunikasi", "en": "Telecom"},
    "telecom": {"id": "Telekomunikasi", "en": "Telecom"},
    "lainnya": {"id": "Lainnya", "en": "Other"},
    "other": {"id": "Lainnya", "en": "Other"},
}

BRAND_PRESETS = [
    ("netflix", "#D91921", "#FFFFFF", "N"),
    ("spotify", "#169B45", "#FFFFFF", "S"),
    ("vidio", "#E04826", "#FFFFFF", "V"),
    ("icloud", "#2574DB", "#FFFFFF", "iC"),
    ("apple", "#2C2E33", "#FFFFFF", "A"),
    ("chatgpt", "#0D8A6A", "#FFFFFF", "G"),
    ("openai", "#0D8A6A", "#FFFFFF", "OA"),
    ("claude", "#C05D38", "#FFFFFF", "C"),
    ("youtube", "#CC181E", "#FFFFFF", "YT"),
    ("disney", "#1B4DB8", "#FFFFFF", "D+"),
    ("hbo", "#4534B8", "#FFFFFF", "M"),
    ("prime", "#0378B5", "#FFFFFF", "P"),
    ("amazon", "#C96A12", "#FFFFFF", "a"),
    ("notion", "#27282C", "#FFFFFF", "N"),
    ("figma", "#7C3AED", "#FFFFFF", "F"),
    ("canva", "#0984A6", "#FFFFFF", "C"),
    ("github", "#24292F", "#FFFFFF", "GH"),
    ("google", "#2563EB", "#FFFFFF", "G"),
    ("gemini", "#2563EB", "#FFFFFF", "G"),
    ("microsoft", "#0070C9", "#FFFFFF", "M"),
    ("office", "#C23B1F", "#FFFFFF", "O"),
    ("adobe", "#C81E1E", "#FFFFFF", "Ad"),
    ("dropbox", "#005CE6", "#FFFFFF", "Db"),
    ("telkomsel", "#C81E1E", "#FFFFFF", "T"),
    ("indihome", "#C81E1E", "#FFFFFF", "IH"),
    ("biznet", "#1D4ED8", "#FFFFFF", "Bz"),
    ("xl", "#1D4ED8", "#FFFFFF", "XL"),
    ("gym", "#B45309", "#FFFFFF", "G"),
    ("fitness", "#B45309", "#FFFFFF", "F"),
    ("duolingo", "#438A16", "#FFFFFF", "D"),
    ("linkedin", "#0A66C2", "#FFFFFF", "in"),
    ("slack", "#611F69", "#FFFFFF", "Sl"),
    ("zoom", "#0B5CFF", "#FFFFFF", "Z"),
    ("viu", "#B86E08", "#FFFFFF", "Vu"),
    ("wetv", "#D96A16", "#FFFFFF", "W"),
]

BRAND_FALLBACK_SWATCHES = [
    ("#335C67", "#FFFFFF"),
    ("#5A4E8C", "#FFFFFF"),
    ("#9B4736", "#FFFFFF"),
    ("#35684C", "#FFFFFF"),
    ("#7C5832", "#FFFFFF"),
    ("#355B8C", "#FFFFFF"),
    ("#7A3E65", "#FFFFFF"),
    ("#495361", "#FFFFFF"),
]


def _brand_initials(name):
    parts = [p for p in (name or "").strip().split() if p]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][0].upper()
    return (parts[0][0] + parts[1][0]).upper()


def get_brand_meta(name):
    low = (name or "").strip().lower()
    for key, bg, fg, label in BRAND_PRESETS:
        if key in low:
            return {"bg": bg, "fg": fg, "label": label}
    h = 0
    for ch in low:
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    bg, fg = BRAND_FALLBACK_SWATCHES[h % len(BRAND_FALLBACK_SWATCHES)]
    return {"bg": bg, "fg": fg, "label": _brand_initials(name)}


@app.template_filter("brand_meta")
def brand_meta_filter(name):
    return get_brand_meta(name)


@app.template_filter("localize_cycle")
def localize_cycle_filter(cycle, lang="id"):
    low = (cycle or "").strip().lower()
    is_yr = any(k in low for k in ("tahun", "year", "annual"))
    if lang == "en":
        return "Yearly" if is_yr else "Monthly"
    return "Tahunan" if is_yr else "Bulanan"


@app.template_filter("localize_category")
def localize_category_filter(category, lang="id"):
    raw = (category or "").strip()
    if not raw:
        return "Other" if lang == "en" else "Lainnya"
    mapped = CATEGORY_I18N.get(raw.lower())
    if mapped:
        return mapped.get(lang, raw)
    return raw


@app.template_filter("pluralize_service")
def pluralize_service_filter(count, lang="id"):
    try:
        n = int(count)
    except (TypeError, ValueError):
        n = 0
    if lang == "en":
        return f"{n} service" if n == 1 else f"{n} services"
    return f"{n} layanan"


def convert_currency(amount, from_currency="IDR", to_currency="IDR"):
    src = (from_currency or "IDR").upper()
    dst = (to_currency or "IDR").upper()
    try:
        val = float(amount)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(val):
        return 0.0
    if src == dst:
        return val
    src_rate = CURRENCY_RATES_IDR.get(src, 1.0)
    dst_rate = CURRENCY_RATES_IDR.get(dst, 1.0)
    return val * (src_rate / dst_rate)


def _format_money_parts(amount, target_currency="IDR"):
    code = (target_currency or "IDR").upper()
    sym = CURRENCY_SYMBOLS.get(code, f"{code} ").strip()
    try:
        val = float(amount)
    except (TypeError, ValueError):
        val = 0.0
    if not math.isfinite(val):
        val = 0.0
    sign = "-" if val < 0 else ""
    abs_val = abs(val)
    if code == "IDR":
        rounded = int(round(abs_val))
        digits = f"{rounded:,}".replace(",", ".")
        return {"prefix": f"{sign}{sym}", "digits": digits, "raw": rounded, "decimals": 0, "currency": code}
    if code == "JPY":
        rounded = int(round(abs_val))
        digits = f"{rounded:,}"
        return {"prefix": f"{sign}{sym}", "digits": digits, "raw": rounded, "decimals": 0, "currency": code}
    rounded = round(abs_val, 2)
    digits = f"{rounded:,.2f}"
    return {"prefix": f"{sign}{sym}", "digits": digits, "raw": rounded, "decimals": 2, "currency": code}


@app.template_filter("display_money_parts")
def display_money_parts_filter(amount, from_currency="IDR", to_currency=None):
    dst = (to_currency or get_display_currency()).upper()
    converted = convert_currency(amount, from_currency, dst)
    return _format_money_parts(converted, dst)


def get_current_lang():
    lang = session.get("lang", "id")
    return lang if lang in TRANSLATIONS else "id"


def get_display_currency():
    cur = (session.get("display_currency") or "IDR").upper()
    return cur if cur in CURRENCY_RATES_IDR else "IDR"


@app.context_processor
def inject_auth_state():
    """Menyediakan variabel auth_state, terjemahan (lang, t), dan display_currency untuk seluruh template V3."""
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
        "display_currency": get_display_currency(),
        "supported_currencies": tuple(CURRENCY_RATES_IDR.keys()),
        "currency_rates": CURRENCY_RATES_IDR,
    }


@app.template_filter("format_currency")
def format_currency(amount, currency="IDR"):
    code = (currency or "IDR").upper()
    sym = CURRENCY_SYMBOLS.get(code, f"{code} ")
    try:
        val = float(amount)
    except (TypeError, ValueError):
        return f"{sym}0"
    if code == "IDR":
        return f"{sym}{int(round(val)):,}".replace(",", ".")
    if code == "JPY":
        return f"{sym}{int(round(val)):,}"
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

    display_cur = get_display_currency()
    if reminder:
        subscriptions = reminder.process_subscriptions(subscriptions)
        total_monthly_display = reminder.calculate_monthly_total(subscriptions, display_cur)
        total_yearly_display = reminder.calculate_yearly_total(subscriptions, display_cur)
        due_count = reminder.count_due(subscriptions)
    else:
        total_monthly_display = 0.0
        for sub in subscriptions:
            conv_price = convert_currency(sub.get("price", 0), sub.get("currency", "IDR"), display_cur)
            is_yr = any(k in (sub.get("billing_cycle") or "").lower() for k in ("tahun", "year", "annual"))
            total_monthly_display += (conv_price / 12.0) if is_yr else conv_price
        total_yearly_display = total_monthly_display * 12.0
        due_count = 0

    has_foreign = any(
        (sub.get("currency") or "IDR").upper() != display_cur for sub in subscriptions
    )

    categories = sorted({sub["category"] for sub in subscriptions})

    return render_template(
        "index.html",
        subscriptions=subscriptions,
        total_monthly_display=total_monthly_display,
        total_yearly_display=total_yearly_display,
        has_foreign=has_foreign,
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
    if not subscription or subscription.get("status") not in (None, "active"):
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
        gcal_event_id = subscription.get("gcal_event_id")
        sync_status = subscription.get("sync_status", "Local Only")

        if gcal.is_connected():
            try:
                if gcal_event_id:
                    ok = gcal.update_calendar_event(
                        gcal_event_id,
                        name,
                        price,
                        category,
                        billing_cycle,
                        next_billing_date,
                        currency=currency,
                    )
                    sync_status = "Synced" if ok else "Sync Failed"
                else:
                    gcal_event_id = gcal.create_calendar_event(
                        name,
                        price,
                        category,
                        billing_cycle,
                        next_billing_date,
                        currency=currency,
                    )
                    sync_status = "Synced" if gcal_event_id else "Sync Failed"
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
            gcal_event_id,
            currency=currency,
            sync_status=sync_status,
        )
        return redirect(url_for("index"))

    return render_template("form.html", subscription=subscription)


def _sync_gcal_after_restore(sub_id, user_email):
    if not gcal.is_connected():
        return
    sub = db.get_subscription_by_id(sub_id, user_email)
    if not sub or sub.get("status") not in (None, "active") or sub.get("gcal_event_id"):
        return
    try:
        evt_id = gcal.create_calendar_event(
            sub["name"],
            sub["price"],
            sub["category"],
            sub["billing_cycle"],
            sub["next_billing_date"],
            currency=sub.get("currency", "IDR"),
        )
        sync_status = "Synced" if evt_id else "Sync Failed"
    except Exception as e:
        print("Gagal sync restore ke Google Calendar:", e)
        evt_id = None
        sync_status = "Sync Failed"
    db.update_subscription(
        sub_id,
        user_email,
        sub["name"],
        sub["price"],
        sub["category"],
        sub["billing_cycle"],
        sub["next_billing_date"],
        evt_id,
        currency=sub.get("currency", "IDR"),
        sync_status=sync_status,
    )


@app.route("/mark-paid/<int:sub_id>", methods=["POST"])
@login_required
def mark_paid(sub_id):
    user_email = gcal.get_current_user()["email"]
    subscription = db.get_subscription_by_id(sub_id, user_email)
    if not subscription or subscription.get("status") not in (None, "active"):
        if request.is_json:
            return jsonify({"ok": False, "error": "Subscription not found"}), 404
        return "Langganan tidak ditemukan", 404

    new_date = (
        reminder.advance_billing_date(
            subscription["next_billing_date"], subscription["billing_cycle"]
        )
        if reminder
        else None
    )
    if not new_date:
        if request.is_json:
            return jsonify({"ok": False, "error": "Invalid billing date"}), 400
        return redirect(url_for("index"))

    gcal_event_id = subscription.get("gcal_event_id")
    sync_status = subscription.get("sync_status", "Local Only")
    if gcal.is_connected():
        try:
            if gcal_event_id:
                ok = gcal.update_calendar_event(
                    gcal_event_id,
                    subscription["name"],
                    subscription["price"],
                    subscription["category"],
                    subscription["billing_cycle"],
                    new_date,
                    currency=subscription.get("currency", "IDR"),
                )
                sync_status = "Synced" if ok else "Sync Failed"
            else:
                gcal_event_id = gcal.create_calendar_event(
                    subscription["name"],
                    subscription["price"],
                    subscription["category"],
                    subscription["billing_cycle"],
                    new_date,
                    currency=subscription.get("currency", "IDR"),
                )
                sync_status = "Synced" if gcal_event_id else "Sync Failed"
        except Exception as e:
            print("Gagal sync tandai lunas ke Google Calendar:", e)
            sync_status = "Sync Failed"

    db.update_subscription(
        sub_id,
        user_email,
        subscription["name"],
        subscription["price"],
        subscription["category"],
        subscription["billing_cycle"],
        new_date,
        gcal_event_id,
        currency=subscription.get("currency", "IDR"),
        sync_status=sync_status,
    )
    db.delete_notifications_for_subscription(sub_id, user_email)
    if request.is_json:
        return jsonify({"ok": True, "next_billing_date": new_date})
    return redirect(url_for("index"))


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
    _sync_gcal_after_restore(sub_id, user_email)
    return redirect(url_for("history"))


@app.route("/history/batch-restore", methods=["POST"])
@login_required
def history_batch_restore():
    user_email = gcal.get_current_user()["email"]
    for raw_id in request.form.getlist("ids"):
        if raw_id.isdigit():
            sid = int(raw_id)
            db.restore_from_history(sid, user_email)
            _sync_gcal_after_restore(sid, user_email)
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
    _sync_gcal_after_restore(sub_id, user_email)
    return redirect(url_for("trash"))


@app.route("/trash/batch-restore", methods=["POST"])
@login_required
def trash_batch_restore():
    user_email = gcal.get_current_user()["email"]
    for raw_id in request.form.getlist("ids"):
        if raw_id.isdigit():
            sid = int(raw_id)
            db.restore_from_trash(sid, user_email)
            _sync_gcal_after_restore(sid, user_email)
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


@app.route("/api/display-currency", methods=["POST"])
def api_set_display_currency():
    payload = request.get_json(silent=True) or {}
    cur = (payload.get("currency") or request.form.get("currency") or "IDR").strip().upper()
    if cur not in CURRENCY_RATES_IDR:
        return jsonify({"ok": False, "error": "Unsupported currency"}), 400
    session["display_currency"] = cur
    if request.is_json:
        return jsonify({"ok": True, "currency": cur})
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
        billing_cycle = str(item.get("billing_cycle") or "Bulanan").strip()
        if billing_cycle not in ("Bulanan", "Tahunan", "Monthly", "Yearly"):
            billing_cycle = "Bulanan"
        ended_at = None
        if item.get("ended_at"):
            try:
                ended_at = datetime.strptime(str(item.get("ended_at")).strip()[:10], "%Y-%m-%d").date().isoformat()
            except ValueError:
                ended_at = None
        deleted_at = None
        if item.get("deleted_at"):
            try:
                deleted_at = datetime.strptime(str(item.get("deleted_at")).strip()[:10], "%Y-%m-%d").date().isoformat()
            except ValueError:
                deleted_at = None
        cleaned.append(
            {
                "name": name,
                "price": price,
                "currency": currency,
                "category": category,
                "billing_cycle": billing_cycle,
                "next_billing_date": due_str,
                "status": item.get("status"),
                "ended_at": ended_at,
                "deleted_at": deleted_at,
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
    db.sync_notifications_for_user(
        user_email, subscriptions, display_currency=get_display_currency()
    )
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
    debug_mode = (os.environ.get("FLASK_DEBUG") or "").strip().lower() in ("1", "true", "yes")
    app.run(debug=debug_mode)