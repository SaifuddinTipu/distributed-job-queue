# Distributed Job Queue

A production-grade distributed task queue built with **FastAPI**, **Celery**, and **Redis**. Demonstrates senior-level distributed systems design: priority lane routing, exponential backoff with jitter, dead-letter queuing, and real-time WebSocket status streaming.

## Architecture

```
┌──────────────┐     HTTP/WS      ┌─────────────────────────────────────┐
│   Client     │ ◄──────────────► │          FastAPI (port 8000)         │
└──────────────┘                  └──────────────┬──────────────────────┘
                                                 │ dispatch
                                    ┌────────────▼────────────┐
                                    │    Redis (broker)        │
                                    │  queues: high/default/low│
                                    └────────────┬────────────┘
                              ┌──────────────────┼──────────────────┐
                              ▼                  ▼                  ▼
                      ┌──────────────┐  ┌──────────────┐  ┌──────────────┐
                      │ Worker HIGH  │  │ Worker DEFAULT│  │ Worker LOW   │
                      │ concurrency=4│  │ concurrency=2 │  │ concurrency=1│
                      └──────┬───────┘  └──────┬───────┘  └──────┬───────┘
                             └─────────────────┼──────────────────┘
                                               ▼
                                      ┌────────────────┐
                                      │   PostgreSQL    │
                                      │  (job records)  │
                                      └────────────────┘
```

## Features

- **Three priority queues** — `high` (image processing), `default` (email), `low` (data export); each with dedicated worker concurrency
- **Exponential backoff with jitter** — `2^attempt + random(0,1)` seconds between retries
- **Dead-letter routing** — jobs exhausting all 3 retries transition to `dead` status and surface via `/jobs/dead-letter/`
- **Real-time WebSocket** — clients subscribe to `ws://host/ws/jobs/{id}` and receive live status updates until terminal state
- **Flower dashboard** — Celery monitoring UI on port 5555
- **Task callbacks** — `on_success`, `on_failure`, `on_retry` hooks update PostgreSQL automatically
- **Job cancellation** — revoke a queued/running task via `DELETE /jobs/{id}`

## Tech Stack

| Layer | Technology |
|---|---|
| API | FastAPI 0.111, Uvicorn |
| Task queue | Celery 5.4, Redis 7 |
| Database | PostgreSQL 16, SQLAlchemy 2 |
| Monitoring | Flower 2.0 |
| Containers | Docker, Docker Compose |
| Testing | Pytest 8, pytest-asyncio, pytest-cov |

## Quick Start

```bash
# 1. Clone and configure
git clone https://github.com/SaifuddinTipu/distributed-job-queue.git
cd distributed-job-queue
cp .env.example .env

# 2. Start the full stack
docker compose up --build

# API:    http://localhost:8000/docs
# Flower: http://localhost:5555
```

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/jobs/` | Submit a new job |
| `GET` | `/jobs/` | List jobs (filter by status/type/priority) |
| `GET` | `/jobs/{id}` | Get job details |
| `DELETE` | `/jobs/{id}` | Cancel a pending/running job |
| `GET` | `/jobs/dead-letter/` | List dead-lettered jobs |
| `WS` | `/ws/jobs/{id}` | Real-time status stream |
| `GET` | `/health` | Health check |

### Submit a job

```bash
# High-priority image processing job
curl -X POST http://localhost:8000/jobs/ \
  -H "Content-Type: application/json" \
  -d '{"job_type": "image_process", "priority": "high", "payload": {"width": 1920, "height": 1080, "format": "webp"}}'

# Email job
curl -X POST http://localhost:8000/jobs/ \
  -H "Content-Type: application/json" \
  -d '{"job_type": "email_send", "priority": "default", "payload": {"to": "user@example.com", "subject": "Hello"}}'

# Low-priority CSV export
curl -X POST http://localhost:8000/jobs/ \
  -H "Content-Type: application/json" \
  -d '{"job_type": "data_export", "priority": "low", "payload": {"format": "csv", "rows": 50000}}'
```

### Watch a job in real time

```javascript
const ws = new WebSocket("ws://localhost:8000/ws/jobs/<job-id>");
ws.onmessage = (e) => console.log(JSON.parse(e.data));
// { job_id, status, retry_count, error_message, result }
```

## Job States

```
PENDING → RUNNING → SUCCESS
                  ↘ FAILED (retrying) → PENDING → ... → DEAD (max retries exhausted)
```

| Status | Meaning |
|---|---|
| `pending` | Queued, not yet picked up |
| `running` | Worker is processing |
| `success` | Completed successfully |
| `failed` | Failed, will retry |
| `dead` | Exhausted all retries → dead letter |

## Running Tests

```bash
pip install -r requirements-dev.txt
pytest tests/ -v --cov=app --cov-report=term-missing
```

**47 tests** covering:
- Unit: task retry logic, exponential backoff growth, dead-letter escalation, WebSocket manager
- Integration: full API lifecycle, priority queue routing, DLQ endpoint, job cancellation, pagination

## Project Structure

```
├── app/
│   ├── api/jobs.py          # REST endpoints
│   ├── core/
│   │   ├── celery_app.py    # Celery config + queue routing
│   │   ├── config.py        # Pydantic settings
│   │   └── database.py      # SQLAlchemy engine + session
│   ├── models/job.py        # Job ORM model + enums
│   ├── schemas/job.py       # Pydantic request/response schemas
│   ├── tasks/
│   │   ├── base.py          # BaseJobTask with DB callbacks
│   │   ├── image_task.py    # Image processing (high queue)
│   │   ├── email_task.py    # Email sending (default queue)
│   │   └── export_task.py   # Data export (low queue)
│   └── websocket/
│       ├── manager.py       # WebSocket connection manager
│       └── routes.py        # WS endpoint with DB polling
├── tests/
│   ├── unit/                # Task logic + WS manager tests
│   └── integration/         # API + lifecycle tests
└── docker-compose.yml       # Full stack: API, 3 workers, Flower, Redis, Postgres
```
