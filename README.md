# StudyLink — Study Group Matching App

MIS2001 Individual Assignment 3 — **Step 1: an application with frontend, backend and a database, deployable locally, committed and pushed to GitHub.**

Student: Xu Zhou (125020426)

## What it does

StudyLink helps CUHK(SZ) undergraduates form study groups of 3–5 students. Students register, save their course / term / goal / language / meeting mode / free hours, receive explained group recommendations, join or create groups, propose a study session and record attendance.

This is a faithful but compact implementation of the MVP from the StudyLink PRD, built as three logical layers:

| Layer | Files | Technology |
|---|---|---|
| Frontend | `templates/*.html`, `static/style.css` | HTML / CSS / Jinja, responsive |
| Backend | `app.py` | Flask (Python) |
| Database | `database.py`, `studylink.db` | SQLite |

## Local deployment

```bash
python -m pip install -r requirements.txt
python app.py
```

Open **http://127.0.0.1:8000** in a browser. The SQLite database `studylink.db` is created automatically on first run. No other service or configuration is needed.

Optional environment variables: `PORT` (default `8000`), `DATABASE_PATH` (default `./studylink.db`), `SECRET_KEY`.

## Suggested walkthrough

1. Sign up (any email works, e.g. `emily@link.cuhk.edu.cn`) and log in.
2. Set preferences: course `MIS2001`, term `Fall 2026`, goal `Concept review`, at least one free hour.
3. Open **Groups** → recommended groups appear only when course, term, language, mode and a shared hour all match.
4. Join a group, then **Propose session**. Three "Confirm" responses change the session to `confirmed`; members can then record attendance.

## Repository structure

```
StudyLink/
├── app.py              # Flask routes (backend)
├── database.py         # SQLite access layer (database)
├── requirements.txt
├── templates/          # Frontend pages
├── static/style.css    # Frontend styles
├── .gitignore
└── README.md
```

## Notes

- Step 1 keeps all three layers in one local deployment. Step 3 of the assignment separates them into Docker containers.
- Passwords are salted and hashed with SHA-256; no real university email service is required.
