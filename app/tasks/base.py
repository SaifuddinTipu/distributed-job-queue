import json
import logging
from datetime import datetime, timezone

from celery import Task
from celery.exceptions import MaxRetriesExceededError

from app.core.database import SessionLocal
from app.models.job import Job, JobStatus

logger = logging.getLogger(__name__)


class BaseJobTask(Task):
    abstract = True

    def on_success(self, retval, task_id, args, kwargs):
        self._update_job(task_id, JobStatus.SUCCESS, result=json.dumps(retval))

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        if isinstance(exc, MaxRetriesExceededError):
            self._update_job(
                task_id,
                JobStatus.DEAD,
                error_message=f"Dead after max retries: {str(exc)}",
            )
        else:
            self._update_job(task_id, JobStatus.FAILED, error_message=str(exc))

    def on_retry(self, exc, task_id, args, kwargs, einfo):
        db = SessionLocal()
        try:
            job = db.query(Job).filter(Job.celery_task_id == task_id).first()
            if job:
                job.retry_count += 1
                job.status = JobStatus.PENDING
                job.error_message = str(exc)
                db.commit()
        finally:
            db.close()

    def _update_job(self, task_id: str, status: JobStatus, **kwargs):
        db = SessionLocal()
        try:
            job = db.query(Job).filter(Job.celery_task_id == task_id).first()
            if not job:
                return
            job.status = status
            job.updated_at = datetime.now(timezone.utc)
            if status in (JobStatus.SUCCESS, JobStatus.FAILED, JobStatus.DEAD):
                job.completed_at = datetime.now(timezone.utc)
            for key, value in kwargs.items():
                setattr(job, key, value)
            db.commit()
            logger.info("Job %s → %s", job.id, status)
        finally:
            db.close()
