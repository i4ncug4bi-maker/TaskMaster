# TaskMaster upgrade audit

## Scope

The original GitHub `main` branch contains a FastAPI application split into auth, tasks, schemas, CRUD, database and model modules. This upgrade extends those files and retains the owner-aware tables and existing endpoints. No framework replacement or database reset was performed.

| Finding | Resolution |
| --- | --- |
| OAuth2 login and JWT subject used email, which could change or vary in case; active status and claims were not fully checked | Stable string subject from user ID, required issuer/audience/expiry/issued-at claims, case-normalized new accounts, active-user checks, correct Swagger token URL |
| Passlib/bcrypt installation could fail or vary across environments | Pinned runtime dependencies; Argon2 for new hashes; original bcrypt/bcrypt_sha256 hashes migrate on successful login |
| User registration lacked race-safe duplicate handling | DB uniqueness plus IntegrityError rollback, 409 responses |
| Whitespace-only titles, malformed deadlines and explicit nulls could enter invalid database states | Validated, trimmed task inputs; actual calendar-date checks; required fields reject null; ownership and unknown input fields forbidden |
| Owner-scoped CRUD existed but lacked automated regression coverage | Preserved owner-scoped queries; tested every read, mutation and deletion against two users |
| SQLite path was fixed and production persistence undefined | Configurable DATABASE_URL, PostgreSQL driver, health endpoint, production rejects SQLite, Docker and Render configuration |
| No complete browser dashboard | Same-origin responsive UI, task views, searchable/filterable/sortable tasks, progress metrics, light/dark themes, auth flows |
| No pinned install instructions or CI | requirements files, fresh-environment testing, automated API/browser and PostgreSQL CI jobs |
| Python cache files were tracked | Removed tracked caches and expanded ignore rules |

## Important: historical repository exposure

The Git history shows that `.env` and `taskmaster.db` were committed in an older revision and later removed. Their contents were not inspected or copied. Because the repository is public, **treat credentials and any user data in those historical files as potentially exposed**. The new branch does not contain those files or hardcoded runtime credentials.

The repository owner should rotate any exposed keys/passwords, review whether the database contains personal data and replace affected account passwords as appropriate. Removing these files from historical commits requires a separate coordinated history rewrite and force-push, followed by cache/fork review where applicable. This upgrade intentionally does not rewrite `main` history or force-push.

## Design decisions and limits

- Preserved the original task fields and SQLite schema instead of introducing a breaking migration. The schema is also supported on PostgreSQL; no destructive automatic migration is performed for older incompatible database versions.
- Kept a single same-origin FastAPI service with a small JavaScript frontend, reducing deployment complexity.
- Used short-lived bearer tokens in session storage (not persistent local storage), strict application CSP and no HTML injection from task fields. This is suitable for the portfolio scope, not a substitute for a comprehensive external security review.
- Logout clears the local session, not a server-side token denylist. No password reset, email verification or MFA flow is included.
- Authentication throttling is per-process and should be replaced with a shared rate limiter when scaling. Proxy trust must be configured for the hosting topology.
- The dashboard loads each user's task list and performs immediate local search/filter/sort; the API also supports filters and sorting. Very large task sets would benefit from server-side pagination.
- A permanent public demo requires provisioned hosting and a dedicated PostgreSQL database. Free compute may have cold starts, limits and no availability SLA.

## Verification

A clean Python virtual environment was created from the pinned dependency files and checked for dependency conflicts. Automated API tests and real Chromium browser workflows run against isolated test databases. The PostgreSQL production configuration is tested separately with a real local PostgreSQL instance and in the CI configuration. Screenshots are taken from the browser workflow, not a mockup. Hosting verification must occur after an actual public deployment.
