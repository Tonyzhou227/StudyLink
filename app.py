"""StudyLink - study group matching app (Step 1: frontend + backend + database).

Local deployment:  pip install -r requirements.txt && python app.py
Then open http://127.0.0.1:8000
"""

import os
from functools import wraps

from flask import (Flask, flash, g, redirect, render_template, request,
                   session, url_for)

import database as db

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("DATABASE_PATH", os.path.join(BASE_DIR, "studylink.db"))

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "studylink-dev-secret-key")


def get_db():
    if "conn" not in g:
        g.conn = db.connect(DB_PATH)
    return g.conn


@app.teardown_appcontext
def close_db(_exc):
    conn = g.pop("conn", None)
    if conn is not None:
        conn.close()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in first.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


@app.context_processor
def inject_user():
    return {"current_user": db.get_user(get_db(), session["user_id"]) if session.get("user_id") else None}


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or "@" not in email or len(password) < 6:
            flash("Enter a name, a valid email and a password of at least 6 characters.", "error")
        elif db.register_user(get_db(), name, email, password):
            flash("Account created. Please log in.", "success")
            return redirect(url_for("login"))
        else:
            flash("That email is already registered.", "error")
    return render_template("auth.html", mode="signup")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = db.authenticate(get_db(), request.form.get("email", ""), request.form.get("password", ""))
        if user:
            session["user_id"] = user["id"]
            flash(f"Welcome back, {user['name']}!", "success")
            return redirect(url_for("dashboard"))
        flash("Invalid email or password.", "error")
    return render_template("auth.html", mode="login")


@app.route("/logout")
def logout():
    session.pop("user_id", None)
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))


@app.route("/dashboard")
@login_required
def dashboard():
    conn = get_db()
    pref = db.get_preferences(conn, session["user_id"])
    return render_template("dashboard.html", pref=pref,
                           groups=db.get_my_groups(conn, session["user_id"]),
                           sessions=db.get_sessions(conn, session["user_id"]))


@app.route("/preferences", methods=["GET", "POST"])
@login_required
def preferences():
    if request.method == "POST":
        selected = request.form.getlist("availability")
        if not selected:
            flash("Select at least one available time slot.", "error")
        else:
            db.save_preferences(get_db(), session["user_id"], request.form)
            flash("Preferences saved. Recommendations have been updated.", "success")
            return redirect(url_for("dashboard"))
    return render_template("preferences.html", pref=db.get_preferences(get_db(), session["user_id"]), slots=db.SLOTS)


@app.route("/groups", methods=["GET", "POST"])
@login_required
def groups():
    conn = get_db()
    if request.method == "POST":
        selected = request.form.getlist("availability")
        if not request.form.get("title", "").strip() or not selected:
            flash("A group needs a title and at least one shared time slot.", "error")
        else:
            db.create_group(conn, session["user_id"], request.form)
            flash("Group created. You are the organizer.", "success")
            return redirect(url_for("groups"))
    return render_template("groups.html", recommendations=db.get_recommendations(conn, session["user_id"]),
                           mine=db.get_my_groups(conn, session["user_id"]), slots=db.SLOTS)


@app.route("/groups/<int:group_id>/join")
@login_required
def join_group(group_id):
    ok, message = db.join_group(get_db(), session["user_id"], group_id)
    flash(message, "success" if ok else "error")
    return redirect(url_for("groups"))


@app.route("/groups/<int:group_id>/leave")
@login_required
def leave_group(group_id):
    db.leave_group(get_db(), session["user_id"], group_id)
    flash("You left the group.", "info")
    return redirect(url_for("groups"))


@app.route("/groups/<int:group_id>/session", methods=["GET", "POST"])
@login_required
def new_session(group_id):
    conn = get_db()
    group = conn.execute("SELECT * FROM groups WHERE id=?", (group_id,)).fetchone()
    member = conn.execute("SELECT 1 FROM memberships WHERE group_id=? AND user_id=?",
                          (group_id, session["user_id"])).fetchone()
    if not group or not member:
        flash("Group not found.", "error")
        return redirect(url_for("groups"))
    if request.method == "POST":
        db.propose_session(conn, session["user_id"], group_id, request.form)
        flash("Session proposed. All members can now confirm.", "success")
        return redirect(url_for("sessions"))
    return render_template("session_new.html", group=group, slots=group["availability"].split(","))


@app.route("/sessions")
@login_required
def sessions():
    return render_template("sessions.html", items=db.get_sessions(get_db(), session["user_id"]))


@app.route("/sessions/<int:session_id>/respond/<answer>")
@login_required
def respond(session_id, answer):
    if answer in ("yes", "no"):
        db.respond_session(get_db(), session["user_id"], session_id, answer)
        flash("Your response was recorded.", "success")
    return redirect(url_for("sessions"))


@app.route("/sessions/<int:session_id>/attend")
@login_required
def attend(session_id):
    db.record_attendance(get_db(), session["user_id"], session_id)
    flash("Attendance recorded.", "success")
    return redirect(url_for("sessions"))


if __name__ == "__main__":
    db.init_db(DB_PATH)
    port = int(os.environ.get("PORT", "8000"))
    print(f"StudyLink running at http://127.0.0.1:{port}  (database: {DB_PATH})")
    app.run(host="0.0.0.0", port=port, debug=False)
