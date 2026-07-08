"""Unit tests for the email sending Celery task."""
import pytest
from unittest.mock import MagicMock
from celery.exceptions import MaxRetriesExceededError, Retry

from app.core.celery_app import celery_app


@pytest.fixture(autouse=True)
def eager_celery():
    celery_app.conf.update(task_always_eager=True, task_eager_propagates=True)
    yield
    celery_app.conf.update(task_always_eager=False, task_eager_propagates=False)


def _make_bound_self(task_fn, retries=0, max_retries=3):
    mock_self = MagicMock(spec=task_fn)
    mock_self.request = MagicMock()
    mock_self.request.retries = retries
    mock_self.max_retries = max_retries

    def _retry_side_effect(exc, countdown):
        if retries >= max_retries:
            raise MaxRetriesExceededError()
        raise Retry(exc=exc, when=countdown)

    mock_self.retry.side_effect = _retry_side_effect
    return mock_self


class TestSendEmailTask:
    def test_success_delivers_email(self):
        from app.tasks.email_task import send_email

        self_ = _make_bound_self(send_email)
        result = send_email.run.__func__(self_, "job-email-1", {"to": "alice@example.com", "subject": "Hello"})

        assert result["delivered_to"] == "alice@example.com"
        assert result["subject"] == "Hello"
        assert "message_id" in result

    def test_defaults_applied_when_payload_empty(self):
        from app.tasks.email_task import send_email

        self_ = _make_bound_self(send_email)
        result = send_email.run.__func__(self_, "job-email-2", {})

        assert result["delivered_to"] == "user@example.com"
        assert result["subject"] == "Notification"

    def test_simulated_failure_retries(self):
        from app.tasks.email_task import send_email

        self_ = _make_bound_self(send_email, retries=0)
        with pytest.raises(Retry):
            send_email.run.__func__(self_, "job-email-fail", {"simulate_failure": True})

        self_.retry.assert_called_once()

    def test_exhausted_retries_dead_letters(self):
        from app.tasks.email_task import send_email

        self_ = _make_bound_self(send_email, retries=3, max_retries=3)
        with pytest.raises(MaxRetriesExceededError):
            send_email.run.__func__(self_, "job-email-dead", {"simulate_failure": True})

    def test_message_id_contains_job_id(self):
        from app.tasks.email_task import send_email

        self_ = _make_bound_self(send_email)
        result = send_email.run.__func__(self_, "unique-job-xyz", {"to": "a@b.com"})
        assert "unique-job-xyz" in result["message_id"]
