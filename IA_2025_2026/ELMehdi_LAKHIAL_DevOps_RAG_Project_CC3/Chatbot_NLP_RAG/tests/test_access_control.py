"""Access control tests. No database, Gemini key or network needed.

Run from the project folder:  python -m pytest tests
"""

import os
import re
import sys
import types
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from jose import jwt

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

SECRET = "test-secret-" * 4
FAKE_KEY = "fake-gemini-key-for-tests"
os.environ.update(
    JWT_SECRET=SECRET, KEY_GEMINI=FAKE_KEY, APP_NAME="test", APP_VERSION="0", MAX_TOKENS="1",
    MAX_FILE_SIZE="1", FILE_ALLOWED_EXTNSIONS='["text/plain"]', FILE_UPLOAD_CHANK_SIZE="1024",
    MONGODB_URI="mongodb://unused", MONGODB_DB_NAME="test", MONGODB_COLLECTION_NAME="files",
    MONGODB_PROJECT_COLLECTION="projects",
)


def fake_module(name, **attributes):
    module = types.ModuleType(name)
    module.__dict__.update(attributes)
    sys.modules[name] = module


class FakeRAG:
    def __init__(self, **_):
        pass

    async def ask_question(self, query, project_id, role):
        return f"answer for {role}"


class FakeProjects:
    @classmethod
    async def instance(cls, db_client):
        return cls()

    async def get_project_by_id(self, role):
        return types.SimpleNamespace(id=1)


# LangChain, Chroma and the file parsers are not needed to test access control.
fake_module("countroller.RetrievalController", RAGController=FakeRAG)
fake_module("countroller.procces", ProcessController=object)
fake_module("models.ProjectModel", ProjectModel=FakeProjects)
fake_module("models.chunkModel", chunkModel=object)

from middlewares.auth_guard import require_role_access  # noqa: E402
from models.enums.roles import roles  # noqa: E402
from src.script import app  # noqa: E402

PUBLIC = {"/auth/login", "/chain"}


@pytest.fixture
def client():
    app.mongodb_client = app.mongodb = None
    return TestClient(app)  # without "with": the startup hook would need MongoDB


def headers(role):
    token = jwt.encode({"user_id": "0" * 24, "role": role}, SECRET, algorithm="HS256")
    return {"Authorization": f"Bearer {token}"}


ROUTES = [(p, m.upper()) for p, methods in app.openapi()["paths"].items() for m in methods if p not in PUBLIC]


@pytest.mark.parametrize("path, method", ROUTES)
def test_every_private_route_rejects_anonymous_requests(client, path, method):
    url = re.sub(r"\{\w+\}", "admin", path)
    assert client.request(method, url).status_code == 401


def test_private_routes_are_covered():
    paths = {path for path, _ in ROUTES}
    assert {"/chat/{id_load}", "/data-load/{id_load}", "/proccese/{id_load}"} <= paths
    assert "/test-users" not in paths  # returned password hashes to anyone


@pytest.mark.parametrize("role, allowed", [
    ("admin", ["admin", "manager", "user"]), ("manager", ["manager", "user"]), ("user", ["user"]), ("other", []),
])
def test_role_comes_from_the_token_not_from_the_url(client, role, allowed):
    for target in ("admin", "manager", "user"):
        chat = client.post(f"/chat/{target}", json={"question": "?"}, headers=headers(role))
        assert chat.status_code == (200 if target in allowed else 403)
        if target not in allowed:
            upload = client.post(f"/data-load/{target}", files={"file": ("a.txt", b"x")}, headers=headers(role))
            process = client.post(f"/proccese/{target}", json={"file_name": "a.txt"}, headers=headers(role))
            assert upload.status_code == process.status_code == 403
            with pytest.raises(HTTPException):
                require_role_access(roles(target), {"role": role})


def test_secrets_are_not_printed():
    printed = re.compile(r"print\(.*(KEY_GEMINI|MONGODB_URI|JWT_SECRET|ADMIN_PASSWORD|SECRET_KEY)\b(?!.*set )", re.I)
    leaks = [
        f"{file.relative_to(ROOT)}:{number}"
        for file in (ROOT / "src").rglob("*.py")
        for number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), 1)
        if printed.search(line)
    ]
    assert leaks == []
