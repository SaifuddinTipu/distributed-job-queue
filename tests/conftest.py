import json
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient

import app.core.database as _db

SQLALCHEMY_TEST_URL = "sqlite:///./test.db"

test_engine = create_engine(SQLALCHEMY_TEST_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(scope="session", autouse=True)
def setup_tables():
    original = _db.engine
    _db.engine = test_engine
    _db.Base.metadata.create_all(bind=test_engine)
    yield
    _db.Base.metadata.drop_all(bind=test_engine)
    _db.engine = original


@pytest.fixture()
def db_session():
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture()
def client(db_session):
    from app.core.database import get_db
    from app.main import app

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def sample_job(db_session):
    from app.models.job import Job, JobStatus, JobType, JobPriority

    job = Job(
        job_type=JobType.IMAGE_PROCESS,
        status=JobStatus.PENDING,
        priority=JobPriority.HIGH,
        payload=json.dumps({"width": 1920, "height": 1080}),
        retry_count=0,
    )
    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)
    return job


@pytest.fixture()
def dead_job(db_session):
    from datetime import datetime, timezone
    from app.models.job import Job, JobStatus, JobType, JobPriority

    job = Job(
        job_type=JobType.EMAIL_SEND,
        status=JobStatus.DEAD,
        priority=JobPriority.DEFAULT,
        payload=json.dumps({"to": "dead@example.com"}),
        retry_count=3,
        error_message="Dead after max retries",
        completed_at=datetime.now(timezone.utc),
    )
    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)
    return job
