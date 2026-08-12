from __future__ import annotations

import asyncio
import json
from collections import defaultdict
from datetime import datetime
from typing import Any


class EventBus:
    """In-process pub/sub for WebSocket fan-out."""

    def __init__(self) -> None:
        self._queues: dict[str, list[asyncio.Queue]] = defaultdict(list)
        self._history: dict[str, list[dict]] = defaultdict(list)

    def subscribe(self, member_id: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self._queues[member_id].append(q)
        return q

    def unsubscribe(self, member_id: str, q: asyncio.Queue) -> None:
        if member_id in self._queues and q in self._queues[member_id]:
            self._queues[member_id].remove(q)

    async def publish(self, member_id: str, event_type: str, payload: dict[str, Any] | None = None) -> dict:
        event = {
            "type": event_type,
            "payload": payload or {},
            "ts": datetime.utcnow().isoformat() + "Z",
        }
        self._history[member_id].append(event)
        for q in list(self._queues.get(member_id, [])):
            await q.put(event)
        return event

    def recent(self, member_id: str, limit: int = 50) -> list[dict]:
        return self._history.get(member_id, [])[-limit:]


event_bus = EventBus()


def dumps(obj: Any) -> str:
    return json.dumps(obj, default=str)
