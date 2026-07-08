import json
import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.job import Job, JobPriority, JobStatus, JobType
from app.schemas.job import JobCreate, JobListResponse, JobResponse
from app.tasks.email_task import send_email
from app.tasks.export_task import export_data
from app.tasks.image_task import process_image

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/jobs", tags=["jobs"])

_TASK_MAP = {
    JobType.IMAGE_PROCESS: process_image,
    JobType.EMAIL_SEND: send_email,
    JobType.DATA_EXPORT: export_data,
}


@router.post("/", response_model=JobResponse, status_code=201)
def create_job(body: JobCreate, db: Session = Depends(get_db)):
    job = Job(
        job_type=body.job_type,
        priority=body.priority,
        payload=json.dumps(body.payload or {}),
        status=JobStatus.PENDING,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    task_fn = _TASK_MAP[body.job_type]
    celery_task = task_fn.apply_async(
        args=[job.id, body.payload or {}],
        queue=body.priority.value,
    )

    job.celery_task_id = celery_task.id
    job.status = JobStatus.RUNNING
    job.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(job)

    logger.info("Dispatched job %s → celery task %s", job.id, celery_task.id)
    return job


@router.get("/", response_model=JobListResponse)
def list_jobs(
    status: Optional[JobStatus] = Query(None),
    job_type: Optional[JobType] = Query(None),
    priority: Optional[JobPriority] = Query(None),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    q = db.query(Job)
    if status:
        q = q.filter(Job.status == status)
    if job_type:
        q = q.filter(Job.job_type == job_type)
    if priority:
        q = q.filter(Job.priority == priority)

    total = q.count()
    jobs = q.order_by(Job.created_at.desc()).offset(offset).limit(limit).all()
    return JobListResponse(total=total, jobs=jobs)


@router.get("/{job_id}", response_model=JobResponse)
def get_job(job_id: str, db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.delete("/{job_id}", status_code=204)
def cancel_job(job_id: str, db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status not in (JobStatus.PENDING, JobStatus.RUNNING):
        raise HTTPException(status_code=409, detail="Job already finished")

    from app.core.celery_app import celery_app as _celery

    if job.celery_task_id:
        _celery.control.revoke(job.celery_task_id, terminate=True)

    job.status = JobStatus.FAILED
    job.error_message = "Cancelled by user"
    job.completed_at = datetime.now(timezone.utc)
    db.commit()


@router.get("/dead-letter/", response_model=JobListResponse)
def dead_letter_queue(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    q = db.query(Job).filter(Job.status == JobStatus.DEAD)
    total = q.count()
    jobs = q.order_by(Job.completed_at.desc()).offset(offset).limit(limit).all()
    return JobListResponse(total=total, jobs=jobs)
