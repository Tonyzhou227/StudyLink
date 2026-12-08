# StudyLink — containerized study group matching app

MIS2001 Individual Assignment 3 — **Step 3: the application is separated into multiple components and each component is containerized with Docker.**

Student: Xu Zhou (125020426)

## Components

| Component | Container | Image / Build | Responsibility |
|---|---|---|---|
| Frontend + Backend | `web` | built from `Dockerfile` (`python:3.12-slim`) | Flask routes, Jinja templates, responsive CSS |
| Database | `db` | `postgres:16-alpine` | PostgreSQL 16, persistent data volume |

The two containers communicate over the private Docker Compose network. `web` waits for the `db` healthcheck (`pg_isready`) before starting. Tables are created automatically by `database.init_db()` on first start.

## Deploy (all you need)

```bash
docker compose up -d --build
```

Open **http://127.0.0.1:8000**. To stop: `docker compose down` (add `-v` to also delete the database volume).

Optional settings: `DATABASE_URL` (default points to the `db` service inside Compose), `SECRET_KEY`, `PORT`.

## Suggested walkthrough

1. Sign up (any email, e.g. `emily@link.cuhk.edu.cn`) and log in.
2. Set preferences: course `MIS2001`, term `Fall 2026`, goal `Concept review`, at least one free hour.
3. **Groups** → recommendations only appear for matching course, term, language, mode and a shared hour.
4. Join a group, then **Propose session**. Three "Confirm" responses change the session to `confirmed`; members can then record attendance.

## Repository structure

```
StudyLink/
├── Dockerfile            # web component image
├── docker-compose.yml    # web + db orchestration and healthcheck
├── .dockerignore
├── app.py                # Flask backend + routes
├── database.py           # PostgreSQL access layer, auto-init schema
├── requirements.txt      # Flask, psycopg2-binary
├── templates/            # frontend pages
├── static/style.css      # frontend styles
└── README.md
```

## Notes

- Step 1 (single local deployment with SQLite) is preserved in the Git history; this branch replaces it with separated containers.
- Passwords are salted and hashed with SHA-256; no external service is required.
- The database volume `db-data` keeps data across container restarts.
