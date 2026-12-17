# API-db: Containerised FastAPI + PostgreSQL with a Secure CI/CD Pipeline

A FastAPI service and PostgreSQL run with Docker Compose, plus a GitHub Actions pipeline that **tests, scans and publishes** the image. I stopped the database on purpose to show the API fails cleanly (503, not a crash) and recovers without a restart.

**Full lab write-up, with the persistence proof and the failure drill: [api-db-writeup.md](api-db-writeup.md)**

## Architecture

```mermaid
flowchart LR
    client([curl]) -->|"127.0.0.1:8000 only"| api

    subgraph compose["Docker Compose network"]
        api["api<br/>FastAPI · non-root UID 10001<br/>healthcheck: GET /health"]
        db[("db<br/>postgres:16<br/>healthcheck: pg_isready")]
        api -->|"db:5432<br/>new connection per request"| db
    end

    db --- vol[("named volume<br/>pgdata")]
    api -. "starts only after db is healthy" .-> db
```

- **Multi-stage image.** Dependencies are installed in a builder stage, and only the packages and `main.py` reach the final image, which runs as a non-root user.
- **Postgres isn't published to the host.** Only the API is reachable, and only on `127.0.0.1`.
- **Fails cleanly.** If the database is down, every endpoint returns `503 database unavailable`. Because each request opens a fresh connection, the API recovers by itself when the database comes back.

## CI/CD pipeline

```mermaid
flowchart LR
    trigger([push to main / PR]) --> test["test<br/>ruff + pytest"]
    test --> build["build<br/>docker build"]
    test --> scan["scan<br/>Trivy report, then<br/>Trivy gate: CRITICAL/HIGH"]
    build --> publish
    scan --> publish["publish (main only)<br/>push to GHCR<br/>:sha and :latest, record digest"]
```

| Control | Why |
|---|---|
| Trivy **gate** fails the build on fixable CRITICAL or HIGH CVEs | vulnerable images never get published. The gate caught a HIGH CVE in the Debian base image, which was fixed with `apt-get upgrade` in the Dockerfile |
| `trivy-action` **pinned to a commit SHA** | the action's tags were hijacked in a supply-chain attack, and a SHA can't be moved |
| `permissions: contents: read` by default, **`packages: write` only on `publish`** | least privilege: the test and scan jobs can't push anything |
| Publish only on `push` to `main` | pull requests are tested and scanned, never published |
| Images tagged with the **commit SHA** and the **digest recorded** in the job summary | a rollback redeploys a known-good image instead of rebuilding |
| `concurrency` with `cancel-in-progress` | a new push cancels the outdated run |

A deliberately failing pull request showed that the test gate stops the build before anything is built or published.

## Run it

```bash
cp .env.example .env            # set your own password in BOTH lines (letters and numbers only)
docker compose up -d --build
curl -s http://127.0.0.1:8000/health                  # {"status":"ok"}
curl -s -X POST http://127.0.0.1:8000/items -H 'content-type: application/json' -d '{"name":"milk"}'
curl -s http://127.0.0.1:8000/items
```

**Tests (no database needed, the DB is faked):**

```bash
pip install -r requirements.txt -r requirements-dev.txt
ruff check . && pytest -q
```

**Pull the published image** (this works once the GHCR package is set to public):

```bash
docker pull ghcr.io/syswale/api-db:latest
```

## Evidence

| | |
|---|---|
| **Both services healthy** ![healthy](evidence/1-stack_healthy.png) | **Data survives `docker compose down`** ![persistence](evidence/2-persistence.png) |
| **DB stopped: API returns 503, doesn't crash** ![db stopped](evidence/3-db_stopped.png) | **DB restored: API recovers with no restart** ![db restored](evidence/4-db_restored.png) |

## API

| Method | Path | Response |
|---|---|---|
| GET | `/health` | `200 {"status":"ok"}`, or `503` if the DB is unreachable |
| POST | `/items` | `201 {"id":1,"name":"milk"}`; `422` if `name` is missing |
| GET | `/items` | `200 [{"id":1,"name":"milk"}, ...]` |

## Cleanup

```bash
docker compose down       # keeps the data volume
docker compose down -v    # also deletes the data
```
