import uuid
from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import Column, DateTime, Integer, String, Text
from sqlalchemy import Enum as SAEnum

from app.core.database import Base


class JobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    DEAD = "dead"  # exhausted all retries → dead letter


class JobType(str, Enum):
    IMAGE_PROCESS = "image_process"
    EMAIL_SEND = "email_send"
    DATA_EXPORT = "data_export"


class JobPriority(str, Enum):
    HIGH = "high"
    DEFAULT = "default"
    LOW = "low"


class Job(Base):
    __tablename__ = "jobs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    job_type = Column(SAEnum(JobType), nullable=False)
    status = Column(SAEnum(JobStatus), nullable=False, default=JobStatus.PENDING)
    priority = Column(SAEnum(JobPriority), nullable=False, default=JobPriority.DEFAULT)
    payload = Column(Text, nullable=True)
    result = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    celery_task_id = Column(String(36), nullable=True, index=True)
    retry_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
    completed_at = Column(DateTime, nullable=True)
