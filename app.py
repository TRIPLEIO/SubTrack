import csv
import io
import json
import os
from datetime import date, datetime
from functools import wraps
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

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "subtrack-dev-secret-key")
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


@app.context_processor
def inject_auth_state():
    """Menyediakan variabel auth_state untuk seluruh template V3."""
    user = gcal.get_current_user()
<<<<<<< HEAD
    signed_in = gcal.is_connected() and bool(user)
    is_guest = gcal.is_guest() if hasattr(gcal, "is_guest") else (bool(session.get("is_guest")) and not signed_in)
    return {
        "auth_state": {
            "signed_in": signed_in,
            "is_guest": is_guest,
=======
    return {
        "auth_state": {
            "signed_in": bool(user),
>>>>>>> origin/main
            "oauth_configured": gcal.is_configured(),
            "user": user,
        }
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
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function


@app.route("/login")
def login():
    if gcal.get_current_user():
        return redirect(url_for("index"))
    return render_template("login.html")


@app.route("/logout")
@app.route("/auth/logout", methods=["POST", "GET"])
def logout():
    gcal.logout()
    return redirect(url_for("login"))


@app.route("/auth/google/login")
def auth_google_login():
    return redirect(url_for("connect_calendar"))


<<<<<<< HEAD
@app.route("/auth/guest", methods=["POST"])
def auth_guest():
    gcal.set_guest_session()
    if request.is_json:
        return jsonify({"ok": True, "mode": "guest"})
    return redirect(url_for("index"))


=======
>>>>>>> origin/main
@app.route("/auth/logout-post", methods=["POST"])
def auth_logout():
    gcal.logout()
    return redirect(url_for("login"))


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
<<<<<<< HEAD
    was_guest = bool(session.get("is_guest"))
=======
>>>>>>> origin/main
    redirect_uri = url_for("oauth2callback", _external=True)
    gcal.save_token_from_callback(
        request.url,
        redirect_uri,
        session.get("oauth_state"),
        session.get("code_verifier"),
    )
<<<<<<< HEAD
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
=======
>>>>>>> origin/main
    return redirect(url_for("index"))


@app.route("/add", methods=["GET", "POST"])
@login_required
def add():
    user_email = gcal.get_current_user()["email"]

    if request.method == "POST":
        name = request.form["name"]
        price = float(request.form["price"])
        currency = request.form.get("currency", "IDR")
        category = request.form["category"]
        billing_cycle = request.form["billing_cycle"]
        next_billing_date = request.form["next_billing_date"]

        gcal_event_id = None
        sync_status = "Local Only"
        if gcal.is_connected():
            try:
                gcal_event_id = gcal.create_calendar_event(
                    name, price, category, billing_cycle, next_billing_date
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
        name = request.form["name"]
        price = float(request.form["price"])
        currency = request.form.get("currency", subscription.get("currency", "IDR"))
        category = request.form["category"]
        billing_cycle = request.form["billing_cycle"]
        next_billing_date = request.form["next_billing_date"]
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
    db.archive_subscription(sub_id, user_email)
    return redirect(url_for("index"))


@app.route("/batch/archive", methods=["POST"])
@login_required
def batch_archive():
    user_email = gcal.get_current_user()["email"]
    for raw_id in request.form.getlist("ids"):
        if raw_id.isdigit():
            db.archive_subscription(int(raw_id), user_email)
    return redirect(url_for("index"))


@app.route("/batch/delete", methods=["POST"])
@login_required
def batch_delete():
    user_email = gcal.get_current_user()["email"]
    for raw_id in request.form.getlist("ids"):
        if raw_id.isdigit():
            db.move_to_trash(int(raw_id), user_email)
    return redirect(url_for("index"))


@app.route("/delete/<int:sub_id>", methods=["POST"])
@login_required
def delete(sub_id):
    user_email = gcal.get_current_user()["email"]
    subscription = db.get_subscription_by_id(sub_id, user_email)

    if subscription and gcal.is_connected() and subscription.get("gcal_event_id"):
        try:
            gcal.delete_calendar_event(subscription["gcal_event_id"])
        except Exception as e:
            print("Gagal sync hapus ke Google Calendar:", e)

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


<<<<<<< HEAD
@app.route("/history/batch-restore", methods=["POST"])
@login_required
def history_batch_restore():
    user_email = gcal.get_current_user()["email"]
    for raw_id in request.form.getlist("ids"):
        if raw_id.isdigit():
            db.restore_from_history(int(raw_id), user_email)
    return redirect(url_for("history"))


=======
>>>>>>> origin/main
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
        sub["purge_countdown"] = f"{days_left} hari lagi"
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
<<<<<<< HEAD
    return redirect(url_for("trash"))


@app.route("/trash/batch-restore", methods=["POST"])
@login_required
def trash_batch_restore():
    user_email = gcal.get_current_user()["email"]
    for raw_id in request.form.getlist("ids"):
        if raw_id.isdigit():
            db.restore_from_trash(int(raw_id), user_email)
=======
>>>>>>> origin/main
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


<<<<<<< HEAD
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
                )
                if ok:
                    synced += 1
            else:
                evt_id = gcal.create_calendar_event(
                    sub["name"],
                    sub["price"],
                    sub["category"],
                    sub["billing_cycle"],
                    sub["next_billing_date"],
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
        except Exception:
            pass
    return jsonify({"ok": True, "synced": synced, "total": len(subs)})


=======
>>>>>>> origin/main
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
<<<<<<< HEAD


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
=======
>>>>>>> origin/main


if __name__ == "__main__":
    app.run(debug=True)