from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app import models  # noqa: F401  Registers tables before the database is created.
from app.database import initialize_database
from app.routes.courses import router as courses_router
from app.routes.live import router as live_router
from app.routes.schedule import router as schedule_router
from app.watcher import watcher


@asynccontextmanager
async def lifespan(app):
    initialize_database()
    watcher.start()
    yield
    watcher.stop()


app = FastAPI(title="UCR Scheduler", lifespan=lifespan)
for router in (courses_router, schedule_router, live_router):
    app.include_router(router, prefix="/api")


@app.exception_handler(RequestValidationError)
def readable_validation_error(request, exc):
    messages = []
    for error in exc.errors():
        text = error["msg"].removeprefix("Value error, ")
        field = next((str(p) for p in reversed(error["loc"]) if isinstance(p, str) and p not in {"body", "query"}), None)
        custom = error["type"] == "value_error"
        messages.append(text if custom or not field else f"{field}: {text}")
    return JSONResponse({"detail": " ".join(dict.fromkeys(messages))}, status_code=422)


@app.get("/api/health")
def health():
    return {"status": "ok", "storage": "local"}


# Production: the Python server serves the built frontend and API together.
frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if frontend_dist.is_dir():
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
