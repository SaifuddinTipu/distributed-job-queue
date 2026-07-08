"""Integration tests for the Jobs REST API."""
import json
import pytest
from unittest.mock import MagicMock, patch

from app.models.job import JobStatus, JobType, JobPriority


class TestHealthEndpoint:
    def test_health_returns_ok(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}


class TestCreateJob:
    def _mock_celery_task(self):
        mock_result = MagicMock()
        mock_result.id = "celery-task-uuid-1234"
        return mock_result

    def test_create_image_job_returns_201(self, client):
        with patch("app.api.jobs.process_image.apply_async", return_value=self._mock_celery_task()):
            resp = client.post("/jobs/", json={
                "job_type": "image_process",
                "priority": "high",
                "payload": {"width": 1920, "height": 1080},
            })

        assert resp.status_code == 201
        data = resp.json()
        assert data["job_type"] == "image_process"
        assert data["priority"] == "high"
        assert data["status"] == "running"
        assert data["celery_task_id"] == "celery-task-uuid-1234"

    def test_create_email_job_dispatched_to_correct_queue(self, client):
        with patch("app.api.jobs.send_email.apply_async", return_value=self._mock_celery_task()) as mock_dispatch:
            resp = client.post("/jobs/", json={
                "job_type": "email_send",
                "priority": "default",
                "payload": {"to": "user@test.com", "subject": "Test"},
            })

        assert resp.status_code == 201
        mock_dispatch.assert_called_once()
        _, kwargs = mock_dispatch.call_args
        assert kwargs["queue"] == "default"

    def test_create_export_job_low_priority_queue(self, client):
        with patch("app.api.jobs.export_data.apply_async", return_value=self._mock_celery_task()) as mock_dispatch:
            resp = client.post("/jobs/", json={
                "job_type": "data_export",
                "priority": "low",
                "payload": {"format": "csv", "rows": 5000},
            })

        assert resp.status_code == 201
        _, kwargs = mock_dispatch.call_args
        assert kwargs["queue"] == "low"

    def test_create_job_with_default_priority(self, client):
        with patch("app.api.jobs.send_email.apply_async", return_value=self._mock_celery_task()):
            resp = client.post("/jobs/", json={"job_type": "email_send"})

        assert resp.status_code == 201
        assert resp.json()["priority"] == "default"

    def test_invalid_job_type_returns_422(self, client):
        resp = client.post("/jobs/", json={"job_type": "nonexistent_type"})
        assert resp.status_code == 422


class TestGetJob:
    def test_get_existing_job(self, client, sample_job):
        resp = client.get(f"/jobs/{sample_job.id}")
        assert resp.status_code == 200
        assert resp.json()["id"] == sample_job.id

    def test_get_nonexistent_job_returns_404(self, client):
        resp = client.get("/jobs/00000000-0000-0000-0000-000000000000")
        assert resp.status_code == 404

    def test_get_job_includes_payload(self, client, sample_job):
        resp = client.get(f"/jobs/{sample_job.id}")
        payload = json.loads(resp.json()["payload"])
        assert payload["width"] == 1920


class TestListJobs:
    def test_list_returns_all_jobs(self, client, sample_job, dead_job):
        resp = client.get("/jobs/")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 2

    def test_filter_by_status(self, client, dead_job):
        resp = client.get("/jobs/?status=dead")
        assert resp.status_code == 200
        jobs = resp.json()["jobs"]
        assert all(j["status"] == "dead" for j in jobs)

    def test_filter_by_job_type(self, client, sample_job):
        resp = client.get("/jobs/?job_type=image_process")
        assert resp.status_code == 200
        jobs = resp.json()["jobs"]
        assert all(j["job_type"] == "image_process" for j in jobs)

    def test_filter_by_priority(self, client, sample_job):
        resp = client.get("/jobs/?priority=high")
        assert resp.status_code == 200
        jobs = resp.json()["jobs"]
        assert all(j["priority"] == "high" for j in jobs)

    def test_pagination_limit(self, client, sample_job, dead_job):
        resp = client.get("/jobs/?limit=1")
        assert resp.status_code == 200
        assert len(resp.json()["jobs"]) == 1

    def test_pagination_offset(self, client, sample_job, dead_job):
        resp_all = client.get("/jobs/?limit=100")
        total = resp_all.json()["total"]

        resp_offset = client.get(f"/jobs/?limit=100&offset={total}")
        assert len(resp_offset.json()["jobs"]) == 0


class TestCancelJob:
    def test_cancel_pending_job(self, client, db_session):
        from app.models.job import Job

        job = Job(job_type=JobType.IMAGE_PROCESS, status=JobStatus.PENDING, priority=JobPriority.HIGH)
        db_session.add(job)
        db_session.commit()
        db_session.refresh(job)

        with patch("app.core.celery_app.celery_app") as mock_celery:
            resp = client.delete(f"/jobs/{job.id}")

        assert resp.status_code == 204
        db_session.refresh(job)
        assert job.status == JobStatus.FAILED
        assert "Cancelled" in job.error_message

    def test_cancel_completed_job_returns_409(self, client, db_session):
        from app.models.job import Job

        job = Job(job_type=JobType.EMAIL_SEND, status=JobStatus.SUCCESS, priority=JobPriority.DEFAULT)
        db_session.add(job)
        db_session.commit()
        db_session.refresh(job)

        resp = client.delete(f"/jobs/{job.id}")
        assert resp.status_code == 409

    def test_cancel_nonexistent_returns_404(self, client):
        resp = client.delete("/jobs/00000000-0000-0000-0000-000000000000")
        assert resp.status_code == 404


class TestDeadLetterQueue:
    def test_dead_letter_endpoint_returns_dead_jobs(self, client, dead_job):
        resp = client.get("/jobs/dead-letter/")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 1
        assert all(j["status"] == "dead" for j in data["jobs"])

    def test_dead_letter_respects_pagination(self, client, dead_job):
        resp = client.get("/jobs/dead-letter/?limit=1")
        assert resp.status_code == 200
        assert len(resp.json()["jobs"]) == 1
