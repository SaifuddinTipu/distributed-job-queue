from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.jobs import router as jobs_router
import app.core.database as _db
from app.websocket.routes import ws_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _db.Base.metadata.create_all(bind=_db.engine)
    yield


app = FastAPI(
    title="Distributed Job Queue API",
    description=(
        "Production-grade distributed task queue with priority lanes, "
        "exponential retry with jitter, dead-letter routing, and real-time "
        "WebSocket status streaming."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(jobs_router)
app.include_router(ws_router)


@app.get("/health", tags=["ops"])
def health():
    return {"status": "ok"}
