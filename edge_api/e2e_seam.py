"""End-to-end test at the service seam.

Requires both services running:
    make run            (in another terminal)
    make e2e            (or: cd edge_api && .venv/bin/python e2e_seam.py)

Proves, with zero mocks:
  register + company + job created on DRF (:8000)
    -> Redis event published on commit
    -> FastAPI subscriber (:8001) matches a local subscription
    -> notification row written to talenthub_edge
    -> visible through the FastAPI notifications API
"""

import time
import redis as redis_lib
import httpx

CORE = "http://127.0.0.1:8000"
EDGE = "http://127.0.0.1:8001"
PW = "SuperSecret123"


def _token(client, username: str) -> str:
    r = client.post(f"{CORE}/api/accounts/auth/token/",
                    json={"username": username, "password": PW})
    r.raise_for_status()
    return r.json()["access"]


def main() -> int:
    tag = str(int(time.time()))          # unique per run: re-runs never collide
    co_user, cd_user = f"e2e_co_{tag}", f"e2e_cand_{tag}"
    c = httpx.Client(timeout=15)
    # Preflight: fail fast with a precise diagnosis instead of a 20s blind poll.

    try:
        redis_lib.from_url("redis://localhost:6379/0").ping()
        print("[preflight] Redis reachable on 6379")
    except Exception as exc:
        print(f"[preflight] FAIL: Redis not reachable ({exc}). "
              f"Start it (docker start talenthub-redis or: make redis), then re-run.")
        return 1

    # Pub/sub is live-only: an event published before the subscriber attaches
    # is lost forever. Gate on /health until it's actually listening.
    for _ in range(30):
        h = c.get(f"{EDGE}/health").json()
        if h.get("subscriber_attached"):
            print("[preflight] subscriber attached to channel 'events'")
            break
        time.sleep(1)
    else:
        print("[preflight] FAIL: subscriber not attached within 30s. "
              "Is Redis reachable and the subscriber task running?")
        return 1

    # 1) register both roles through the API
    for user, role in ((co_user, "company"), (cd_user, "candidate")):
        r = c.post(f"{CORE}/api/accounts/register/",
                   json={"username": user, "email": f"{user}@e2e.local",
                         "password": PW, "role": role})
        assert r.status_code == 201, f"register {user}: {r.status_code} {r.text}"

    co_tok, cd_tok = _token(c, co_user), _token(c, cd_user)

    # 2) company creates its company
    r = c.post(f"{CORE}/api/accounts/company/",
               headers={"Authorization": f"Bearer {co_tok}"},
               json={"name": f"E2E Corp {tag}"})
    assert r.status_code == 201, f"create company: {r.status_code} {r.text}"

    # 3) candidate subscribes on the EDGE service (its own database)
    r = c.post(f"{EDGE}/api/v1/subscriptions",
               headers={"Authorization": f"Bearer {cd_tok}"},
               json={"filters": {"skills": ["e2e-probe"]}})
    assert r.status_code == 201, f"subscribe: {r.status_code} {r.text}"

    # 4) company posts a matching job through DRF ONLY — FastAPI is never called
    job_title = f"E2E Probe {tag}"
    r = c.post(f"{CORE}/api/jobs/jobs/",
               headers={"Authorization": f"Bearer {co_tok}"},
               json={"title": job_title, "description": "seam test",
                     "skills": ["e2e-probe"]})
    assert r.status_code == 201, f"job create: {r.status_code} {r.text}"

    # 5) poll the EDGE API until the subscriber writes the notification row
    deadline = time.time() + 20
    while time.time() < deadline:
        r = c.get(f"{EDGE}/api/v1/notifications",
                  headers={"Authorization": f"Bearer {cd_tok}"})
        assert r.status_code == 200, f"notifications: {r.status_code} {r.text}"
        matches = [n for n in r.json()
                   if n["type"] == "job.match" and n["payload"].get("title") == job_title]
        if matches:
            print(f"E2E PASS: '{job_title}' matched the subscription via the "
                  f"Redis event bus; notification row written to talenthub_edge.")
            return 0
        time.sleep(1)

    print("E2E FAIL: notification never arrived. Is the FastAPI subscriber "
          "attached to channel 'events' (check the uvicorn log line)?")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())