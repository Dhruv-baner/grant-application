"""A host with a read-only disk and no database connected must not crash on startup. It must say what is wrong."""
import pathlib
from unittest import mock

from fastapi.testclient import TestClient

import app.db as db
from app.main import app


def read_only(self, *a, **k):
    raise OSError(30, "Read-only file system")


def test_the_app_starts_and_reports_the_missing_database(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(db, "_ready", set())
    db._engine_for.cache_clear()
    with mock.patch.object(pathlib.Path, "mkdir", read_only):
        with TestClient(app, raise_server_exceptions=False) as client:      # runs the startup code
            r = client.get("/health")
    assert r.status_code == 200 and r.json()["database"] == "unavailable"
    db._engine_for.cache_clear()


def test_the_startup_code_swallows_a_failing_database(monkeypatch):
    monkeypatch.setattr("app.main.init_db", lambda: (_ for _ in ()).throw(RuntimeError("no database")))
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
