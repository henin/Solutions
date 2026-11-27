"""FastAPI entry point.  Run:  uvicorn app.main:app --reload   → API docs at /docs"""
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .db import Base, engine
from .routers import admin, appointments, feedback, patients, payments, public, treatments

logging.basicConfig(level=logging.INFO)
MOCKUPS = Path(__file__).resolve().parents[2] / "mockups"


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)  # use Alembic migrations in production
    sched = None
    if os.getenv("ENABLE_SCHEDULER") == "1":
        from .services.scheduler import start_background_scheduler
        sched = start_background_scheduler()
    yield
    if sched:
        sched.shutdown()


app = FastAPI(title="Dental & Derma Clinic API", version="0.1.0", lifespan=lifespan)
for r in (public, patients, appointments, treatments, payments, feedback, admin):
    app.include_router(r.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}


if MOCKUPS.exists():  # serve the mockup website at / for local preview
    app.mount("/", StaticFiles(directory=MOCKUPS, html=True), name="site")
