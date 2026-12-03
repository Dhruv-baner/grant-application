import logging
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
from .api.feedback import router as feedback_router
from .api.research import router as research_router
from .api.schemes import router as schemes_router
from .api.suggest import router as suggest_router
from .config import get_settings
from .db import database_ok, init_db

@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        init_db()      # creates the tables on first start
    except Exception:  # a missing or unreachable database must not take the whole app down: /health will say so
        logging.getLogger("startup").exception("Could not prepare the database at startup. It will be tried again on first use.")
    yield


app = FastAPI(title="Grant application assistant", version=__version__, lifespan=lifespan)

def cors_settings(settings) -> dict:
    """Which websites may call the API from a browser. On a laptop any local address works, so the UI still connects if
    port 3000 is busy. When hosted, only the addresses listed in FRONTEND_ORIGIN are allowed."""
    cfg = dict(allow_origins=list(settings.frontend_origins), allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["*"])
    if not settings.hosted:
        cfg["allow_origin_regex"] = r"^http://(localhost|127\.0\.0\.1)(:\d+)?$"
    return cfg


app.add_middleware(CORSMiddleware, **cors_settings(get_settings()))


app.include_router(calculate_router)
app.include_router(eligibility_router)
app.include_router(enquiries_router)
app.include_router(export_router)
app.include_router(ai_router)
app.include_router(evals_router)
app.include_router(research_router)
app.include_router(schemes_router)
app.include_router(feedback_router)
app.include_router(suggest_router)


@app.get("/health")
def health() -> dict:
    """Tells the UI what is running. Never includes the API key itself."""
    settings = get_settings()
    return {
        "status": "ok",
        "version": __version__,
        "database": "ok" if database_ok() else "unavailable",
        "ai_enabled": settings.ai_enabled,
        "demo_reset": settings.allow_demo_reset,
    }
