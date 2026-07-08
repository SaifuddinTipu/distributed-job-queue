"""Unit tests for the data export Celery task."""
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


class TestExportDataTask:
    def test_success_returns_export_metadata(self):
        from app.tasks.export_task import export_data

        self_ = _make_bound_self(export_data)
        result = export_data.run.__func__(self_, "job-export-1", {"format": "csv", "rows": 5000})

        assert result["format"] == "csv"
        assert result["rows_exported"] == 5000
        assert result["file"].endswith(".csv")

    def test_default_format_is_csv(self):
        from app.tasks.export_task import export_data

        self_ = _make_bound_self(export_data)
        result = export_data.run.__func__(self_, "job-export-2", {})

        assert result["format"] == "csv"
        assert result["rows_exported"] == 1000

    def test_json_format_supported(self):
        from app.tasks.export_task import export_data

        self_ = _make_bound_self(export_data)
        result = export_data.run.__func__(self_, "job-export-3", {"format": "json", "rows": 100})

        assert result["file"].endswith(".json")
        assert result["rows_exported"] == 100

    def test_simulated_failure_triggers_retry(self):
        from app.tasks.export_task import export_data

        self_ = _make_bound_self(export_data, retries=0)
        with pytest.raises(Retry):
            export_data.run.__func__(self_, "job-export-fail", {"simulate_failure": True})

        self_.retry.assert_called_once()

    def test_exhausted_retries_raises_max_retries_exceeded(self):
        from app.tasks.export_task import export_data

        self_ = _make_bound_self(export_data, retries=3, max_retries=3)
        with pytest.raises(MaxRetriesExceededError):
            export_data.run.__func__(self_, "job-export-dead", {"simulate_failure": True})

    def test_file_name_contains_job_id(self):
        from app.tasks.export_task import export_data

        self_ = _make_bound_self(export_data)
        result = export_data.run.__func__(self_, "myjobid-999", {"format": "csv"})
        assert "myjobid-999" in result["file"]
