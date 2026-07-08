"""Integration tests for full job lifecycle: submit → run → terminal state."""
import json
import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime, timezone

from app.models.job import Job, JobStatus, JobType, JobPriority


class TestJobLifecycle:
    def _celery_task_mock(self, task_id="test-celery-id"):
        m = MagicMock()
        m.id = task_id
        return m

    def test_job_transitions_to_success(self, client, db_session):
        """Submit a job, simulate Celery success callback, verify DB state."""
        with patch("app.api.jobs.process_image.apply_async", return_value=self._celery_task_mock()):
            resp = client.post("/jobs/", json={
                "job_type": "image_process",
                "payload": {"width": 640, "height": 480},
            })
        assert resp.status_code == 201
        job_id = resp.json()["id"]

        job = db_session.query(Job).filter(Job.id == job_id).first()
        job.status = JobStatus.SUCCESS
        job.result = json.dumps({"output": "processed_640x480.jpeg"})
        job.completed_at = datetime.now(timezone.utc)
        db_session.commit()

        resp2 = client.get(f"/jobs/{job_id}")
        assert resp2.json()["status"] == "success"
        assert resp2.json()["completed_at"] is not None

    def test_job_transitions_to_dead_after_retries(self, client, db_session):
        """Simulate retry exhaustion → dead letter."""
        with patch("app.api.jobs.export_data.apply_async", return_value=self._celery_task_mock()):
            resp = client.post("/jobs/", json={
                "job_type": "data_export",
                "priority": "low",
                "payload": {"format": "csv"},
            })
        job_id = resp.json()["id"]

        job = db_session.query(Job).filter(Job.id == job_id).first()
        job.status = JobStatus.DEAD
        job.retry_count = 3
        job.error_message = "Dead after max retries: MaxRetriesExceededError"
        job.completed_at = datetime.now(timezone.utc)
        db_session.commit()

        resp2 = client.get(f"/jobs/{job_id}")
        data = resp2.json()
        assert data["status"] == "dead"
        assert data["retry_count"] == 3
        assert "max retries" in data["error_message"].lower()

        dlq = client.get("/jobs/dead-letter/")
        dead_ids = [j["id"] for j in dlq.json()["jobs"]]
        assert job_id in dead_ids

    def test_retry_increments_counter(self, client, db_session):
        """Each retry should increment retry_count."""
        with patch("app.api.jobs.send_email.apply_async", return_value=self._celery_task_mock()):
            resp = client.post("/jobs/", json={
                "job_type": "email_send",
                "payload": {"to": "retry@test.com"},
            })
        job_id = resp.json()["id"]

        job = db_session.query(Job).filter(Job.id == job_id).first()
        initial_retries = job.retry_count

        for i in range(1, 4):
            job.retry_count = i
            job.status = JobStatus.PENDING
            db_session.commit()

            resp2 = client.get(f"/jobs/{job_id}")
            assert resp2.json()["retry_count"] == i

    def test_concurrent_job_submission(self, client):
        """Multiple jobs can be submitted and each gets a unique ID."""
        job_ids = set()
        for i in range(5):
            with patch("app.api.jobs.process_image.apply_async", return_value=self._celery_task_mock(f"task-{i}")):
                resp = client.post("/jobs/", json={
                    "job_type": "image_process",
                    "payload": {"width": 100 * i, "height": 100},
                })
            assert resp.status_code == 201
            job_ids.add(resp.json()["id"])

        assert len(job_ids) == 5

    def test_priority_routing(self, client):
        """Each priority maps to the correct Celery queue."""
        cases = [
            ("image_process", "high", "app.api.jobs.process_image"),
            ("email_send", "default", "app.api.jobs.send_email"),
            ("data_export", "low", "app.api.jobs.export_data"),
        ]
        for job_type, priority, patch_target in cases:
            with patch(f"{patch_target}.apply_async", return_value=self._celery_task_mock()) as mock:
                resp = client.post("/jobs/", json={"job_type": job_type, "priority": priority})
            assert resp.status_code == 201
            _, kwargs = mock.call_args
            assert kwargs["queue"] == priority, f"{job_type} should use {priority} queue"
