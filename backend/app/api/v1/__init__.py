from app.api.v1.scraper import router as scraper_router
from app.api.v1.targets import router as targets_router
from app.api.v1.events import router as events_router

__all__ = ["scraper_router", "targets_router", "events_router"]
