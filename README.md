# DriftGauge

A privacy-first personal wellbeing tool. It compares a person's own recent activity and
check-ins with **their own** earlier baseline, explains every signal in plain language,
and stays out of the way when there is not enough data to say anything.

DriftGauge does not diagnose, does not monitor other people, does not advise on medication
and makes no clinical decisions. It has **not** been clinically validated. The demo runs on
synthetic data only, pending security and clinical review.

## Run the demo

```sh
docker compose up --build
```

Open <http://localhost:8080> and choose **Open the synthetic demo account**. The demo needs
no account, and the repository holds no passwords or keys: the database credentials and the
encryption key are generated on first start and kept in a volume.

## Sign-in: Epsilon ID

People sign in with Epsilon ID (Clerk), in the web app and in the macOS app. DriftGauge has
no login, password or profile store of its own. The server checks the Epsilon ID session
token on every request and finds a person's rows through a keyed hash of their Epsilon ID
user id. Name, email and sign-in security stay in Epsilon ID; check-ins, mood, memoir, study
journal and meals stay in DriftGauge and are never written to the Epsilon ID profile or its
metadata.

To switch it on, give the public key of the Epsilon ID Clerk application (no Clerk secret
is used by this service):

```sh
DRIFTGAUGE_CLERK_PUBLISHABLE_KEY=pk_...            # public
DRIFTGAUGE_CLERK_AUTHORIZED_PARTIES=http://localhost:8080
DRIFTGAUGE_CLERK_FRONTEND_API=https://clerk.example.com   # web build: allows the page to reach it
docker compose up --build
```

Without a key the sign-in page says Epsilon ID is not set up, and only the synthetic demo
accounts can be opened (demo mode only).

To use another port: `DRIFTGAUGE_PORT=9090 docker compose up --build`.

The account holds about 120 days of generated data with a ten-day shift at the end, so the
dashboard shows an explained alert. To try the whole path from nothing: choose **Start an
empty private demo account**,
switch on the purposes you want in **Privacy**, download the synthetic sample export from
**Import**, upload it, add a check-in, read the alert, download the report, then delete the
account. `podman compose up --build` works the same way.

Reset the demo with `docker compose down -v`.

## What is in the box

| Part | Where | Notes |
| --- | --- | --- |
| Web app | `frontend/` | SvelteKit, TypeScript, static build served by nginx |
| API and analytics | `backend/` | FastAPI, versioned under `/api/v1` only |
| Database | PostgreSQL 17 | Alembic migrations, row-level security on every personal table |
| macOS app | `macos/` | SwiftUI client of the same API |
| Guides | `docs/` | Deployment and rollback, threat model, privacy, clinical validation plan |

Features: Epsilon ID sign-in, per-purpose consent with erase-on-withdrawal, import of a person's own
export (X archive, Mastodon outbox, JSON, CSV), daily check-ins, drift index against a
personal baseline, explained signals, configurable alerts, weekly summaries, downloadable
report, full data export, account deletion, private memoir with revision history, a
voluntary KMT N-of-1 study journal, and a meal planner.

## How the analysis works

For each signal the last 7 days are compared with the 56 days before, using medians and
the median absolute deviation, after removing weekly rhythm where history allows.

- A signal is assessed only with at least 21 baseline days and 4 recent days. Otherwise it
  says "not enough data".
- A shift must be large (default 1.5 times normal day-to-day variation), unlikely by chance
  (permutation test, false discovery rate held at 5% across all signals), and present two
  days running.
- Every result carries a bootstrap range, the number of days behind it and other
  explanations to consider first.
- Missing days stay missing. Days outside an import's coverage are never counted as zero.

See `backend/driftgauge/analytics/drift.py` and `docs/clinical-validation-plan.md`.

## Privacy by design

- **Minimisation.** Post text is reduced to a few numbers and discarded. Reposts and other
  people's words are dropped before analysis.
- **Encryption.** Personal columns are sealed with AES-256-GCM under a per-user key, which
  is wrapped by a master key held outside the database.
- **Isolation.** PostgreSQL row-level security scopes every query to one person. The API
  role owns nothing and cannot bypass it.
- **Consent.** Each purpose is separate. Withdrawing one erases its data at once.
- **Logs.** Only method, route template, status and duration. No addresses, bodies or ids.
- **Optional AI wording** is off by default, needs an operator switch and a separate
  consent, and has no provider wired in this release.

Details: `docs/privacy.md` and `docs/threat-model.md`.

## Develop and test

```sh
# backend: needs a throwaway PostgreSQL 17 that the tests may wipe
docker run -d --rm --name driftgauge-test-pg -e POSTGRES_HOST_AUTH_METHOD=trust \
  -e POSTGRES_DB=driftgauge_test -p 127.0.0.1:55462:5432 docker.io/library/postgres:17
cd backend && uv sync && uv run ruff check . && uv run pytest

# frontend
cd frontend && npm ci && npm run check && npm run test:unit && npm run build
npm run storybook            # component gallery (npm run build-storybook for a static copy)
npx playwright install chromium
npm run test:e2e             # browser tests against the running demo

# macOS app (on a Mac)
cd macos && swift build && swift test
```

The browser tests walk the full path: import, check-in, explained alert, report, deletion.
The macOS app is described in `macos/README.md`, including signing and distribution.

## Status

First working build. Open items are tracked in Linear under EPSILON-1062 to EPSILON-1066.
