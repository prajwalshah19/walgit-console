# Walgit access console · CS348

React and TypeScript provide the console. FastAPI serves HTTP and PostgreSQL stores the catalog, grants, sessions and audit events.

## Run locally

```sh
uv venv backend/.venv
uv pip install --python backend/.venv/bin/python -r backend/requirements.txt
(cd frontend && bun install --frozen-lockfile)
bash stage2.sh
```

Open http://127.0.0.1:8348. Local setup requires PostgreSQL 17 tools and Bun. The demo owner is `prajwal@walgit.local`, and initialization writes the local password to `.walgit/demo-password`. Run `backend/.venv/bin/python scripts/verify_stage2.py` while the app is running to check the workflow.

## OCI deployment

`deploy/compose.yml` runs Walgit and PostgreSQL 17 on prajnode with a persistent database volume and private database network. Caddy uses `deploy/Caddyfile.walgit` to route HTTPS. Provide distinct generated passwords in `deploy/secrets/db-password` and `deploy/secrets/demo-password` before starting. Restrict the parent directory to the deploy user and allow the container users to read the mounted files.

The model and keys are in `backend/schema.sql`, the workload indexes in `backend/indexes.sql`, the report in `backend/review.sql`, and the Stage 3 database evidence queries in `deploy/stage3-evidence.sql`.

## AI Usage

Prajwal Shah developed the idea, design and presentation format. ChatGPT and Codex assisted with implementation, demo preparation, testing, seeding demo data and deployment. Prajwal signed into the hosted app, changed a grant, checked the PostgreSQL rows, and reproduced the stale-edit conflict in two browser tabs. He also reviewed the SQL queries for injection protection. Agent-run checks separately covered the hosted grant workflow, PostgreSQL persistence, report updates, bound values, tenant constraints and stale edits.
