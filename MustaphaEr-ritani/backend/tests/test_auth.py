"""Access control tests. No database, model or network needed.

Run from the backend folder:  python -m pytest tests
"""

import re
import sys
import types
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# The NLP services load large models; access control does not need them.
for name, functions in {
    "parser": ["extract_text"],
    "text_cleaning": ["clean_text", "detect_language"],
    "skill_extractor": ["extract_skills", "compare_skills"],
    "embedding": ["generate_embedding"],
    "report_generator": ["generate_match_report"],
}.items():
    module = types.ModuleType(f"app.services.{name}")
    for function in functions:
        setattr(module, function, lambda *args, **kwargs: None)
    sys.modules[module.__name__] = module

from app.core import config, security  # noqa: E402
from app.main import app  # noqa: E402
from app.routes import auth, upload  # noqa: E402

PUBLIC = {"/", "/api/health", "/api/auth/login", "/api/auth/register"}
ACCOUNT = {"username": "recruiter", "password": "a-long-password"}


class FakeCollection:
    def __init__(self):
        self.docs = []

    async def find_one(self, query, *_):
        return next((d for d in self.docs if all(d.get(k) == v for k, v in query.items())), None)

    async def insert_one(self, doc):
        self.docs.append(doc)

    def find(self, *_):
        return self

    def sort(self, *_):
        return self

    def __aiter__(self):
        async def rows():
            for doc in self.docs:
                yield dict(doc)

        return rows()


@pytest.fixture
def client(monkeypatch):
    db = {"users": FakeCollection(), "candidates": FakeCollection(), "matches": FakeCollection()}
    monkeypatch.setattr(auth, "get_database", lambda: db)
    monkeypatch.setattr(upload, "get_database", lambda: db)
    return TestClient(app)


def openapi_routes():
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            yield path, method.upper()


@pytest.mark.parametrize("path, method", [r for r in openapi_routes() if r[0] not in PUBLIC])
def test_every_private_route_rejects_anonymous_requests(client, path, method):
    url = re.sub(r"\{\w+\}", "0" * 24, path)
    assert client.request(method, url).status_code == 401
    bad = {"Authorization": "Bearer not-a-token"}
    assert client.request(method, url, headers=bad).status_code == 401


def test_private_routes_are_covered():
    private = {path for path, _ in openapi_routes()} - PUBLIC
    assert {"/api/upload/candidates", "/api/jobs/", "/api/match/bulk", "/api/auth/me"} <= private


def test_uploads_folder_is_not_served(client):
    assert client.get("/uploads/cv.pdf").status_code == 404


def test_first_account_then_registration_is_closed(client):
    created = client.post("/api/auth/register", json=ACCOUNT)
    assert created.status_code == 201
    other = client.post("/api/auth/register", json={"username": "intruder", "password": "a-long-password"})
    assert other.status_code == 403

    login = client.post("/api/auth/login", data=ACCOUNT)
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert client.get("/api/upload/candidates", headers=headers).json() == {"candidates": [], "total": 0}
    assert client.get("/api/auth/me", headers=headers).json() == {"username": "recruiter"}


def test_registration_can_be_opened(client, monkeypatch):
    monkeypatch.setattr(config.settings, "ALLOW_REGISTRATION", True)
    assert client.post("/api/auth/register", json=ACCOUNT).status_code == 201
    second = {"username": "colleague", "password": "a-long-password"}
    assert client.post("/api/auth/register", json=second).status_code == 201


@pytest.mark.parametrize("password", ["short", "é" * 40])
def test_unusable_passwords_are_refused(client, password):
    assert client.post("/api/auth/register", json={"username": "recruiter", "password": password}).status_code == 422


@pytest.mark.parametrize("key", ["", "short", "change-this-secret-key-in-production-please"])
def test_example_secret_keys_are_never_used(key):
    settings = config.Settings(SECRET_KEY=key, APP_ENV="development", _env_file=None)
    assert settings.SECRET_KEY != key and len(settings.SECRET_KEY) >= 32
    with pytest.raises(ValueError):
        config.Settings(SECRET_KEY=key, APP_ENV="production", _env_file=None)


def test_strong_secret_key_is_kept():
    key = "k9" * 24
    assert config.Settings(SECRET_KEY=key, APP_ENV="production", _env_file=None).SECRET_KEY == key


def test_token_signed_with_another_key_is_refused(client):
    forged = security.jwt.encode({"sub": "admin"}, "super-secret-jwt-key-change-in-production", algorithm="HS256")
    assert client.get("/api/upload/candidates", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
