import logging
import random
import time

from celery.exceptions import MaxRetriesExceededError, SoftTimeLimitExceeded

from app.core.celery_app import celery_app
from app.tasks.base import BaseJobTask

logger = logging.getLogger(__name__)


@celery_app.task(
    bind=True,
    base=BaseJobTask,
    name="app.tasks.export_task.export_data",
    queue="low",
    max_retries=3,
    soft_time_limit=300,
    time_limit=360,
)
def export_data(self, job_id: str, payload: dict) -> dict:
    logger.info("Exporting data for job %s", job_id)
    try:
        time.sleep(0.2)

        simulate_failure = payload.get("simulate_failure", False)
        if simulate_failure:
            raise IOError("Disk write failed (simulated)")

        fmt = payload.get("format", "csv")
        rows = payload.get("rows", 1000)

        return {
            "job_id": job_id,
            "format": fmt,
            "rows_exported": rows,
            "file": f"export_{job_id}.{fmt}",
        }

    except SoftTimeLimitExceeded:
        logger.error("Export job %s exceeded soft time limit", job_id)
        raise

    except Exception as exc:
        delay = (2 ** self.request.retries) + random.uniform(0, 1)
        logger.warning("Export job %s retry in %.1fs: %s", job_id, delay, exc)
        try:
            raise self.retry(exc=exc, countdown=delay)
        except MaxRetriesExceededError:
            logger.error("Export job %s → dead letter", job_id)
            raise
