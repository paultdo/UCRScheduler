from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from app.database import Base, engine
from app import models
from app.routes.schedule import router as schedule_router

@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    yield

app = FastAPI(lifespan=lifespan)
app.include_router(schedule_router, prefix="/api")

@app.get("/api/health")
def health():
    return {"status": "ok", "storage": "local"}

# Production: the Python server serves the built frontend and API together.
frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if frontend_dist.is_dir():
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
