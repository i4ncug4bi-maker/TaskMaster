"""Optional real PostgreSQL integration smoke test.

TASKMASTER_TEST_POSTGRES_URL must refer to a disposable, empty test database.
The test creates and removes only its own synthetic records.
"""
import os
from pathlib import Path
import secrets
import subprocess
import sys

import pytest


@pytest.mark.skipif(not os.getenv("TASKMASTER_TEST_POSTGRES_URL"), reason="Requires a dedicated PostgreSQL test database")
def test_postgres_production_lifecycle():
    env = os.environ.copy()
    env.update(SECRET_KEY=secrets.token_urlsafe(48),
               DATABASE_URL=os.environ["TASKMASTER_TEST_POSTGRES_URL"], APP_ENV="production")
    code = """
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app
from app.database import engine, SessionLocal
from app.models import User
import secrets
suffix = secrets.token_hex(8)
emails = [f"test-a-{suffix}@example.com", f"test-b-{suffix}@example.com"]
password = secrets.token_urlsafe(24)
assert engine.dialect.name == "postgresql"
try:
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        headers = []
        for email in emails:
            assert client.post("/auth/register", json={"email":email,"password":password}).status_code == 201
            token = client.post("/auth/login", data={"username":email,"password":password})
            assert token.status_code == 200
            headers.append({"Authorization": "Bearer " + token.json()["access_token"]})
        a, b = headers
        result = client.post("/tasks/", headers=a, json={"title":"Verify PostgreSQL","due_date":"2026-12-31","priority":"High"})
        assert result.status_code == 201
        path = "/tasks/" + str(result.json()["id"])
        assert client.get(path, headers=b).status_code == 404
        assert client.get("/tasks/?sort=priority", headers=a).json()[0]["title"] == "Verify PostgreSQL"
        assert client.patch(path, headers=a, json={"done":True}).json()["done"]
    with TestClient(app) as client:
        assert client.get(path, headers=a).json()["done"]
        assert client.delete(path, headers=a).status_code == 204
finally:
    with SessionLocal() as db:
        for user in db.scalars(select(User).where(User.email.in_(emails))):
            db.delete(user)
        db.commit()
"""
    subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[1], env=env, check=True)
