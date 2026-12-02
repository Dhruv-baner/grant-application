from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import __version__
from .api.ai import router as ai_router
from .api.calculate import router as calculate_router
from .api.eligibility import router as eligibility_router
from .api.enquiries import router as enquiries_router
from .api.evals import router as evals_router
from .api.export import router as export_router
from .api.research import router as research_router
from .api.schemes import router as schemes_router
from .config import get_settings
from .db import database_ok, init_db

@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()          # creates the tables on first start
    yield


app = FastAPI(title="Grant application assistant", version=__version__, lifespan=lifespan)

# The browser must be allowed to call the API from the frontend. Local addresses work on any port,
# so the UI still connects if port 3000 is busy or you open it as 127.0.0.1.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().frontend_origin],
    allow_origin_regex=r"^http://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["*"],
)


app.include_router(calculate_router)
app.include_router(eligibility_router)
app.include_router(enquiries_router)
app.include_router(export_router)
app.include_router(ai_router)
app.include_router(evals_router)
app.include_router(research_router)
app.include_router(schemes_router)


@app.get("/health")
def health() -> dict:
    """Tells the UI what is running. Never includes the API key itself."""
    settings = get_settings()
    return {
        "status": "ok",
        "version": __version__,
        "database": "ok" if database_ok() else "unavailable",
        "ai_enabled": settings.ai_enabled,
    }
