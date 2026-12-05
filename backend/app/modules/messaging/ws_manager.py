"""In-memory WebSocket connection registry for real-time private chat delivery."""

import time
import uuid
from typing import Any

from fastapi import WebSocket


class ChatWebSocketManager:
    """Tracks active WebSocket connections keyed by user_id."""

    def __init__(self) -> None:
        self._connections: dict[uuid.UUID, set[WebSocket]] = {}
        self._consumed_tickets: dict[str, int] = {}

    def consume_ticket(self, jti: str, exp: int) -> bool:
        """Consume a single-use WebSocket ticket JTI; return False on replay."""
        now = int(time.time())
        expired = [key for key, ts in self._consumed_tickets.items() if ts <= now]
        for key in expired:
            self._consumed_tickets.pop(key, None)
        if not jti or jti in self._consumed_tickets:
            return False
        self._consumed_tickets[jti] = exp
        return True

    async def connect(
        self,
        user_id: uuid.UUID,
        websocket: WebSocket,
        *,
        already_accepted: bool = False,
        subprotocol: str | None = None,
    ) -> None:
        if not already_accepted:
            await websocket.accept(subprotocol=subprotocol)
        self._connections.setdefault(user_id, set()).add(websocket)

    def disconnect(self, user_id: uuid.UUID, websocket: WebSocket) -> None:
        sockets = self._connections.get(user_id)
        if not sockets:
            return
        sockets.discard(websocket)
        if not sockets:
            self._connections.pop(user_id, None)

    async def send_to_user(self, user_id: uuid.UUID, payload: dict[str, Any]) -> None:
        sockets = list(self._connections.get(user_id, ()))
        for ws in sockets:
            try:
                await ws.send_json(payload)
            except Exception:
                self.disconnect(user_id, ws)


ws_manager = ChatWebSocketManager()
