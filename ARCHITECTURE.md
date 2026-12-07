# TalentHub — Architecture

A two-service job board / talent marketplace. A Django/DRF **core** is the
transactional system of record; a FastAPI **edge** is the single client-facing
entry point that adds real-time delivery. The two communicate only over HTTP
and a Redis event bus — they share no code and no database.

## Why two services

DRF/Django is the strongest tool for transactional domain logic (jobs, the
application state machine, RBAC, password resets) but has no natural home for
long-lived connections and fan-out to many clients at once. FastAPI is the
strongest tool for exactly that: websockets, async HTTP proxying, and
high-throughput event handling. So the split isn't a framework preference —
**the core owns the data and the business rules; the edge owns the client
relationship and real-time delivery.** Neither does the other's job.

## The services

- **core_api (Django/DRF, :8000)** — owns the `talenthub_core` database.
  Users (candidate / company / admin roles), companies, jobs, applications
  with a legal-transition state machine, and password reset. Publishes domain
  events to Redis after each commit. Not reachable by clients.
- **edge_api (FastAPI, :8001)** — owns the `talenthub_edge` database.
  The only surface the client talks to: a BFF that proxies REST to the core
  with the client's token, a Redis subscriber that turns events into
  notifications, a websocket for live push, and a dashboard that aggregates
  data from both services in one call.

## Data

Two logical databases, one Postgres cluster:

- `talenthub_core` — users, companies, jobs, applications (the domain).
- `talenthub_edge` — job subscriptions, notifications, and an idempotency
  event log (the edge's own state).

No cross-database queries. The only cross-service paths are HTTP (BFF proxy)
and the `events` Redis channel. That isolation is deliberate: independent
migrations, no coupling, and a boundary you can point at.

## File map

    core_api/            Django/DRF core
    ├── accounts/       User (roles), Company, password reset; RBAC + JWT
    ├── jobs/           Job model (JSONB skills), viewset, event publish
    ├── applications/   Application + state machine, event publish
    ├── events/         Redis publisher (self-contained payloads)
    └── config/         settings (auth, DB, DRF, email), urls, Swagger

    edge_api/            FastAPI edge (BFF + realtime)
    ├── app/
    │   ├── config.py   Settings from .env
    │   ├── db.py       async SQLAlchemy (talenthub_edge only)
    │   ├── models.py   JobSubscription, Notification, EventLog
    │   ├── auth.py     shared-JWT validation (fail fast on bad tokens)
    │   ├── proxy.py    one async httpx client + shared forward()
    │   ├── registry.py in-memory websocket registry {user_id: {ws}}
    │   ├── matching.py pure function: does a job match a subscription?
    │   ├── subscriber.py Redis consumer → match → persist → push
    │   └── routers/    jobs (BFF), accounts (auth BFF), subscriptions,
    │                   dashboard (aggregation), realtime (websocket)
    ├── tests/          matching, subscriber-flow (real DB), BFF/API tests
    ├── e2e_seam.py     end-to-end test across both live services
    └── Makefile        run / test / e2e / ci targets

## Request flow (BFF proxy)

```mermaid
sequenceDiagram
    participant C as Client
    participant E as FastAPI edge
    participant D as DRF core
    participant PC as Postgres core
    C->>E: GET /api/v1/jobs (Bearer token)
    E->>E: validate JWT (shared key)
    E->>D: GET /api/jobs/jobs/ (same token)
    D->>PC: query
    D-->>E: jobs JSON
    E-->>C: 200 jobs
```

## Real-time flow (event bus)

```mermaid
sequenceDiagram
    participant D as DRF core
    participant R as Redis
    participant E as FastAPI edge
    participant P as Postgres edge
    participant C as Client
    D->>D: INSERT job, commit
    D->>R: PUBLISH events {job.created, full job}
    R-->>E: subscriber receives event
    E->>P: match local job_subscriptions
    E->>P: INSERT notification (deduped via event_log)
    E-->>C: websocket push {job.match} to live sockets
```

The websocket is the presence layer; the `notifications` table is the durable
one. A client that was offline gets catch-up from the table on reconnect —
push for being here, the row for being away.

## Auth

One shared JWT signing key (HS256). The core mints tokens; the edge verifies
them with the same key, so **a single client token is trusted on both
services** and user identity flows end-to-end. The edge validates first and
fails fast on a bad token, so garbage never reaches the core.

## Testing

- **Unit** — the application state machine (legal/illegal/terminal transitions),
  the job-match filter (pure function), publisher payload shape.
- **API** — DRF RBAC + auth + password-reset matrix; the edge BFF (token
  pass-through, 401-on-garbage, core-status pass-through) and its own data.
- **End-to-end** — `e2e_seam.py` boots both services against real Postgres and
  Redis and asserts the full path: a job posted on the core produces a
  notification the edge can read. No mocks.
- **CI** — GitHub Actions runs lint, both suites on real Postgres + Redis, and
  the e2e on every push.

Note: `transaction.on_commit` callbacks never fire under the unit-test runner
(tests never commit), so a broken event publish is invisible to the unit
suite — only the e2e test catches it. That's why the e2e job exists.

## Running locally

    make redis     # start/check Redis
    make migrate   # apply migrations
    make run       # both services (Ctrl-C stops both)
    make test      # both suites
    make e2e       # the end-to-end seam test
    make ci        # mirror of the GitHub Actions run

Requires Postgres (two logical DBs) and Redis; both can run natively or in
containers. Copy `.env.example` to `.env` and fill in the keys.

## Known limitations (deliberate, and named on purpose)

1. **Single-instance realtime.** The websocket registry and subscriber are
   per-process. Scaling past one instance needs a `ws.fanout` Redis channel so
   each instance pushes to its own local sockets.
2. **At-most-once event delivery.** `PUBLISH` after commit can drop an event
   if Redis is unavailable at that instant. The production fix is a durable
   queue (Celery / Kafka / NATS).
3. **`create_all`, not Alembic.** The edge schema is created at startup.
   The production-grade tool is Alembic versioned migrations.
4. **Symmetric JWT key.** A single shared HS256 key keeps one codebase simple;
   production would use asymmetric signing so a leaked key can't mint tokens
   for the other service.
