<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.webp">
  <img src="docs/assets/logo-light.webp" alt="Chaukas AI" width="520">
</picture>

<h3>A modular workspace platform for security, AI agents and LLM systems</h3>

<p>
First module: <b>Chaukas Deps</b> finds risky Python dependencies in your GitHub repositories<br>
and tells you what to fix first, without ever running your code.
</p>

<p>
  <a href="https://github.com/imrrohitt/ChaukasAI/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/imrrohitt/ChaukasAI/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="https://github.com/imrrohitt/ChaukasAI/actions/workflows/codeql.yml"><img alt="CodeQL" src="https://github.com/imrrohitt/ChaukasAI/actions/workflows/codeql.yml/badge.svg?branch=main"></a>
  <a href="https://github.com/imrrohitt/ChaukasAI/actions/workflows/security.yml"><img alt="Security" src="https://github.com/imrrohitt/ChaukasAI/actions/workflows/security.yml/badge.svg?branch=main"></a>
  <a href="https://scorecard.dev/viewer/?uri=github.com/imrrohitt/ChaukasAI"><img alt="OpenSSF Scorecard" src="https://api.scorecard.dev/projects/github.com/imrrohitt/ChaukasAI/badge"></a>
</p>

<p>
  <img alt="Python 3.11 | 3.12" src="https://img.shields.io/badge/Python-3.11%20%7C%203.12-1D4ED8?style=flat-square&logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.168-2563EB?style=flat-square&logo=fastapi&logoColor=white">
  <img alt="PostgreSQL" src="https://img.shields.io/badge/PostgreSQL-SQLAlchemy%202-1E40AF?style=flat-square&logo=postgresql&logoColor=white">
  <img alt="Celery" src="https://img.shields.io/badge/Celery-Redis-3B82F6?style=flat-square&logo=celery&logoColor=white">
  <img alt="React 19" src="https://img.shields.io/badge/React-19-60A5FA?style=flat-square&logo=react&logoColor=white">
  <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-5.9-2563EB?style=flat-square&logo=typescript&logoColor=white">
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/License-MIT-1D4ED8?style=flat-square"></a>
</p>

<p>
  <a href="#quick-start"><b>Quick start</b></a> ·
  <a href="#chaukas-deps"><b>Chaukas Deps</b></a> ·
  <a href="#architecture"><b>Architecture</b></a> ·
  <a href="#api-reference"><b>API</b></a> ·
  <a href="#configuration"><b>Configuration</b></a> ·
  <a href="#contributing"><b>Contributing</b></a>
</p>

<br>

<img src="docs/assets/screenshots/overview.jpg" alt="Chaukas Deps overview: tokens, repositories, health score, findings by severity and latest scans" width="900">

<sub>All screenshots use demo data.</sub>

</div>

---

## Why Chaukas

Security, agent and LLM tools usually arrive as separate products, each with its own logins, roles and job runners. Chaukas puts them on **one platform**: every module shares the same tenants, authentication, permissions, background jobs and audit trail, and brings only its own tables, APIs and screens.

| | |
| --- | --- |
| **Multi-tenant by default** | Every tenant-owned record is scoped by `account_id` |
| **Role-based access** | `resource:action` permissions, checked on each request |
| **Background jobs** | Celery and Redis, with live progress in the UI |
| **Secrets kept safe** | Company GitHub tokens are encrypted at rest and never returned by the API |
| **Module-first** | A new module is a set of models, services, routes and one sidebar entry |

## Modules

| | Module | Status | What it covers |
| :---: | --- | --- | --- |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/mark-dark.webp"><img src="docs/assets/mark-light.webp" alt="" width="28"></picture> | **Platform** | ✅ Available | FastAPI service, PostgreSQL, migrations, Celery, Redis rate limits, structured logging |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/mark-dark.webp"><img src="docs/assets/mark-light.webp" alt="" width="28"></picture> | **Identity** | ✅ Available | Tenants, company profile, users, roles, permissions, login |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/mark-dark.webp"><img src="docs/assets/mark-light.webp" alt="" width="28"></picture> | **[Chaukas Deps](#chaukas-deps)** | ✅ Available | Dependency scanning for GitHub repositories, health score, prioritized fixes |
| | Security | 🗓️ Planned | Further security modules |
| | AI agents | 🗓️ Planned | Agent modules |
| | LLM systems | 🗓️ Planned | LLM modules |

## Chaukas Deps

Connect a GitHub organization, user or repository. Chaukas Deps reads the `requirements*.txt` and `requirements/*.txt` files **as text**, works out what each listed package pulls in, checks every package against public security data, and ranks what to fix. Nothing from your repository is installed or executed.

### Five layers of protection

| Layer | What it flags | Points lost |
| --- | --- | --- |
| **Malware** | Packages listed as malicious in OSV.dev | Score is capped at 10 |
| **Vulnerability** | Known CVE, GHSA and PYSEC records, marked when actively exploited | Up to 60 |
| **Version pin** | Requirements not pinned to an exact version | Up to 20 |
| **Hash verify** | Requirements without hashes | Up to 10 |
| **Cooldown** | Releases newer than your waiting period (7 days by default) | Up to 9 |

Every scan starts at **100** and subtracts these, giving one health score per repository.

### The report

| Section | What it shows |
| --- | --- |
| **01 Executive summary** | Health score, package counts, severity, what to fix first and three risk dimensions |
| **02 Vulnerability overview** | Advisories by severity |
| **03 Dependency inventory** | Direct and transitive packages with version, latest release, status, Scorecard and licence |
| **04 Vulnerability details** | CVSS, EPSS, affected and fixed versions, references and the dependency path |
| **05 Dependency graph** | Which package brings in which |
| **06 Supply chain** | OpenSSF Scorecard checks, plus pin, hash and cooldown findings |
| **07 Remediation center** | Recommended versions, breaking-change and constraint warnings, a rewritten `requirements.txt` |

Reports can be downloaded as Markdown or JSON, or printed.

The health score (higher is better) is separate from the three risk dimensions (lower is better): **vulnerability** (how bad the known flaws are), **supply chain** (how well the packages are maintained) and **dependency** (how hard the vulnerable ones are to fix). Each report explains how they are calculated.

### A tour

<table>
<tr>
<td width="50%" valign="top">
<img src="docs/assets/screenshots/report.jpg" alt="Scan report with executive summary, severity and risk dimensions">
<p><b>Report.</b> Seven sections, from a five-second summary to a fixed requirements file.</p>
</td>
<td width="50%" valign="top">
<img src="docs/assets/screenshots/history.jpg" alt="Health score over time and scan history">
<p><b>History.</b> Every run is kept: score trend, new and fixed findings, commit, who started it and how long it took.</p>
</td>
</tr>
<tr>
<td colspan="2">
<img src="docs/assets/screenshots/repositories.jpg" alt="Repositories with the token each one uses, last score and scan actions">
<p><b>Repositories.</b> See which token reads each repository, map a different one, scan it and open its report.</p>
</td>
</tr>
</table>

| Page | What you do there |
| --- | --- |
| **Overview** `/deps` | Totals, severity breakdown, repositories that need attention, broken connections |
| **Tokens** `/deps/tokens` | Create, test, edit and delete company GitHub tokens |
| **GitHub** `/deps/github` | Add, edit, sync and remove organizations, users and repositories |
| **Repositories & scans** `/deps/repositories` | Map tokens to repositories, scan, open reports and history |

### Where the data comes from

| Source | Used for |
| --- | --- |
| [OSV.dev](https://osv.dev) | Vulnerability and malicious-package records |
| [PyPI](https://pypi.org) | Published versions and release dates |
| [deps.dev](https://deps.dev) | Dependency tree, licences, source repositories and OpenSSF Scorecard |
| [OpenSSF Scorecard](https://scorecard.dev) | Practices of the scanned repository, if it is public |
| [CISA KEV](https://www.cisa.gov/known-exploited-vulnerabilities-catalog) | Flaws that attackers are exploiting now |
| [EPSS](https://www.first.org/epss/) | Probability that a flaw will be exploited |

Each report records what these sources returned during that run, and the **(i)** buttons in the UI explain every term.

### How a scan runs

```mermaid
sequenceDiagram
    actor U as User
    participant W as Web app
    participant A as API
    participant Q as Celery worker
    participant G as GitHub
    participant S as OSV · PyPI · deps.dev · KEV · EPSS

    U->>W: Scan repository
    W->>A: POST /api/v1/deps/scans
    A->>Q: Queue job
    Q->>G: Read requirement files
    Q->>S: Look up names and versions
    Q->>Q: Rank findings, score 0 to 100
    W->>A: Poll until finished
    A-->>W: Report
```

### Security and privacy

- Repository code is **never installed or executed**; only the files a scan needs are read.
- Tokens are encrypted (Fernet) before they reach the database, shown only as their last four characters, and sent only to `api.github.com`.
- Package names and versions, including those from private repositories, are looked up on OSV.dev, PyPI and deps.dev. The name of a private repository is never sent to the Scorecard service.
- A fixed requirements file is built in memory when you ask for it (needs `deps:scan`) and is not stored.
- Every company member with `deps:view` can see repository names and reports, private repositories included.

Use a [fine-grained token](https://github.com/settings/personal-access-tokens/new) with **Contents: Read** and **Metadata: Read**, and nothing else.

### Current limits

Transitive packages are estimated from published metadata, so a real install can pick different versions; scan a fully pinned lock file for exact results. Scans made before the detailed report need to be run again to show the tree. A scan covers up to 400 requirement lines. A company can store 20 tokens and connect 50 GitHub entries. Fix pull requests, "Login with GitHub", CI checks, alerts and scheduled rescans are **not built yet**.

## Architecture

```mermaid
flowchart LR
    UI["React + Vite<br/>web/"] -- "REST + JWT" --> API["FastAPI<br/>auth · rate limit · RBAC"]
    API --> SVC["Services<br/>app/services/"]
    SVC --> DB[("PostgreSQL")]
    API -- "queue" --> REDIS[("Redis")]
    REDIS --> WORKER["Celery worker<br/>app/jobs/"]
    WORKER --> DB
    WORKER --> EXT["GitHub · OSV · PyPI<br/>CISA KEV · EPSS"]
```

| Concern | Technology |
| --- | --- |
| API | FastAPI, Uvicorn, Pydantic |
| Data | PostgreSQL, SQLAlchemy 2.0, Alembic |
| Jobs | Celery 5, Redis, Celery Beat |
| Auth | JWT access and refresh tokens, bcrypt |
| Web | React 19, TypeScript, Vite |
| Tests | pytest, in-memory SQLite |

<details>
<summary><b>Repository layout</b></summary>

```text
main.py                  API app, middleware, /health
manage.py                Server, database, worker, generators
config/                  Settings, routes, database, Celery, logging
app/controllers/         HTTP actions
app/models/              SQLAlchemy models
app/services/            Business logic
app/jobs/                Celery tasks (*_job.py)
db/migrations/           Alembic revisions
db/seeds.py              Idempotent seed data
web/                     React app
tests/                   pytest suite
docs/assets/             Logos and screenshots
```

</details>

## Quick start

**You need:** Python 3.11 or 3.12, Node.js 20.19+ (or 22.12+), PostgreSQL and Redis.

**1. Clone and install**

```bash
git clone https://github.com/imrrohitt/ChaukasAI.git
cd ChaukasAI
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**2. Configure** (then set your PostgreSQL user and password in `config/database.yml`)

```bash
cp .env.example .env
cp config/database.yml.example config/database.yml
```

**3. Prepare the database and start the API**

```bash
createdb niyam0_development
python manage.py db migrate
python manage.py db seed
python manage.py runserver
```

**4. Start the web app** in a second terminal

```bash
cd web && npm install && npm run dev
```

**5. Start the background worker** in a third terminal

```bash
python manage.py worker
```

| Service | URL |
| --- | --- |
| Web app | http://localhost:5173 |
| API | http://localhost:8000 |
| Interactive API docs (when `DEBUG=true`) | http://localhost:8000/docs |

Sign in with `admin@example.com` / `password123`.

> [!WARNING]
> The seed creates demo users that all share this password. It is for local development only; change or remove them before any shared environment.

> [!NOTE]
> Without a worker, jobs run inside the web process. That is fine for local development, and the UI shows **Background worker off**.

## Configuration

Settings load from `.env`, which is not committed. `DATABASE_URL` overrides `config/database.yml`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `APP_NAME` | `Niyam0` | Service title |
| `APP_ENV` | `development` | Selects the `database.yml` section |
| `DEBUG` | `true` | API docs and open CORS |
| `SECRET_KEY` | placeholder | Application secret |
| `JWT_SECRET_KEY` | placeholder | Token signing secret |
| `TOKEN_ENCRYPTION_KEY` | empty | Encrypts stored GitHub tokens |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `15` | Access token lifetime |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` | Refresh token lifetime |
| `DATABASE_URL` | from `database.yml` | PostgreSQL URL override |
| `REDIS_URL` | `redis://localhost:6379/0` | Rate limiter and cache |
| `CELERY_BROKER_URL` | `redis://localhost:6379/2` | Job queue |
| `GITHUB_TOKEN` | empty | Optional public-read token, raises GitHub's rate limit |
| `TRUST_PROXY_HEADERS` | `false` | Read the client address from `X-Forwarded-For`; only behind your own proxy |
| `RATE_LIMIT_ENABLED` | `true` | Toggle rate limiting |
| `RATE_LIMIT_REQUESTS_PER_MINUTE` | `100` | Limit per user or IP |
| `LOG_LEVEL` | `INFO` | Log level |
| `LOG_COLOR` | `true` | Colored console output |
| `LOG_SQL` | `true` | Log SQL statements |

> [!IMPORTANT]
> With `APP_ENV=production` the app refuses to start unless `SECRET_KEY`, `JWT_SECRET_KEY` and `TOKEN_ENCRYPTION_KEY` are random values of at least 32 characters. Changing `TOKEN_ENCRYPTION_KEY` makes saved tokens unreadable.

## Command line

| Command | Purpose |
| --- | --- |
| `python manage.py runserver` | API with auto-reload |
| `python manage.py worker` | Celery worker |
| `python manage.py scheduler` | Celery Beat |
| `python manage.py db migrate` | Apply migrations |
| `python manage.py db rollback` | Roll back one step |
| `python manage.py db seed` | Load seed data |
| `python manage.py db status` | Current revision |
| `python manage.py routes` | List routes |
| `pytest` | Run the tests |

After pulling new changes, run `python manage.py db migrate` and `python manage.py db seed`, then restart the worker.

## API reference

All endpoints live under `/api/v1` and answer in one envelope:

```json
{ "success": true, "data": {} }
{ "success": false, "error": "message", "code": 401 }
```

Protected routes expect `Authorization: Bearer <access_token>`.

```bash
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@example.com","password":"password123"}'
```

<details>
<summary><b>Identity endpoints</b></summary>

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/health` (no `/api/v1` prefix) | none | Liveness |
| POST | `/auth/login` | none | Returns user and tokens |
| POST | `/auth/refresh` | none | New access token |
| GET | `/profile` | bearer | Current user, tenant, roles, permissions |
| GET | `/account/members` | bearer | Active members |
| GET | `/account/organization_settings` | bearer | Company profile |
| PATCH | `/account/organization_settings` | bearer | Update company profile |
| GET | `/reference/countries` | bearer | Country list |

There is no public sign-up. Sign-in allows 10 attempts per email and address in 15 minutes.

</details>

<details>
<summary><b>Chaukas Deps endpoints</b> (paths under <code>/api/v1/deps</code>)</summary>

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/overview`, `/status`, `/tokens`, `/sources`, `/settings` | `deps:view` |
| GET | `/repositories`, `/repositories/{id}`, `/scans`, `/scans/{id}` | `deps:view` |
| POST | `/scans`, `/sources/{id}/sync`, `/sources/{id}/scan` | `deps:scan` |
| POST | `/tokens`, `/tokens/{id}/check`, `/sources`, `/mapping` | `deps:manage` |
| GET | `/tokens/{id}/repositories` | `deps:manage` |
| PATCH | `/tokens/{id}`, `/sources/{id}`, `/settings` | `deps:manage` |
| DELETE | `/tokens/{id}`, `/sources/{id}` | `deps:manage` |

Every role can view. `member` and `basic` can also sync and scan. `deps:manage` belongs to `admin`, `superadmin`, `site_admin` and `job_admin`.

</details>

## Roadmap

- [x] Platform, tenants, authentication and permissions
- [x] Chaukas Deps: GitHub connections, scans, health score, reports and history
- [ ] Scheduled rescans
- [ ] Email and Slack alerts
- [ ] CI check
- [ ] Automated fix pull requests
- [ ] More security, AI agent and LLM modules

## Quality and security

| Workflow | What it does |
| --- | --- |
| [CI](.github/workflows/ci.yml) | Ruff lint, tests on Python 3.11 and 3.12, PostgreSQL migration and API smoke test, web build on Node 20 and 22 |
| [CodeQL](.github/workflows/codeql.yml) | Static analysis of Python, TypeScript and workflow code |
| [Security](.github/workflows/security.yml) | pip-audit, npm audit, Bandit and Gitleaks, also every night |
| [Dependency review](.github/workflows/dependency-review.yml) | Blocks pull requests that add vulnerable packages |
| [Scorecard](.github/workflows/scorecard.yml) | OpenSSF supply-chain checks |
| [Release](.github/workflows/release.yml) | Publishes a GitHub release for each `v*.*.*` tag |

Dependabot proposes dependency updates weekly. See the [security policy](SECURITY.md) to report a vulnerability.

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) for the checks to run first.

<details>
<summary><b>Adding a new module</b></summary>

1. Add models under `app/models/` and export them from `app/models/__init__.py`.
2. Create a migration with `python manage.py generate migration <name>`, then run `python manage.py db migrate`.
3. Put business rules in `app/services/` and HTTP handling in `app/controllers/`.
4. Register routes in `config/routes.py`, and protect them with `authenticate_user()` and `require_permission(...)`.
5. Add `account_id` to every tenant-owned record.
6. Extend `db/seeds.py` if the module needs starter data.
7. Add tests under `tests/`.
8. For UI, add a sidebar entry in `web/src/modules.ts`, pages under `web/src/pages/` and routes in `web/src/layout/AppShell.tsx`.
9. Add the module to the [Modules](#modules) table.

</details>

## License

Released under the [MIT License](LICENSE).

---

<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/mark-dark.webp">
  <img src="docs/assets/mark-light.webp" alt="Chaukas AI mark" width="64">
</picture>

<b>Chaukas AI</b><br>
<sub><i>Chaukas</i> (चौकस) means vigilant.</sub>

</div>
