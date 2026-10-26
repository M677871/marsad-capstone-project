# Mrsad

An AI attendance and exam-proctoring platform that plugs into a university's Student
Information System (SIS).
- **Attendance:** a classroom camera drafts the register, and the instructor reviews and
  finalizes it.
- **Absences:** repeated absences lead to warning letters and, eventually, a drop decision that
  the instructor makes.
- **Exams:** room cameras take the register and flag conditions for the instructor to confirm or
  dismiss.

**Nothing the model produces is final until a person says so.**

Start with the repository's [root README](../README.md). It covers what to install, the
first-time setup of both systems, how to run them, a demo, and the end-to-end suite. This folder
holds Mrsad alone. The mock SIS it talks to lives in `../SIS/`, and the two share nothing but
HTTP.

| Folder | What | More |
|---|---|---|
| `backend/` | The API: FastAPI, SQLAlchemy 2 (async) with Alembic, PostgreSQL with pgvector | [backend/README.md](backend/README.md) |
| `frontend/` | The dashboard: React, Vite and TanStack Query | [frontend/README.md](frontend/README.md) |
| `ML/` | `mrsad_ml`, the inference-only models the API runs, plus the offline training notebook | [ML/README.md](ML/README.md) |
| `docs/` | What is built, the plan, the current state, the refactor and the cleanup | [docs/README.md](docs/README.md) |
| `public/` | Static files the dashboard serves (the Mrsad logo) | — |
| `docker-compose.yml`, `docker/` | The development database: PostgreSQL with pgvector on port 5434, plus an empty `mrsad_test` database for the backend's tests | — |

## Running it
Start the database from the repository root (copy `marsad/.env.example` to `marsad/.env` first):
```bash
docker compose -f marsad/docker-compose.yml up -d
```
Then start the API and the dashboard, each from its own folder:
```bash
cd marsad/backend  && .venv/Scripts/python -m uvicorn app.main:app --port 8000   # one worker
cd marsad/frontend && npm run dev                                                # :5174
```
The SIS has to be running too (`SIS/`, ports 4000 and 5173). Each part's README says how to set
it up and how to test it.

## Rules that hold everywhere
[CLAUDE.md](CLAUDE.md) holds the conventions and the hard rules, among them:
- the only module that calls the SIS (`backend/app/core/sis_client.py`), and the SIS-first drop;
- Object-Relational Mapper (ORM) only, with no raw SQL;
- no secrets, weights or personal data in git or in logs;
- no model training on this machine.

The repository's [CLAUDE.md](../CLAUDE.md) holds the rules that span both systems.
