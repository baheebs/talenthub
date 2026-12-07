# TalentHub — Where Are We (map of the whole project)

_Last updated: after M2.5 (dashboard). All paths relative to `~/Documents/talenthub`._

## 1. The two services, one sentence each

- **core_api (Django/DRF)** — owns `talenthub_core`: users, companies, jobs, applications.
  Transactional system of record. Publishes domain events to Redis after every commit.
- **edge_api (FastAPI)** — owns `talenthub_edge`: subscriptions, notifications, event log.
  Single entry point (BFF): proxies REST to DRF with the client's token, consumes Redis
  events, and pushes live alerts over websockets.

## 2. File map

### Root
| File | Purpose |
|---|---|
| `.env` | All secrets/URLs (JWT key, Postgres, Redis, Django key). Git-ignored. |
| `.gitignore` | Excludes `.env`, `.venv`, `__pycache__`. |
| `requirements` | Split per service: `core_api/requirements.txt`, `edge_api/requirements.txt` (each in its own `.venv`). |

### core_api/ (Django, port 8000, DB `talenthub_core`)
```
core_api/
├── manage.py
├── config/
│   └── settings.py      ← .env loading, AUTH_USER_MODEL=accounts.User,
│                          SIMPLE_JWT with shared JWT_SIGNING_KEY,
│                          DRF + drf-spectacular config, DATABASES
├── accounts/
│   ├── models.py        ← User (role: candidate/company/admin), Company
│   ├── serializers.py   ← Register, CompanyCreate, User (with company)
│   ├── permissions.py   ← IsCompanyOwner (RBAC: admin / company-scoped)
│   ├── views.py         ← register, company create, /me
│   └── urls.py          ← register, company, me, auth/token, auth/token/refresh
├── jobs/
│   ├── models.py        ← Job (skills JSONB, indexes, FK company)
│   ├── serializers.py   ← JobSerializer (+ company_name)
│   ├── views.py         ← JobViewSet: role-scoped queryset, RBAC on writes,
│   │                      perform_create → publish job.created on commit
│   └── urls.py          ← DefaultRouter → /api/jobs/jobs/
├── applications/
│   ├── models.py        ← Application + ALLOWED state machine + transition()
│   ├── serializers.py   ← ApplicationSerializer (state read-only)
│   ├── views.py         ← ModelViewSet + partial_update drives the state
│   │                      machine; publishes application.state_changed
│   └── tests.py         ← 3 tests: legal path, illegal move, terminal states
├── events/
│   ├── publisher.py     ← Redis publish, self-contained payloads, event_id
│   └── tests.py         ← 1 test: publisher payload shape (mocked Redis)
└── pytest.ini           ← DJANGO_SETTINGS_MODULE=config.settings
```
**REST surface (internal, not client-facing):** `/api/jobs/jobs/`,
`/api/applications/applications/`, `/api/accounts/...`, Swagger at `/api/docs/`.

### edge_api/ (FastAPI, port 8001, DB `talenthub_edge`)
```
edge_api/
├── app/
│   ├── config.py        ← Settings from .env; builds edge_db_url
│   ├── db.py            ← async SQLAlchemy engine (talenthub_edge ONLY)
│   ├── models.py        ← JobSubscription, Notification, EventLog
│   ├── auth.py          ← shared-JWT validation (optional_user; bad → 401)
│   ├── proxy.py         ← CoreClient: one async httpx client, 10s timeout
│   ├── registry.py      ← in-memory websocket registry {user_id: {ws}}
│   ├── matching.py      ← pure fn job_matches_subscription (unit-tested)
│   ├── subscriber.py    ← Redis consumer → match → notifications + push
│   ├── ws_demo.py       ← (root of edge_api, not app/) runnable demo client
│   └── routers/
│       ├── jobs.py          ← BFF proxy: GET/POST jobs, GET/POST/PATCH applications
│       ├── subscriptions.py ← edge's own data: subscriptions + notifications
│       └── dashboard.py     ← M2.5: one call aggregates DRF jobs+applications
│                              with local notifications (asyncio.gather)
│   └── main.py          ← lifespan: create_all → start subscriber task →
│                          include routers; health endpoint
├── tests/
│   ├── test_matching.py       ← 4 tests: filter matching (pure)
│   └── test_subscriber_flow.py← 4 tests: event → notification on REAL edge DB,
│                                 dedupe via event_log, non-match → nothing
└── requirements.txt
```

## 3. How the four M2 screens fit together

```
Screen 1 (edge DB)  ── models.py + db.py + create_all in main.py
        │
Screen 2 (BFF+JWT)  ── auth.py + proxy.py + routers/jobs.py
        │               client token validated here, forwarded to DRF
        │
Screen 3 (subscriber)── matching.py + subscriber.py + routers/subscriptions.py
        │               Redis event → match → Notification row → registry push
        │
Screen 4 (websocket)  ── routers/realtime.py + registry + ws_demo.py
                          socket registers; subscriber pushes; catch-up replay
```
Plus **M2.5** = `routers/dashboard.py` (the BFF's reason to exist: one request,
three sources, two services).

## 4. The complete flow (what to draw in the README)

```mermaid
sequenceDiagram
    participant C as Client
    participant E as FastAPI edge (8001)
    participant P as Postgres talenthub_edge
    participant R as Redis (events)
    participant D as DRF core (8000)
    participant PC as Postgres talenthub_core

    Note over C,D: REST (BFF proxy, shared JWT)
    C->>E: GET /api/v1/jobs (Bearer token)
    E->>E: validate JWT (shared key)
    E->>D: GET /api/jobs/jobs/ (same token)
    D->>PC: query talenthub_core
    D-->>E: jobs JSON
    E-->>C: 200 jobs

    Note over C,D: Realtime (no HTTP to FastAPI)
    D->>PC: INSERT job (committed)
    D->>R: PUBLISH events {job.created, full job}
    R-->>E: subscriber task receives event
    E->>P: read job_subscriptions (match filter)
    E->>P: INSERT notification (+ event_log dedupe)
    E-->>C: WS push {job.match} to live sockets
```

## 5. Verified so far (green)

- M0: both services up, migrated, `/health` OK, Redis ping OK
- M1: RBAC (company-only writes), JWT both flows, state machine (illegal → 400),
  `job.created` + `application.state_changed` visible in `redis-cli subscribe events`,
  DRF pytest 4/4
- M2: one token accepted on both services; garbage token → 401 at BFF;
  cross-service flow proven (DRF-only job post → row in `talenthub_edge` → REST read);
  websocket catch-up + live push proven; matching tests 4/4; dashboard aggregates
  jobs + applications + notifications in one call

## 6. What's left (M4, portfolio-grade)

| # | Item | Why it matters |
|---|---|---|
| M4a | Integration test at the seam (this doc's `test_subscriber_flow.py`, + CI with real services) | Most portfolios never test the service boundary |
| M4b | README: this diagram + "why two services?" + 3 honest "what I'd change" notes | What a senior interviewer looks for |
| M4c | Free-tier deploy (two logical DBs on one managed PG + Redis + both APIs) | Live URL = the LinkedIn asset |
| M4d | LinkedIn post | Distribution |
| M4.5 | Small React demo page (last; demo-video layer, not the backend story) | Optional, only if time |

## 7. Known limitations (name them — don't hide them)

1. **Single-instance registry.** `registry` + subscriber are per-process. Scaling fix:
   `ws.fanout` Redis channel, each instance pushes to its own local sockets.
2. **At-most-once event delivery.** `PUBLISH` after commit can lose an event if Redis
   dies in that instant. Production fix: persistent queue (Celery/Kafka).
3. **`create_all` instead of Alembic** for the edge schema. Production tool is Alembic.
