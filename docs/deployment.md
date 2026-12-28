# Deployment and rollback guide

This guide deploys DriftGauge for real use. The synthetic demo needs none of it:
`docker compose up --build` is enough.

> DriftGauge has not completed security review or clinical validation. Do not load real
> people's data until both are signed off (see `threat-model.md` and
> `clinical-validation-plan.md`).

## 1. What you run

| Service | Image | Holds |
| --- | --- | --- |
| `web` | `frontend/Dockerfile` | Static app and reverse proxy to the API |
| `api` | `backend/Dockerfile` | API. Connects as `driftgauge_app`, which owns nothing |
| `migrate` | same image as `api` | One-shot schema migration, as the schema owner |
| PostgreSQL 17 | managed service recommended | All data, encrypted at the storage layer too |

TLS terminates in front of `web`. The API is never exposed directly.

## 2. Secrets

Keep these in a secret manager and inject them at start. Never write them to a file in the
repository, an image, or a log.

| Name | Used by | Purpose |
| --- | --- | --- |
| `DRIFTGAUGE_MASTER_KEY` | `api` | Base64 of 32 random bytes. Wraps every user's data key |
| `DRIFTGAUGE_DATABASE_URL` | `api` | Connection as `driftgauge_app` |
| `DRIFTGAUGE_MIGRATION_DATABASE_URL` | `migrate` | Connection as the schema owner |
| `DRIFTGAUGE_APP_DB_PASSWORD` | `migrate` | Password the migration sets for `driftgauge_app` |
| `DRIFTGAUGE_CLERK_PUBLISHABLE_KEY` | `api` | Public key of the Epsilon ID (Clerk) application. Not a secret |
| `DRIFTGAUGE_CLERK_AUTHORIZED_PARTIES` | `api` | Comma-separated web origins allowed to present session tokens, e.g. `https://driftgauge.example` |
| `DRIFTGAUGE_CLERK_FRONTEND_API` | web image build | Address of the Epsilon ID instance, added to the page's content security policy |

Sign-in is Epsilon ID only. The API never holds a Clerk secret key: it checks session
tokens against the instance's published signing keys (fetched over HTTPS and cached for an
hour), so the API needs outbound access to that address. In the Clerk dashboard, add the
DriftGauge web origin to the allowed origins and enable the native macOS application.

Generate the master key once:

```sh
python -c "import base64,os;print(base64.b64encode(os.urandom(32)).decode())"
```

**Losing the master key makes all personal data unreadable for good.** Store it with
versioning and a tested recovery path, separate from database backups. Database backups
without the key are useless to an attacker, and equally useless to you.

## 3. Prepare the database

1. Create a PostgreSQL 17 database with storage encryption, TLS required, automated
   backups and point-in-time recovery.
2. Create an owner role for the schema. It needs `CREATEROLE` for the first migration,
   which creates `driftgauge_app`. It should not be a superuser.
3. Restrict network access to the `api` and `migrate` workloads only.

## 4. Build and publish images

Build from a tagged commit so every deployment is traceable and reversible:

```sh
git checkout v0.1.0
docker build -t registry.example/driftgauge-api:v0.1.0 backend
docker build -t registry.example/driftgauge-web:v0.1.0 frontend
docker push registry.example/driftgauge-api:v0.1.0
docker push registry.example/driftgauge-web:v0.1.0
```

Keep the previous two releases' images available. Rollback depends on them.

## 5. Deploy

```sh
export DRIFTGAUGE_API_IMAGE=registry.example/driftgauge-api:v0.1.0
export DRIFTGAUGE_WEB_IMAGE=registry.example/driftgauge-web:v0.1.0
# secrets injected by your secret manager into the environment

docker compose -f docker-compose.prod.yml run --rm migrate   # 1. schema first
docker compose -f docker-compose.prod.yml up -d api web      # 2. then the services
```

Checks before sending traffic:

```sh
curl -fsS https://your-host/api/v1/health          # {"status":"ok","version":"0.1.0"}
```

- Sign in with an Epsilon ID test user, add a check-in, open the dashboard, delete the account.
- Confirm `POST /api/v1/auth/demo` answers 404 (demo mode off) and `/api/v1/auth/config` says `configured: true`.
- Confirm the `api` logs contain route templates only, with no addresses or ids.

Settings that must hold in production: `DRIFTGAUGE_COOKIE_SECURE=true`,
`DRIFTGAUGE_DEMO_MODE=false`, `DRIFTGAUGE_LLM_ENABLED=false`.

## 6. Rollback

Decide first which kind of release you are undoing.

### A. Application only (no schema change)

The common case. Point back to the previous image tags and restart:

```sh
export DRIFTGAUGE_API_IMAGE=registry.example/driftgauge-api:v0.0.9
export DRIFTGAUGE_WEB_IMAGE=registry.example/driftgauge-web:v0.0.9
docker compose -f docker-compose.prod.yml up -d api web
curl -fsS https://your-host/api/v1/health
```

Do not run `migrate` when rolling back. Sessions survive; nobody is signed out.

### B. Release that included a migration

Migrations are written to be **backward compatible for one release**: they add, and the
previous application version keeps working against the new schema. So:

1. Roll the application back as in A. Leave the schema where it is.
2. Only if the new schema itself is the fault, downgrade it, with the **newer** image:

   ```sh
   docker compose -f docker-compose.prod.yml run --rm migrate \
     python -m alembic downgrade -1
   ```

   Take a backup first. A downgrade that drops a column or table destroys the data in it.

3. Never downgrade past `0001`: its downgrade drops every table.

### C. Data damage

Restore the database to a point in time before the damage, into a **new** instance, check
it, then switch `DRIFTGAUGE_DATABASE_URL`. The master key must be the one in use at that
time. People who deleted their account or withdrew consent after the restore point must be
erased again: replay the erasures from the `deletion_receipts` timestamps and the audit
trail before reopening.

### Rollback triggers

Roll back without waiting for a diagnosis when any of these hold for five minutes after a
release: health check failing, error rate above 2% of requests, sign-in failing, or any
sign that one person can see another's data. The last one is also a security incident:
take the service offline first.

## 7. Routine operations

- **Backups.** Daily, encrypted, retained 30 days. Test a restore every quarter.
- **Erasure and backups.** A deleted account disappears from backups as they expire, at
  most 30 days later. State this in your privacy notice.
- **Master key rotation.** Ciphertexts carry a key version (`v1`). Rotation needs a
  re-wrap of each user's data key; this tool is not written yet. Plan it before go-live.
- **Sessions.** Held by Epsilon ID; tokens live about a minute and are renewed by the
  client. Revoke a session or a user in the Clerk dashboard. Password rules, second factor
  and guessing limits are Epsilon ID settings.
- **Updates.** Rebuild images monthly for base image and dependency fixes.

## 8. CI/CD

`.github/workflows/ci.yml` runs on pull requests and on demand: backend lint and tests
against PostgreSQL, frontend type-check, unit tests and build. It is path-filtered and
cancels superseded runs. Browser tests run against the compose stack and are started by
hand (`workflow_dispatch`), because they are the slowest job. Image publishing and
deployment are deliberately manual until the security review is complete.
