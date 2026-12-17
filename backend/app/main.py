import logging
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.api.v1.scraper import router as scraper_router
from app.api.v1.targets import router as targets_router
from app.api.v1.events import router as events_router
from app.api.v1.forms import router as forms_router
from app.api.v1.profiles import router as profiles_router
from app.api.v1.sessions import router as sessions_router
from app.state.database import init_db
from app.core.scheduler import target_scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("flowpilot")

# Frontend Directory resolution
FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing FlowPilot database and storage...")
    await init_db()
    logger.info("Starting background target scheduler...")
    await target_scheduler.init_active_targets()
    logger.info(f"Frontend static directory: {FRONTEND_DIR} (exists: {FRONTEND_DIR.exists()})")
    yield
    logger.info("Shutting down background scheduler...")
    target_scheduler.shutdown()

app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    description="FlowPilot Autonomous Web Observer & Scrapling Scraper Gateway",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# Enable CORS for external frontends (Vercel, Chrome Extension, etc.)
_cors_origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()] or ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials="*" not in _cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API v1 routers
app.include_router(scraper_router, prefix=settings.API_V1_STR)
app.include_router(targets_router, prefix=settings.API_V1_STR)
app.include_router(events_router, prefix=settings.API_V1_STR)
app.include_router(forms_router, prefix=settings.API_V1_STR)
app.include_router(profiles_router, prefix=settings.API_V1_STR)
app.include_router(sessions_router, prefix=settings.API_V1_STR)

@app.get(f"{settings.API_V1_STR}/screenshots/{{filename:path}}")
async def get_screenshot(filename: str):
    file_path = settings.SCREENSHOT_STORAGE_PATH / filename
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Screenshot not found.")
    return FileResponse(file_path, media_type="image/png")

@app.get("/")
async def serve_index():
    index_file = FRONTEND_DIR / "index.html"
    if index_file.is_file():
        return FileResponse(index_file)
    return {"message": "FlowPilot Backend API is running. Access /docs for Swagger UI."}

# Mount static files and helpers if frontend directory exists
if FRONTEND_DIR.exists():
    static_dir = FRONTEND_DIR / "static"
    if static_dir.exists():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    @app.get("/flowpilot-fill.js")
    async def serve_widget_script():
        widget_file = FRONTEND_DIR / "static" / "flowpilot-fill.js"
        if widget_file.is_file():
            return FileResponse(widget_file, media_type="application/javascript")
        raise HTTPException(status_code=404, detail="Widget script not found.")

    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host=settings.HOST, port=settings.PORT, reload=True)
