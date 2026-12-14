import os
import secrets
import tempfile

import pytest

# Always isolate the test suite from the user's database and .env file.
temp = tempfile.TemporaryDirectory(prefix="taskmaster-tests-")
os.environ["SECRET_KEY"] = secrets.token_urlsafe(48)
os.environ["DATABASE_URL"] = "sqlite:///" + temp.name + "/tests.db"
os.environ["APP_ENV"] = "development"

from fastapi.testclient import TestClient
from app.database import Base, engine
from app.main import app
from app.routers.auth import attempts


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    attempts.clear()
    with TestClient(app) as test_client:
        yield test_client
    attempts.clear()
