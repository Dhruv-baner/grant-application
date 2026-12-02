from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import __version__
from .api.calculate import router as calculate_router
from .api.eligibility import router as eligibility_router
from .api.enquiries import router as enquiries_router
from .config import get_settings
from .db import database_ok, init_db

@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()          # creates the tables on first start
    yield


app = FastAPI(title="Grant application assistant", version=__version__, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().frontend_origin],
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)


app.include_router(calculate_router)
app.include_router(eligibility_router)
app.include_router(enquiries_router)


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
