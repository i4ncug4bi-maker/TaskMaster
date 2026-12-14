from datetime import datetime, timedelta, timezone
import secrets

import jwt
import pytest
from sqlalchemy import select

from app import models
from app.auth import AUDIENCE, ISSUER, create_access_token, legacy_hash
from app.config import SECRET_KEY
from app.database import SessionLocal

PASSWORD = "testing-account-password"


def register(client, email="alice@example.com", password=PASSWORD):
    return client.post("/auth/register", json={"email": email, "password": password})


def login(client, email="alice@example.com", password=PASSWORD):
    return client.post("/auth/login", data={"username": email, "password": password})


def account(client, email="alice@example.com"):
    assert register(client, email).status_code == 201
    response = login(client, email)
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def create(client, headers, **overrides):
    payload = {"title": "Plan the week", "category": "Work", "priority": "High", "due_date": "2026-12-31", "done": False}
    response = client.post("/tasks/", headers=headers, json=payload | overrides)
    assert response.status_code == 201, response.text
    return response.json()


def test_home_health_docs_and_security_headers(client):
    assert client.get("/health").json() == {"status": "ok"}
    home = client.get("/")
    assert home.status_code == 200 and "TaskMaster" in home.text
    assert "script-src 'self'" in home.headers["Content-Security-Policy"]
    assert home.headers["X-Frame-Options"] == "DENY"
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/styles.css").status_code == 200
    spec = client.get("/openapi.json").json()
    assert any(scheme["flows"]["password"]["tokenUrl"] == "/auth/login" for scheme in spec["components"]["securitySchemes"].values())
    assert client.get("/docs").status_code == 200


def test_register_login_me_and_duplicate(client):
    response = register(client, "Alice@EXAMPLE.COM")
    assert response.status_code == 201
    assert response.json()["email"] == "alice@example.com"
    assert "hashed_password" not in response.json()
    assert register(client, "ALICE@example.com").status_code == 409
    assert login(client, "ALICE@example.com", "wrong").status_code == 401
    result = login(client, "ALICE@example.com")
    assert result.status_code == 200
    assert result.headers["cache-control"] == "no-store"
    token = result.json()["access_token"]
    assert result.json()["token_type"] == "bearer"
    claims = jwt.decode(token, SECRET_KEY, algorithms=["HS256"], audience=AUDIENCE, issuer=ISSUER)
    assert claims["sub"] == str(response.json()["id"])
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json() == response.json()
    with SessionLocal() as db:
        user = db.get(models.User, response.json()["id"])
        assert user.hashed_password.startswith("$argon2") and PASSWORD not in user.hashed_password


@pytest.mark.parametrize("payload", [
    {"email": "not-email", "password": "testing-account-password"},
    {"email": "alice@example.com", "password": "zP7!x"},
    {"email": "alice@example.com", "password": "x" * 129},
    {"email": "alice@example.com", "password": PASSWORD, "is_active": True},
])
def test_invalid_registration(client, payload):
    res = client.post("/auth/register", json=payload)
    assert res.status_code == 422
    assert payload["password"] not in res.text
    assert all("input" not in item for item in res.json()["detail"])


@pytest.mark.parametrize("method,path", [
    ("get", "/tasks/"), ("post", "/tasks/"), ("get", "/tasks/1"),
    ("put", "/tasks/1"), ("patch", "/tasks/1"), ("delete", "/tasks/1"), ("get", "/auth/me"),
])
def test_unauthenticated_routes(client, method, path):
    res = client.request(method, path, json={"title": "test"} if method in {"post", "patch", "put"} else None)
    assert res.status_code == 401
    assert res.headers["www-authenticate"] == "Bearer"


def test_invalid_expired_wrong_signatures_and_inactive(client):
    headers = account(client)
    user_id = client.get("/auth/me", headers=headers).json()["id"]
    now = datetime.now(timezone.utc)
    claims = {"sub": str(user_id), "aud": AUDIENCE, "iss": ISSUER, "iat": now, "exp": now + timedelta(minutes=5)}
    tokens = [
        "invalid", create_access_token(str(user_id), -1),
        jwt.encode(claims, secrets.token_urlsafe(48), algorithm="HS256"),
        jwt.encode(claims | {"aud": "other"}, SECRET_KEY, algorithm="HS256"),
        jwt.encode(claims | {"sub": user_id}, SECRET_KEY, algorithm="HS256"),
        jwt.encode({k: v for k, v in claims.items() if k != "exp"}, SECRET_KEY, algorithm="HS256"),
        jwt.encode(claims | {"sub": "999999999999999999"}, SECRET_KEY, algorithm="HS256"),
        jwt.encode(claims, SECRET_KEY, algorithm="HS384"),
    ]
    for token in tokens:
        assert client.get("/tasks/", headers={"Authorization": "Bearer " + token}).status_code == 401
    with SessionLocal() as db:
        user = db.get(models.User, user_id)
        user.is_active = False
        db.commit()
    assert client.get("/auth/me", headers=headers).status_code == 401
    assert login(client).status_code == 401


@pytest.mark.parametrize("scheme", ["bcrypt_sha256", "bcrypt"])
def test_legacy_password_upgrade_and_existing_data(client, scheme):
    with SessionLocal() as db:
        user = models.User(email="Legacy@Example.com", hashed_password=legacy_hash.hash(PASSWORD, scheme=scheme), is_active=True)
        db.add(user)
        db.flush()
        db.add(models.Task(title="Existing task", owner_id=user.id, priority="Medium", done=False))
        db.commit()
    response = login(client, "legacy@example.com")
    assert response.status_code == 200
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    assert client.get("/tasks/", headers=headers).json()[0]["title"] == "Existing task"
    with SessionLocal() as db:
        user = db.scalar(select(models.User))
        assert user.hashed_password.startswith("$argon2")


def test_complete_task_lifecycle_and_isolation(client):
    alice = account(client, "alice@example.com")
    bob = account(client, "bob@example.com")
    assert client.get("/tasks/", headers=alice).json() == []
    item = create(client, alice, title="  Plan the week  ", category="  Work  ")
    task_id = item["id"]
    path = f"/tasks/{task_id}"
    assert item["title"] == "Plan the week" and item["category"] == "Work"
    assert item["done"] is False and item["priority"] == "High"
    assert item["created_at"].endswith("Z") or item["created_at"].endswith("+00:00")
    assert client.get(path, headers=alice).json() == item
    assert client.get("/tasks/", headers=bob).json() == []
    for method in ["GET", "PUT", "PATCH", "DELETE"]:
        response = client.request(method, path, headers=bob, json={"title": "Stolen"} if method in {"PUT", "PATCH"} else None)
        assert response.status_code == 404
    edit = client.put(path, headers=alice, json={"title": "Updated", "category": None, "due_date": None, "priority": "Low", "done": True})
    assert edit.status_code == 200
    assert edit.json()["title"] == "Updated" and edit.json()["done"]
    assert edit.json()["due_date"] is None and edit.json()["category"] is None
    reopen = client.patch(path, headers=alice, json={"done": False})
    assert reopen.json()["done"] is False and reopen.json()["title"] == "Updated"
    bob_item = create(client, bob, title="Bob's own task")
    assert [t["id"] for t in client.get("/tasks/", headers=alice).json()] == [task_id]
    deleted = client.delete(path, headers=alice)
    assert deleted.status_code == 204 and not deleted.content
    assert client.get(path, headers=alice).status_code == 404
    assert client.get("/tasks/", headers=alice).json() == []
    assert client.get("/tasks/", headers=bob).json()[0]["id"] == bob_item["id"]


@pytest.mark.parametrize("invalid", [
    {"title": "   "}, {"title": None}, {"title": "x" * 201},
    {"due_date": "2026-02-30"}, {"due_date": "20261231"}, {"due_date": "tomorrow"},
    {"priority": "urgent"}, {"priority": None}, {"done": None}, {"done": "yes"},
    {"owner_id": 9}, {"unknown": "field"}, {"category": "x" * 81},
])
def test_validate_task_create_and_patch(client, invalid):
    headers = account(client)
    assert client.post("/tasks/", headers=headers, json={"title": "Task"} | invalid).status_code == 422
    item = create(client, headers)
    assert client.patch(f"/tasks/{item['id']}", headers=headers, json=invalid).status_code == 422
    assert client.get(f"/tasks/{item['id']}", headers=headers).json() == item


def test_filter_search_sort(client):
    headers = account(client)
    create(client, headers, title="Review 100% complete", priority="Low", done=True, category="Study", due_date=None)
    create(client, headers, title="Book appointment", priority="High", category="Personal", due_date="2026-12-30")
    create(client, headers, title="Build app", priority="Medium", category="Study", due_date="2026-12-29")
    create(client, headers, title="Review 100x complete", priority="Low")
    def titles(**params):
        return [task["title"] for task in client.get("/tasks/", headers=headers, params=params).json()]
    assert titles(search="100%") == ["Review 100% complete"]
    assert titles(category="study", done=False) == ["Build app"]
    assert titles(priority="High") == ["Book appointment"]
    assert titles(sort="deadline")[0] == "Build app"
    assert titles(sort="priority")[0] == "Book appointment"
    assert titles(sort="title")[0] == "Book appointment"
    assert client.get("/tasks/?sort=bad", headers=headers).status_code == 422


def test_auth_throttle(client):
    for _ in range(30):
        assert client.post("/auth/login", data={"username": "unknown@example.com", "password": "x"}).status_code == 401
    response = client.post("/auth/login", data={"username": "unknown@example.com", "password": "x"})
    assert response.status_code == 429 and response.headers["retry-after"] == "60"


def test_corrupted_password_hash_is_not_server_error(client):
    assert register(client).status_code == 201
    with SessionLocal() as db:
        user = db.scalar(select(models.User))
        user.hashed_password = "$argon2id$invalid"
        db.commit()
    assert login(client).status_code == 401
