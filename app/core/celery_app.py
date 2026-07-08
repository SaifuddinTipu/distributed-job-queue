from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "job_queue",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.tasks.image_task", "app.tasks.email_task", "app.tasks.export_task"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_soft_time_limit=settings.TASK_SOFT_TIME_LIMIT,
    task_time_limit=settings.TASK_TIME_LIMIT,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_routes={
        "app.tasks.image_task.*": {"queue": "high"},
        "app.tasks.email_task.*": {"queue": "default"},
        "app.tasks.export_task.*": {"queue": "low"},
    },
    task_queues={
        "high": {"exchange": "high", "routing_key": "high"},
        "default": {"exchange": "default", "routing_key": "default"},
        "low": {"exchange": "low", "routing_key": "low"},
    },
    task_default_queue="default",
    # Dead letter queue via Redis key prefix for failed tasks
    task_annotations={
        "*": {
            "max_retries": settings.MAX_RETRIES,
            "default_retry_delay": 60,
        }
    },
)
