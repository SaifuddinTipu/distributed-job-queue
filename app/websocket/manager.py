import asyncio
import json
import logging
from collections import defaultdict

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self):
        self._connections: dict[str, list[WebSocket]] = defaultdict(list)

    async def connect(self, job_id: str, websocket: WebSocket):
        await websocket.accept()
        self._connections[job_id].append(websocket)
        logger.info("WS connected for job %s (total=%d)", job_id, len(self._connections[job_id]))

    def disconnect(self, job_id: str, websocket: WebSocket):
        self._connections[job_id].remove(websocket)
        if not self._connections[job_id]:
            del self._connections[job_id]

    async def broadcast(self, job_id: str, data: dict):
        dead = []
        for ws in list(self._connections.get(job_id, [])):
            try:
                await ws.send_text(json.dumps(data))
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(job_id, ws)

    @property
    def active_count(self) -> int:
        return sum(len(v) for v in self._connections.values())


manager = ConnectionManager()
