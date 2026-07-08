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
    name="app.tasks.email_task.send_email",
    queue="default",
    max_retries=3,
    soft_time_limit=300,
    time_limit=360,
)
def send_email(self, job_id: str, payload: dict) -> dict:
    logger.info("Sending email for job %s", job_id)
    try:
        time.sleep(0.05)

        simulate_failure = payload.get("simulate_failure", False)
        if simulate_failure:
            raise ConnectionError("SMTP connection refused (simulated)")

        to = payload.get("to", "user@example.com")
        subject = payload.get("subject", "Notification")

        return {
            "job_id": job_id,
            "delivered_to": to,
            "subject": subject,
            "message_id": f"<{job_id}@mail.example.com>",
        }

    except SoftTimeLimitExceeded:
        logger.error("Email job %s exceeded soft time limit", job_id)
        raise

    except Exception as exc:
        delay = (2 ** self.request.retries) + random.uniform(0, 1)
        logger.warning("Email job %s retry in %.1fs: %s", job_id, delay, exc)
        try:
            raise self.retry(exc=exc, countdown=delay)
        except MaxRetriesExceededError:
            logger.error("Email job %s → dead letter", job_id)
            raise
