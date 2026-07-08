"""Unit tests for the image processing Celery task."""
import pytest
from unittest.mock import MagicMock, patch
from celery.exceptions import MaxRetriesExceededError, Retry

from app.core.celery_app import celery_app


@pytest.fixture(autouse=True)
def eager_celery(monkeypatch):
    """Run Celery tasks synchronously and suppress result backend."""
    celery_app.conf.update(task_always_eager=True, task_eager_propagates=True)
    yield
    celery_app.conf.update(task_always_eager=False, task_eager_propagates=False)


def _make_bound_self(task_fn, retries=0, max_retries=3):
    """Construct a mock `self` matching what Celery injects into a bound task."""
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


class TestProcessImageTask:
    def test_success_returns_expected_keys(self):
        from app.tasks.image_task import process_image

        self_ = _make_bound_self(process_image)
        result = process_image.run.__func__(self_, "job-123", {"width": 1920, "height": 1080, "format": "png"})

        assert result["job_id"] == "job-123"
        assert result["output"] == "processed_1920x1080.png"
        assert result["size_bytes"] == 1920 * 1080 * 3

    def test_default_dimensions_used_when_missing(self):
        from app.tasks.image_task import process_image

        self_ = _make_bound_self(process_image)
        result = process_image.run.__func__(self_, "job-456", {})

        assert "800x600" in result["output"]

    def test_simulated_failure_triggers_retry(self):
        from app.tasks.image_task import process_image

        self_ = _make_bound_self(process_image, retries=0)
        with pytest.raises(Retry):
            process_image.run.__func__(self_, "job-fail", {"simulate_failure": True})

        self_.retry.assert_called_once()

    def test_max_retries_raises_max_retries_exceeded(self):
        from app.tasks.image_task import process_image

        self_ = _make_bound_self(process_image, retries=3, max_retries=3)
        with pytest.raises(MaxRetriesExceededError):
            process_image.run.__func__(self_, "job-dead", {"simulate_failure": True})

    def test_retry_backoff_grows_with_attempt(self):
        from app.tasks.image_task import process_image

        countdowns = []
        for attempt in range(3):
            self_ = _make_bound_self(process_image, retries=attempt)

            def capture_retry(exc, countdown, _self=self_, _attempt=attempt):
                countdowns.append(countdown)
                raise Retry(exc=exc, when=countdown)

            self_.retry.side_effect = capture_retry

            with patch("random.uniform", return_value=0.0):
                try:
                    process_image.run.__func__(self_, f"job-{attempt}", {"simulate_failure": True})
                except (Retry, MaxRetriesExceededError):
                    pass

        assert len(countdowns) == 3
        assert countdowns[0] < countdowns[1] < countdowns[2], "Backoff should grow"
