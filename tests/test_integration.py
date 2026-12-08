"""Integration smoke test used by the GitHub Actions CI job.

Runs against a real PostgreSQL instance via DATABASE_URL.
"""

import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database as db
import app as study_app


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def main():
    db.init_db()
    base = study_app.app
    suffix = uuid.uuid4().hex[:8]
    clients = []

    check(base.test_client().get("/").status_code == 200, "home page must return 200")

    for i in range(3):
        client = base.test_client()
        email = f"ci_{i}_{suffix}@link.cuhk.edu.cn"
        r = client.post("/signup", data={
            "name": f"CI User {i}", "email": email, "password": "study123",
        }, follow_redirects=True)
        check(b"Account created" in r.data, "signup must succeed")
        r = client.post("/login", data={"email": email, "password": "study123"},
                        follow_redirects=True)
        check(b"Welcome back" in r.data, "login must succeed")
        r = client.post("/preferences", data={
            "course": "MIS2001", "term": "Fall 2026", "goal": "Concept review",
            "language": "English", "meeting_mode": "On campus",
            "availability": ["Tue 20:00", "Thu 19:00"],
        }, follow_redirects=True)
        check(b"Preferences saved" in r.data, "preferences must be saved")
        clients.append(client)

    r = clients[0].post("/groups", data={
        "title": f"CI group {suffix}", "course": "MIS2001", "term": "Fall 2026",
        "goal": "Concept review", "language": "English", "meeting_mode": "On campus",
        "capacity": "4", "availability": ["Tue 20:00", "Thu 19:00"],
    }, follow_redirects=True)
    check(b"Group created" in r.data, "group creation must succeed")

    r = clients[1].get("/groups")
    check(b"Shared time" in r.data, "recommendation must show shared time")
    check(f"CI group {suffix}".encode() in r.data, "new group must be recommended")
    conn = db.connect(os.environ["DATABASE_URL"])
    row = db.q(conn, "SELECT id FROM groups WHERE title = ? ORDER BY id DESC LIMIT 1",
               (f"CI group {suffix}",)).fetchone()
    check(row is not None, "created group must exist in database")
    group_id = row["id"]
    conn.close()

    for client in clients[1:]:
        r = client.get(f"/groups/{group_id}/join", follow_redirects=True)
        check(b"You joined the group" in r.data, "joining group must succeed")

    r = clients[0].post(f"/groups/{group_id}/session", data={
        "time_slot": "Tue 20:00", "location": "Library 3F",
    }, follow_redirects=True)
    check(b"Session proposed" in r.data, "session proposal must succeed")

    conn = db.connect(os.environ["DATABASE_URL"])
    row = db.q(conn, "SELECT id FROM sessions WHERE group_id = ? ORDER BY id DESC LIMIT 1",
               (group_id,)).fetchone()
    check(row is not None, "proposed session must exist in database")
    session_id = row["id"]
    conn.close()
    check(f"/sessions/{session_id}/respond/yes" in clients[0].get("/sessions").get_data(as_text=True),
          "session must be visible to members")

    for client in clients:
        client.get(f"/sessions/{session_id}/respond/yes")

    r = clients[0].get("/sessions")
    check(b"confirmed" in r.data, "session must become confirmed after 3 yes votes")
    check(b"I attended" in r.data, "attendance action must be available")

    print("ALL_INTEGRATION_TESTS_PASSED")


if __name__ == "__main__":
    main()
