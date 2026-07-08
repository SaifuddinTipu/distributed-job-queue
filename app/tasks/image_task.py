import logging
import random
import time

from celery.exceptions import MaxRetriesExceededError, SoftTimeLimitExceeded

from app.core.celery_app import celery_app
from app.tasks.base import BaseJobTask

logger = logging.getLogger(__name__)

RETRY_BACKOFF_BASE = 2  # exponential: 2^retry seconds with jitter


@celery_app.task(
    bind=True,
    base=BaseJobTask,
    name="app.tasks.image_task.process_image",
    queue="high",
    max_retries=3,
    soft_time_limit=300,
    time_limit=360,
)
def process_image(self, job_id: str, payload: dict) -> dict:
    logger.info("Processing image job %s payload=%s", job_id, payload)
    try:
        time.sleep(0.1)  # simulate I/O

        simulate_failure = payload.get("simulate_failure", False)
        if simulate_failure:
            raise ValueError("Simulated image processing failure")

        width = payload.get("width", 800)
        height = payload.get("height", 600)
        fmt = payload.get("format", "jpeg")

        return {
            "job_id": job_id,
            "output": f"processed_{width}x{height}.{fmt}",
            "size_bytes": width * height * 3,
        }

    except SoftTimeLimitExceeded:
        logger.error("Image job %s exceeded soft time limit", job_id)
        raise

    except Exception as exc:
        delay = (RETRY_BACKOFF_BASE ** self.request.retries) + random.uniform(0, 1)
        logger.warning(
            "Image job %s failed (attempt %d), retrying in %.1fs: %s",
            job_id,
            self.request.retries + 1,
            delay,
            exc,
        )
        try:
            raise self.retry(exc=exc, countdown=delay)
        except MaxRetriesExceededError:
            logger.error("Image job %s exhausted retries → dead letter", job_id)
            raise
