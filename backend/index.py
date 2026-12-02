"""The entry point a host such as Vercel looks for. It only exposes the FastAPI app, which lives in app/main.py."""
from app.main import app  # noqa: F401
