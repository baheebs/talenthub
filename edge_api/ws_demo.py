"""Demo: hold cand1's websocket open and watch a job alert arrive in real time.

Run with BOTH services up:
    cd ~/Documents/talenthub/edge_api && .venv/bin/python ws_demo.py
Then in another terminal, post a matching job through DRF:
    curl -s -X POST http://127.0.0.1:8000/api/jobs/jobs/ \
      -H "Authorization: Bearer $CACCESS" -H "Content-Type: application/json" \
      -d '{"title":"Python Engineer II","description":"Staff","skills":["python"]}'
This script prints the alert within milliseconds — no polling.
"""

import asyncio
import json

import httpx
import websockets

WS = "ws://127.0.0.1:8001/ws/realtime"
CORE = "http://127.0.0.1:8000"


def get_token(username: str, password: str) -> str:
    r = httpx.post(f"{CORE}/api/accounts/auth/token/",
                   json={"username": username, "password": password})
    return r.json()["access"]


async def main() -> None:
    token = get_token("cand1", "SuperSecret123")
    print(f"connecting as cand1 ... token: {token[:15]}...")
    async with websockets.connect(f"{WS}?token={token}") as ws:
        print("connected. Post a matching job via DRF now (see top comment).")
        while True:
            msg = json.loads(await ws.recv())
            print(f"WS <- {msg}\n")


if __name__ == "__main__":
    asyncio.run(main())