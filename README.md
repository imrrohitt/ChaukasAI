# Chaukas AI

Chaukas AI is a workspace platform for **security**, **AI agents**, and **LLM systems**. The product is built module by module. Each module owns its tables, APIs, and UI, and sits on the same tenant, auth, and job platform.

The repository today ships the platform foundation, the **Identity** module, and **Chaukas Deps**. Further security, agent, and LLM modules are added here as they land.

## Modules

| Module | Status | What it covers |
| --- | --- | --- |
| Platform | Shipped | FastAPI service, PostgreSQL, migrations, Celery, Redis rate limits, structured logging |
| Identity | Shipped | Tenants, company profile, users, roles, permissions, bearer tokens, login |
| Chaukas Deps | Shipped (reports) | GitHub repositories (public, or private with a company token), `requirements*.txt` scan, health score, prioritized findings |
| Security | Planned | Added in a later module |
| AI agents | Planned | Added in a later module |
| LLM systems | Planned | Added in a later module |

When a module ships, add a row here and a short section under [Module notes](#module-notes). Do not describe work that is not in the tree.

## Stack

| Concern | Technology |
| --- | --- |
| API | FastAPI, Uvicorn |
| Data | PostgreSQL, SQLAlchemy 2.0, Alembic |
| Jobs | Celery 5, Redis, Celery Beat |
| Auth | JWT access and refresh tokens (`Authorization: Bearer`), bcrypt passwords |
| Access | Account-scoped roles and `resource:action` permissions |
| Limits | Redis sliding window, per user or IP |
| Web | React, Vite, TypeScript (`web/`) |

Python **3.11 or 3.12**. PostgreSQL and Redis are required for a full local stack. Tests use in-memory SQLite and do not need Redis.

## Repository layout

```
main.py                  API app, middleware, /health
manage.py                Server, database, workers, generators
config/                  Settings, routes, database, Celery, logging
app/controllers/         HTTP actions
app/models/              SQLAlchemy models
app/services/            Business logic
app/jobs/                Celery tasks (*_job.py)
db/migrations/           Alembic revisions
db/seeds.py              Idempotent seed data
web/                     React app: dashboard, sidebar, profile, Chaukas Deps
tests/                   pytest
```

Routes live in `config/routes.py`. New module endpoints are registered there.

## Getting started

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
cp config/database.yml.example config/database.yml

createdb niyam0_development
python manage.py db migrate
python manage.py db seed
python manage.py runserver
```

API: `http://localhost:8000`  
Docs (when `DEBUG=true`): `http://localhost:8000/docs`

Web app:

```bash
cd web
npm install
npm run dev
```

UI: `http://localhost:5173`. Vite proxies `/api` to the API. After login the sidebar shows **Dashboard**, **Chaukas Deps**, and **Profile**.

Optional, in other terminals:

```bash
python manage.py worker
python manage.py scheduler
```

## Identity module

Tenants are `accounts`. A user belongs to a tenant through `account_users` and receives one or more roles. Company profile (name, locale, timezone, departments) is stored on the account.

Login returns a bearer access token and a refresh token. Protected routes read `Authorization: Bearer <access_token>`. The access token carries the primary role and workspace permission keys.

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/health` | none | Liveness |
| POST | `/api/v1/auth/login` | none | Email and password. Returns user and tokens |
| POST | `/api/v1/auth/refresh` | none | New access token from a refresh token |
| GET | `/api/v1/profile` | bearer | Current user, tenant, roles, permissions |
| GET | `/api/v1/account/members` | bearer | Active members of the tenant |
| GET | `/api/v1/account/organization_settings` | bearer | Company profile |
| PATCH | `/api/v1/account/organization_settings` | bearer | Update company name, locale, departments |
| GET | `/api/v1/reference/countries` | bearer | Country catalog |

There is no public sign-up. Accounts and users are created by seed data or by an admin flow that will be added later.

Responses use one envelope:

```json
{ "success": true, "data": {} }
{ "success": false, "error": "message", "code": 401 }
```

Local seed password for every demo user is `password123`. Change it before any shared environment.

| Email | Role |
| --- | --- |
| `admin@example.com` | admin and superadmin |
| `recruiter@example.com` | recruiter |
| `hm@example.com` | hiring_manager |
| `coordinator@example.com` | coordinator |
| `interviewer@example.com` | interviewer |
| `sourcer@example.com` | sourcer |
| `approver@example.com` | approver |
| `jobadmin@example.com` | job_admin |
| `basic@example.com` | member |

Tenant created by seed: **Acme Corp** (`acme-corp`).

```bash
curl -X POST localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@example.com","password":"password123"}'
```

## Chaukas Deps module

Chaukas Deps is the first security module (`/deps` in the sidebar). A company connects GitHub **sources**, a background job fetches their repositories, and a scan reads `requirements*.txt` and `requirements/*.txt` as text. Nothing from a repository is installed or executed.

The sidebar has four pages under Chaukas Deps: **Overview** (`/deps`), **Tokens** (create, test, edit, delete), **GitHub** (add, edit, sync, delete) and **Repositories & scans** (scan, history, and mapping a token to particular repositories). A repository's mapped token overrides the token of the GitHub entry it came from.

**Connecting GitHub** ("+ Add from GitHub"):

1. Pick a saved token, add a new personal access token, or continue without one (public repositories only).
2. Paste an organization, user or repository link.
3. The `niyam0.deps_sync` job fetches the repositories; the screen shows the count as it runs.

A company can store up to 20 tokens and connect up to 50 sources. Tokens are encrypted (Fernet) before they are written to `github_tokens`, are never returned by the API (only the last four characters), and are only sent to `api.github.com`. Use a fine-grained token with **Contents: Read** and **Metadata: Read**. Set `TOKEN_ENCRYPTION_KEY` in production; development falls back to `SECRET_KEY`, and changing the key makes saved tokens unreadable. Every member of the company with `deps:view` sees the repository names and reports, including those of private repositories.

The scan checks five layers and stores a health score plus prioritized findings:

| Layer | What it flags |
| --- | --- |
| Malware | Packages listed as malicious in OSV.dev |
| Vulnerability | Known CVEs and GHSA records, with CISA KEV and EPSS when those feeds are available |
| Pin | Requirements that are not pinned to an exact version |
| Hash | Requirements that do not include hashes |
| Cooldown | Releases newer than the company cooldown (7 days by default) |

Only packages written in those requirement files are checked, not their transitive dependencies. A scan is capped at 400 requirement lines. Package names and versions (also from private repositories) are looked up on OSV.dev and PyPI.

| Method | Path (under `/api/v1/deps`) | Permission |
| --- | --- | --- |
| GET | `/overview`, `/status`, `/tokens`, `/sources`, `/repositories`, `/repositories/{id}`, `/settings`, `/scans`, `/scans/{id}` | `deps:view` |
| POST | `/scans`, `/sources/{id}/sync`, `/sources/{id}/scan` | `deps:scan` |
| POST | `/tokens`, `/tokens/{id}/check`, `/sources`, `/mapping` | `deps:manage` |
| GET | `/tokens/{id}/repositories` | `deps:manage` |
| PATCH | `/tokens/{id}`, `/sources/{id}` | `deps:manage` |
| DELETE | `/tokens/{id}`, `/sources/{id}` | `deps:manage` |
| PATCH | `/settings` | `deps:manage` |

Every role can view. `member` and `basic` can also sync and scan. Tokens, sources and the cooldown need `deps:manage` (`admin`, `superadmin`, `site_admin`, `job_admin`).

**What a scan is checked against.** OSV.dev (CVE, GHSA, PYSEC and malicious-package records), PyPI (versions and release dates), CISA KEV (actively exploited flaws) and EPSS (chance of exploitation). Each run records what these returned (`summary.sources`), the report shows it, and "i" buttons in the UI explain the terms. The texts live in `web/src/pages/deps/glossary.tsx`.

**Scan history.** Every run is kept: score, findings, commit, who started it and how long it took. A repository's page (`/deps/repos/{id}`, API `GET /repositories/{id}`, permission `deps:view`) lists the runs with what each one added and fixed compared with the previous scored run, and charts the score. Disconnecting a source keeps the history, and a repository renamed on GitHub keeps it too.

Run the background worker with `python manage.py worker`. Without one, jobs run inside the web process (meant for local development) and the page shows "Background worker off". Not built yet: fix pull requests, "Login with GitHub", CI check, alerts.

After pulling this module run `python manage.py db migrate` and `python manage.py db seed`.

## Configuration

With `APP_ENV=production` the app refuses to start unless `SECRET_KEY`, `JWT_SECRET_KEY` and `TOKEN_ENCRYPTION_KEY` are random values of at least 32 characters. Sign-in allows 10 attempts per email and address in 15 minutes.

Settings load from `.env`. `.env` is not committed. `DATABASE_URL` overrides `config/database.yml`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `APP_NAME` | `Niyam0` | Service title |
| `APP_ENV` | `development` | Selects the `database.yml` section |
| `DEBUG` | `true` | OpenAPI docs and open CORS |
| `SECRET_KEY` | placeholder | Change outside local use |
| `JWT_SECRET_KEY` | placeholder | Change outside local use |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `15` | Access token lifetime |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` | Refresh token lifetime |
| `DATABASE_URL` | from `database.yml` | Postgres URL override |
| `REDIS_URL` | `redis://localhost:6379/0` | Rate limiter and cache |
| `CELERY_BROKER_URL` | `redis://localhost:6379/2` | Celery broker |
| `LOG_LEVEL` | `INFO` | Log level |
| `LOG_COLOR` | `true` | ANSI colors in the console |
| `LOG_SQL` | `true` | Colored SQL lines |
| `RATE_LIMIT_ENABLED` | `true` | Toggle rate limiting |
| `RATE_LIMIT_REQUESTS_PER_MINUTE` | `100` | Window size per user or IP |
| `GITHUB_TOKEN` | empty | Optional public-read token for Chaukas Deps |
| `TOKEN_ENCRYPTION_KEY` | empty | Encrypts stored company GitHub tokens; required in production |
| `TRUST_PROXY_HEADERS` | `false` | Read the client address from `X-Forwarded-For`; only behind your own proxy |

## Commands

| Command | Purpose |
| --- | --- |
| `python manage.py runserver` | API with reload |
| `python manage.py db migrate` | Apply migrations |
| `python manage.py db rollback` | Roll back one step |
| `python manage.py db seed` | Run seeds |
| `python manage.py db status` | Current revision |
| `python manage.py routes` | Print routes |
| `python manage.py worker` | Celery worker |
| `python manage.py scheduler` | Celery Beat |
| `pytest` | Tests |

## Module notes

### Platform

Request path: auth middleware (JWT into `request.state.current_user`), rate limit, request log, then the route in `config/routes.py`. Controllers call services. Services return `success()` or `failure()`. Models inherit `BaseModel`.

SQL is logged by the app logger when `LOG_SQL=true`: SELECT blue, INSERT green, UPDATE yellow, DELETE red. SQLAlchemy engine echo stays off so those lines are not duplicated.

### Identity

Tables: `accounts`, `users`, `account_users`, `roles`, `account_user_roles`, `permissions`, `role_permissions`, `departments`.

`admin`, `superadmin`, and `site_admin` bypass permission checks. Other roles use the keys stored on the access token and resolved again from the database for the current tenant.

### Chaukas Deps

Sidebar entry: **Chaukas Deps**. New modules register the same way in `web/src/modules.ts` and get a route in `web/src/layout/AppShell.tsx`.

Tables: `github_tokens`, `github_sources`, `deps_repositories`, `deps_scans`, `deps_packages`, `deps_findings`, `audit_logs`. Every row is scoped by `account_id`. Stored tokens are encrypted; the API returns only a hint.

Code lives in `app/controllers/deps_controller.py`, `app/services/deps/`, `app/jobs/deps_scan_job.py`, and `app/jobs/deps_sync_job.py`. The UI is under `web/src/pages/deps/`.

## Adding a module

1. Add models under `app/models/` and export them from `app/models/__init__.py`.
2. Add a migration with `python manage.py generate migration <name>`, then `python manage.py db migrate`.
3. Put business rules in `app/services/` and HTTP in `app/controllers/`.
4. Register routes in `config/routes.py`.
5. Extend `db/seeds.py` if the module needs starter data.
6. Add tests under `tests/`.
7. If the module has UI, add a sidebar entry in `web/src/modules.ts` and a page under `web/src/pages/`.
8. Update the [Modules](#modules) table and add a subsection under [Module notes](#module-notes).

Tenant-owned records include `account_id`. Authenticated routes call `authenticate_user()` and `require_permission(...)` where a permission applies.

## Tests

```bash
pytest
```

Tests create a fresh SQLite schema per test and disable rate limiting.
