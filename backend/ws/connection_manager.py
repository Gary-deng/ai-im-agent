from collections import defaultdict

from fastapi import WebSocket


class ConnectionManager:
    """
    维护 user_id → set[WebSocket] 的映射。
    支持同一用户多标签页并发连接。
    """

    def __init__(self):
        self._connections: dict[str, set[WebSocket]] = defaultdict(set)

    async def connect(self, user_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self._connections[user_id].add(ws)

    def disconnect(self, user_id: str, ws: WebSocket) -> None:
        self._connections[user_id].discard(ws)

    async def send_to_user(self, user_id: str, data: dict) -> None:
        dead: set[WebSocket] = set()
        for ws in list(self._connections.get(user_id, set())):
            try:
                await ws.send_json(data)
            except Exception:
                dead.add(ws)
        self._connections[user_id] -= dead

    async def broadcast(self, user_ids: list[str], data: dict) -> None:
        for uid in user_ids:
            await self.send_to_user(uid, data)

    def is_online(self, user_id: str) -> bool:
        return bool(self._connections.get(user_id))


# 全局单例
manager = ConnectionManager()
