from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel

from app.models.job import JobPriority, JobStatus, JobType


class JobCreate(BaseModel):
    job_type: JobType
    priority: JobPriority = JobPriority.DEFAULT
    payload: Optional[dict[str, Any]] = None


class JobResponse(BaseModel):
    id: str
    job_type: JobType
    status: JobStatus
    priority: JobPriority
    payload: Optional[str]
    result: Optional[str]
    error_message: Optional[str]
    celery_task_id: Optional[str]
    retry_count: int
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime]

    model_config = {"from_attributes": True}


class JobListResponse(BaseModel):
    total: int
    jobs: list[JobResponse]
