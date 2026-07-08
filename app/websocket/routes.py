import asyncio
import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.database import SessionLocal
from app.models.job import Job, JobStatus
from app.websocket.manager import manager

logger = logging.getLogger(__name__)
ws_router = APIRouter()

_TERMINAL = {JobStatus.SUCCESS, JobStatus.FAILED, JobStatus.DEAD}
_POLL_INTERVAL = 1.0  # seconds between DB polls


@ws_router.websocket("/ws/jobs/{job_id}")
async def job_status_ws(websocket: WebSocket, job_id: str):
    await manager.connect(job_id, websocket)
    try:
        while True:
            db = SessionLocal()
            try:
                job = db.query(Job).filter(Job.id == job_id).first()
                if not job:
                    await websocket.send_text(json.dumps({"error": "job not found"}))
                    break

                payload = {
                    "job_id": job.id,
                    "status": job.status.value,
                    "retry_count": job.retry_count,
                    "error_message": job.error_message,
                    "result": job.result,
                }
                await websocket.send_text(json.dumps(payload))

                if job.status in _TERMINAL:
                    break
            finally:
                db.close()

            await asyncio.sleep(_POLL_INTERVAL)
    except WebSocketDisconnect:
        logger.info("WS disconnected for job %s", job_id)
    finally:
        manager.disconnect(job_id, websocket)
