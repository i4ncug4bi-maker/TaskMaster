# TaskMaster

A full-stack personal task management application built with Python, FastAPI, SQLAlchemy and a responsive browser interface. TaskMaster provides a private workspace to organize priorities, track deadlines and measure progress.

**Live demo:** [Open TaskMaster](https://taskmaster-muqx.onrender.com) · [API documentation](https://taskmaster-muqx.onrender.com/docs)

![TaskMaster dashboard with example tasks](docs/dashboard.png)

## Features

- Account registration and sign-in using OAuth2-compatible, expiring JWT access tokens.
- Private task workspaces — ownership is enforced on every task operation in the API.
- Create, view, edit, complete, reopen and delete tasks.
- Low, medium and high priorities, custom categories and optional calendar deadlines.
- Search, filter and sort tasks; dedicated views for today's tasks, overdue work and completed tasks.
- Live completion statistics and progress tracking.
- Responsive desktop and mobile layout, accessible form controls, light and dark themes.
- Interactive OpenAPI documentation at `/docs` and service health at `/health`.

## Screenshots

Screenshots are captured from the working application with synthetic demonstration data by the automated browser tests.

| Sign in | Dark mode |
| --- | --- |
| ![Sign-in page](docs/sign-in.png) | ![Dashboard in dark mode](docs/dashboard-dark.png) |

<img src="docs/mobile.png" width="310" alt="Responsive TaskMaster mobile dashboard">

## Technology stack

| Layer | Technologies |
| --- | --- |
| API | Python 3.12, FastAPI, Uvicorn, Pydantic |
| Persistence | SQLAlchemy, SQLite for development, PostgreSQL for hosting |
| Authentication | PyJWT (HS256), Argon2 password hashing, OAuth2 bearer tokens |
| Frontend | HTML5, responsive CSS, vanilla JavaScript, Fetch API |
| Quality | pytest, HTTPX, Playwright/Chromium, GitHub Actions |
| Hosting | Docker, Render-compatible Blueprint, external PostgreSQL |

## Run locally

### 1. Clone and create a virtual environment

```bash
git clone https://github.com/i4ncug4bi-maker/TaskMaster.git
cd TaskMaster
git switch portfolio-ready
python -m venv .venv
```

Activate the environment:

**Windows PowerShell**

```powershell
.\.venv\Scripts\Activate.ps1
```

**Windows Command Prompt**

```bat
.venv\Scripts\activate.bat
```

**macOS / Linux**

```bash
source .venv/bin/activate
```

### 2. Install the pinned dependencies

```bash
python -m pip install -r requirements.txt
```

### 3. Set up the environment

Copy `.env.example` to a new file named `.env` in the root of the repository. Generate a private key:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Paste the generated value after `SECRET_KEY=` in your local `.env`. Keep it private. The remaining settings in the example work for local development.

| Variable | Purpose |
| --- | --- |
| `SECRET_KEY` | Required random JWT signing key, at least 32 bytes |
| `DATABASE_URL` | SQLite locally; PostgreSQL for hosted use |
| `APP_ENV` | `development` or `production` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Token lifetime, defaults to 60 minutes |

### 4. Start the application

```bash
python -m uvicorn app.main:app --reload --port 8001
```

- **Application:** http://127.0.0.1:8001/
- **API documentation:** http://127.0.0.1:8001/docs
- **Health check:** http://127.0.0.1:8001/health

Create your own account in the browser. No supplied demo password or shared account is required. The app creates its tables automatically on first startup.

### Existing TaskMaster users

This upgrade retains the existing database schema and API route structure. Back up any existing local `taskmaster.db` before upgrading; do not delete it. Databases matching the original repository models remain readable. Existing valid bcrypt/bcrypt_sha256 hashes are verified and migrated to Argon2 on successful login. Older JWTs must be replaced with a fresh login. Very old databases that predate the owner-aware model may require a separate migration; do not use them in production without checking their schema.

## API overview

All task endpoints require an `Authorization: Bearer <access_token>` header. In Swagger, enter your account email in the OAuth2 **username** field and your password in the password field; Swagger requests and applies the token automatically.

| Method | Route | Result |
| --- | --- | --- |
| POST | `/auth/register` | Register an account (201) |
| POST | `/auth/login` | OAuth2 form login; returns a bearer token (200) |
| GET | `/auth/me` | Current account (200) |
| GET | `/tasks/` | List own tasks (200) |
| POST | `/tasks/` | Create task (201) |
| GET | `/tasks/{task_id}` | Retrieve own task (200) |
| PUT / PATCH | `/tasks/{task_id}` | Update supplied fields (200) |
| DELETE | `/tasks/{task_id}` | Delete own task (204) |
| GET | `/health` | Database readiness (200 / 503) |

List queries support `search`, `priority`, `category`, `done` and `sort` (`default`, `newest`, `deadline`, `priority`, `title`). Missing/invalid credentials return 401, inaccessible tasks return 404, duplicate registrations return 409, invalid request fields return 422, and throttled authentication returns 429.

Example task payload:

```json
{
  "title": "Prepare project demo",
  "category": "Work",
  "due_date": "2027-01-15",
  "priority": "High",
  "done": false
}
```

## Architecture

```text
Browser (HTML / CSS / JavaScript)
       |
       | Same-origin JSON and bearer token
       v
FastAPI routers (auth, tasks)
       |
       | Pydantic schemas / authentication / CRUD
       v
SQLAlchemy models and sessions
       |
       +--- SQLite (development)
       +--- PostgreSQL (production)
```

```text
app/
  main.py             Routes, lifespan, static UI and security headers
  config.py           Environment configuration
  database.py         SQLAlchemy engine and sessions
  models.py           User and Task database models
  schemas.py          Request and response validation
  auth.py             Password hashing and JWT authentication
  crud.py             Ownership-scoped task queries
  routers/            API endpoints
  static/             Responsive browser interface
tests/                API, Chromium, PostgreSQL integration tests
docs/                 Screenshots, audit and portfolio notes
.github/workflows/    Continuous integration
Dockerfile            Container build for production
render.yaml           Free web-service Blueprint
```

## Tests

Install the development dependencies and Chromium:

```bash
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
python -m pytest -q
```

The test suite uses disposable SQLite databases and random signing keys. It covers registration, login, JWT claims and expiration, inactive accounts, existing password migration, input validation, task CRUD, data isolation, filtering, and throttling. Browser tests exercise registration, task creation/editing/deletion, completion, search/filter/sort, theme persistence, logout and mobile layout against a real Uvicorn server. They also test safe rendering of task text.

For the optional PostgreSQL integration test, set `TASKMASTER_TEST_POSTGRES_URL` to a **dedicated disposable test database**, then run `python -m pytest -q tests/test_postgres.py`. GitHub Actions runs both the standard suite and the PostgreSQL job.

To refresh screenshots, set `CAPTURE_SCREENSHOTS=1` before running `tests/test_browser.py`. These files only contain synthetic example data.

## Deployment

The repository includes a Dockerfile and `render.yaml` for a Render web service with persistent external PostgreSQL. A production database URL and signing key are required; a local SQLite file is not suitable for a free Render web service because the local filesystem is ephemeral. Free hosting may sleep or have resource limits.

1. Create a dedicated PostgreSQL database on a provider such as Neon. Keep the connection string secret; use a TLS-enabled connection string.
2. In Render, create a new Blueprint from this repository and select the `portfolio-ready` branch. Review the selected free web-service plan before deploying.
3. Enter the PostgreSQL connection string for `DATABASE_URL` in the service's environment settings. Render generates `SECRET_KEY` through the Blueprint; keep that key stable between deploys.
4. Deploy, open `/health`, and verify it returns `{"status":"ok"}`. Register a test account, create and update a task, sign out and sign in to verify persistence.
5. The public demo is [https://taskmaster-muqx.onrender.com](https://taskmaster-muqx.onrender.com).

See [Render free service limitations](https://render.com/docs/free). The application is deployed on Render with Neon PostgreSQL. The hosted service was verified with live registration, login, task CRUD, account isolation, validation, and browser-based task management and persistence.

## Security and operational scope

- JWTs require a valid signature, expiration, issuer, audience and immutable string user ID.
- Passwords are hashed with Argon2, not stored as plaintext. Legacy hashes are upgraded on login.
- Task queries are scoped to the authenticated owner; clients cannot assign ownership in a request.
- Same-origin browser requests use session-storage bearer tokens and a strict application CSP. Sign-out clears the browser token; issued tokens otherwise expire naturally.
- Environment files, databases, caches and virtual environments are excluded from new commits.
- Authentication has basic per-process throttling. A public, multi-instance production service should add shared rate limiting, trusted proxy configuration, monitoring, backups, recovery flows and email verification.

See [project audit](docs/audit.md) for findings and known limits, including historical repository exposure.

## Author

**Gheorghe-Gabriel Iancu** — Python developer portfolio project.

[Portfolio and CV copy](docs/portfolio.md)
