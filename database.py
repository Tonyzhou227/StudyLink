"""PostgreSQL data layer for StudyLink (Step 3: separated database component)."""

import hashlib
import os
import secrets
from datetime import datetime

import psycopg2
from psycopg2.extras import RealDictCursor

SLOTS = [
    "Mon 19:00", "Tue 20:00", "Wed 18:00", "Thu 19:00",
    "Fri 20:00", "Sat 10:00", "Sun 15:00",
]


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def connect(url=None):
    return psycopg2.connect(url or os.environ.get("DATABASE_URL"))


def q(conn, sql, params=()):
    """Run SQL with ? placeholders and return a dict-like cursor (PostgreSQL uses %s)."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(sql.replace("?", "%s"), params)
    return cur


def init_db(url=None):
    conn = connect(url)
    cur = conn.cursor()
    for ddl in [
        """CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS preferences (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            course TEXT NOT NULL,
            term TEXT NOT NULL,
            goal TEXT NOT NULL,
            language TEXT NOT NULL,
            meeting_mode TEXT NOT NULL,
            availability TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS groups (
            id SERIAL PRIMARY KEY,
            title TEXT NOT NULL,
            course TEXT NOT NULL,
            term TEXT NOT NULL,
            goal TEXT NOT NULL,
            language TEXT NOT NULL,
            meeting_mode TEXT NOT NULL,
            availability TEXT NOT NULL,
            capacity INTEGER NOT NULL DEFAULT 4,
            organizer_id INTEGER NOT NULL REFERENCES users(id),
            created_at TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS memberships (
            group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            role TEXT NOT NULL DEFAULT 'member',
            joined_at TEXT NOT NULL,
            PRIMARY KEY (group_id, user_id)
        )""",
        """CREATE TABLE IF NOT EXISTS sessions (
            id SERIAL PRIMARY KEY,
            group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
            proposed_by INTEGER NOT NULL REFERENCES users(id),
            time_slot TEXT NOT NULL,
            location TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'proposed',
            created_at TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS confirmations (
            session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            status TEXT NOT NULL,
            responded_at TEXT NOT NULL,
            attended INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (session_id, user_id)
        )""",
    ]:
        cur.execute(ddl)
    conn.commit()
    cur.close()
    conn.close()


def hash_password(password):
    salt = secrets.token_hex(8)
    digest = hashlib.sha256((salt + password).encode()).hexdigest()
    return salt + ":" + digest


def check_password(password, stored):
    try:
        salt, digest = stored.split(":", 1)
    except ValueError:
        return False
    return secrets.compare_digest(hashlib.sha256((salt + password).encode()).hexdigest(), digest)


def register_user(conn, name, email, password):
    try:
        q(conn, "INSERT INTO users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
          (name.strip(), email.strip().lower(), hash_password(password), now()))
        conn.commit()
        return True
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        return False


def authenticate(conn, email, password):
    row = q(conn, "SELECT * FROM users WHERE email = ?", (email.strip().lower(),)).fetchone()
    if row and check_password(password, row["password_hash"]):
        return row
    return None


def get_user(conn, user_id):
    return q(conn, "SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def save_preferences(conn, user_id, form):
    availability = ",".join(form.getlist("availability"))
    q(conn, """
        INSERT INTO preferences (user_id, course, term, goal, language, meeting_mode, availability, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            course=excluded.course, term=excluded.term, goal=excluded.goal,
            language=excluded.language, meeting_mode=excluded.meeting_mode,
            availability=excluded.availability, updated_at=excluded.updated_at
    """, (user_id, form["course"], form["term"], form["goal"], form["language"],
          form["meeting_mode"], availability, now()))
    conn.commit()


def get_preferences(conn, user_id):
    return q(conn, "SELECT * FROM preferences WHERE user_id = ?", (user_id,)).fetchone()


def create_group(conn, user_id, form):
    pref = get_preferences(conn, user_id)
    availability = ",".join(form.getlist("availability")) or (pref["availability"] if pref else "")
    row = q(conn, """
        INSERT INTO groups (title, course, term, goal, language, meeting_mode, availability, capacity, organizer_id, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id
    """, (form["title"].strip(), form["course"], form["term"], form["goal"], form["language"],
          form["meeting_mode"], availability, int(form["capacity"]), user_id, now())).fetchone()
    group_id = row["id"]
    q(conn, "INSERT INTO memberships (group_id, user_id, role, joined_at) VALUES (?, ?, 'organizer', ?)",
      (group_id, user_id, now()))
    conn.commit()
    return group_id


def member_count(conn, group_id):
    row = q(conn, "SELECT COUNT(*) AS n FROM memberships WHERE group_id = ?", (group_id,)).fetchone()
    return row["n"]


def join_group(conn, user_id, group_id):
    group = q(conn, "SELECT * FROM groups WHERE id = ?", (group_id,)).fetchone()
    if not group:
        return False, "Group not found."
    if q(conn, "SELECT 1 FROM memberships WHERE group_id=? AND user_id=?", (group_id, user_id)).fetchone():
        return False, "You are already in this group."
    if member_count(conn, group_id) >= group["capacity"]:
        return False, "This group is full."
    try:
        q(conn, "INSERT INTO memberships (group_id, user_id, role, joined_at) VALUES (?, ?, 'member', ?)",
          (group_id, user_id, now()))
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        return False, "You are already in this group."
    conn.commit()
    return True, "You joined the group."


def leave_group(conn, user_id, group_id):
    q(conn, "DELETE FROM memberships WHERE group_id=? AND user_id=?", (group_id, user_id))
    conn.commit()


def get_recommendations(conn, user_id):
    pref = get_preferences(conn, user_id)
    if not pref:
        return []
    my_slots = set(pref["availability"].split(","))
    joined = {r["group_id"] for r in q(conn, "SELECT group_id FROM memberships WHERE user_id=?", (user_id,))}
    result = []
    for g in q(conn, "SELECT * FROM groups ORDER BY id DESC"):
        if g["id"] in joined or member_count(conn, g["id"]) >= g["capacity"]:
            continue
        if g["course"] != pref["course"] or g["term"] != pref["term"]:
            continue
        if g["language"] != "Any" and g["language"] != pref["language"]:
            continue
        if g["meeting_mode"] != "Any" and g["meeting_mode"] != pref["meeting_mode"]:
            continue
        shared = sorted(my_slots & set(g["availability"].split(",")))
        if not shared:
            continue
        reasons = [f"Same course: {g['course']}", f"Shared time: {', '.join(shared)}"]
        score = len(shared) + (2 if g["goal"] == pref["goal"] else 0)
        if g["goal"] == pref["goal"]:
            reasons.insert(1, "Same study goal")
        result.append({"group": g, "reasons": reasons, "score": score,
                       "members": member_count(conn, g["id"]),
                       "organizer": (get_user(conn, g["organizer_id"]) or {"name": "Unknown"})["name"]})
    result.sort(key=lambda r: (-r["score"], r["group"]["id"]))
    return result


def get_my_groups(conn, user_id):
    rows = q(conn, """
        SELECT g.*, m.role FROM groups g
        JOIN memberships m ON m.group_id = g.id
        WHERE m.user_id = ?
        ORDER BY g.id DESC
    """, (user_id,)).fetchall()
    return [{"group": r, "members": member_count(conn, r["id"]), "role": r["role"]} for r in rows]


def propose_session(conn, user_id, group_id, form):
    row = q(conn, """
        INSERT INTO sessions (group_id, proposed_by, time_slot, location, status, created_at)
        VALUES (?, ?, ?, ?, 'proposed', ?) RETURNING id
    """, (group_id, user_id, form["time_slot"], form["location"].strip(), now())).fetchone()
    session_id = row["id"]
    for member in q(conn, "SELECT user_id FROM memberships WHERE group_id=?", (group_id,)).fetchall():
        q(conn, "INSERT INTO confirmations (session_id, user_id, status, responded_at) VALUES (?, ?, 'pending', ?)",
          (session_id, member["user_id"], now()))
    conn.commit()
    return session_id


def get_sessions(conn, user_id):
    rows = q(conn, """
        SELECT s.*, g.title AS group_title, u.name AS proposer
        FROM sessions s
        JOIN groups g ON g.id = s.group_id
        JOIN memberships m ON m.group_id = s.group_id AND m.user_id = ?
        JOIN users u ON u.id = s.proposed_by
        ORDER BY s.id DESC
    """, (user_id,)).fetchall()
    out = []
    for s in rows:
        yes = q(conn, "SELECT COUNT(*) AS n FROM confirmations WHERE session_id=? AND status='yes'", (s["id"],)).fetchone()["n"]
        total = q(conn, "SELECT COUNT(*) AS n FROM confirmations WHERE session_id=?", (s["id"],)).fetchone()["n"]
        mine = q(conn, "SELECT * FROM confirmations WHERE session_id=? AND user_id=?", (s["id"], user_id)).fetchone()
        if yes >= 3 and s["status"] == "proposed":
            q(conn, "UPDATE sessions SET status='confirmed' WHERE id=?", (s["id"],))
            conn.commit()
            s = q(conn, "SELECT * FROM sessions WHERE id=?", (s["id"],)).fetchone()
        out.append({"session": s, "yes": yes, "total": total, "mine": mine})
    return out


def respond_session(conn, user_id, session_id, answer):
    q(conn, "UPDATE confirmations SET status=?, responded_at=? WHERE session_id=? AND user_id=?",
      (answer, now(), session_id, user_id))
    conn.commit()


def record_attendance(conn, user_id, session_id):
    q(conn, "UPDATE confirmations SET attended=1 WHERE session_id=? AND user_id=?", (session_id, user_id))
    conn.commit()
