from fastapi import WebSocket


class SocketRegistry:
    """Per-process in-memory websocket registry: user_id -> {WebSocket, ...}.

    Scaling note (interview answer): with multiple FastAPI instances, a user's
    socket may live on instance B while the event lands on instance A.
    Production fix: relay pushes on a second Redis channel ("ws.fanout");
    each instance pushes only to its own local registry.
    """

    def __init__(self) -> None:
        self._sockets: dict[int, set[WebSocket]] = {}

    def add(self, user_id: int, ws: WebSocket) -> None:
        self._sockets.setdefault(user_id, set()).add(ws)

    def remove(self, user_id: int, ws: WebSocket) -> None:
        s = self._sockets.get(user_id)
        if s:
            s.discard(ws)
            if not s:
                self._sockets.pop(user_id, None)

    def all(self, user_id: int) -> list[WebSocket]:
        return list(self._sockets.get(user_id, ()))

    def users_present(self) -> set[int]:
        return set(self._sockets)


registry = SocketRegistry()