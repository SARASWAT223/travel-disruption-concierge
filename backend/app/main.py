from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.config import settings
from app.demo.seed import seed_demo_data
from app.models import SessionLocal, init_db
from app.services.events import event_bus
from app.services.monitor import monitor

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        seed_demo_data(db)
    finally:
        db.close()
    await monitor.start()
    logger.info("%s ready", settings.app_name)
    yield
    await monitor.stop()


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins + ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router, prefix="/api")


@app.websocket("/ws/member/{member_id}")
async def member_ws(websocket: WebSocket, member_id: str):
    await websocket.accept()
    queue = event_bus.subscribe(member_id)
    try:
        # Replay recent events so late joiners catch up
        for event in event_bus.recent(member_id):
            await websocket.send_json(event)
        while True:
            # Wait for bus events; also accept client pings
            get_task = asyncio.create_task(queue.get())
            recv_task = asyncio.create_task(websocket.receive_text())
            done, pending = await asyncio.wait(
                {get_task, recv_task}, return_when=asyncio.FIRST_COMPLETED
            )
            for task in pending:
                task.cancel()
            if get_task in done:
                event = get_task.result()
                await websocket.send_json(event)
            if recv_task in done:
                try:
                    recv_task.result()
                except WebSocketDisconnect:
                    break
    except WebSocketDisconnect:
        pass
    finally:
        event_bus.unsubscribe(member_id, queue)
