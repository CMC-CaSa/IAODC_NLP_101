"""Scores, reports and candidate routes. No database, model or network needed.

Needs: pip install pytest mongomock-motor
Run from the backend folder:  python -m pytest tests
"""

import sys
import types
from pathlib import Path
from urllib.parse import unquote

import pytest
from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient

pytest.importorskip("mongomock_motor")
from mongomock_motor import AsyncMongoMockClient  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def compare_skills(cv_skills, job_skills):
    """Exact comparison: the real one loads a language model."""
    matched = sorted(set(cv_skills) & set(job_skills))
    missing = sorted(set(job_skills) - set(cv_skills))
    return matched, missing, round(100 * len(matched) / len(job_skills), 2) if job_skills else 0.0


def import_routes():
    """Import the routes with light NLP services, then restore sys.modules for the other tests."""
    fakes = {
        "app.services.skill_extractor": {"compare_skills": compare_skills, "extract_skills": lambda *a, **k: []},
        "app.services.embedding": {"generate_embedding": lambda text: [1.0, 0.0]},
        "app.services.parser": {"extract_text": lambda *a: "cv"},
        "app.services.text_cleaning": {"clean_text": lambda *a: "cv", "detect_language": lambda *a: "en"},
    }
    saved = {name: module for name, module in sys.modules.items() if name.startswith("app.")}
    for name in saved:
        del sys.modules[name]
    for name, functions in fakes.items():
        module = types.ModuleType(name)
        module.__dict__.update(functions)
        sys.modules[name] = module
    try:
        from app.routes import job, match, upload
    finally:
        for name in [name for name in sys.modules if name.startswith("app.")]:
            del sys.modules[name]
        sys.modules.update(saved)
    return job, match, upload


job, match, upload = import_routes()


@pytest.fixture
def db():
    return AsyncMongoMockClient()["test"]


@pytest.fixture
def client(db, monkeypatch):
    app = FastAPI()
    for module, prefix in ((upload, "/upload"), (job, "/jobs"), (match, "/match")):
        monkeypatch.setattr(module, "get_database", lambda: db)
        app.include_router(module.router, prefix=prefix)
    with TestClient(app, raise_server_exceptions=True) as test_client:
        test_client.portal.call(seed, db)
        yield test_client


ALI, ARABIC, NO_SKILLS, DATA, ARABIC_JOB = (ObjectId() for _ in range(5))


async def seed(db):
    await db["candidates"].insert_many([
        {"_id": ALI, "name": "Ali", "skills": ["python"], "embedding": [1.0, 0.0]},
        {"_id": ARABIC, "name": "محمد علي", "skills": ["python", "sql"], "embedding": [0.0, 1.0]},
    ])
    await db["jobs"].insert_many([
        {"_id": NO_SKILLS, "title": "Developer", "required_skills": [], "embedding": [0.8, 0.6]},
        {"_id": DATA, "title": "Data", "required_skills": ["python", "sql", "docker", "spark"], "embedding": [0.8, 0.6]},
        {"_id": ARABIC_JOB, "title": "مهندس بيانات", "required_skills": ["python"], "embedding": [0.8, 0.6]},
    ])


def single(client, candidate, job_id):
    return client.post("/match/single", json={"candidate_id": str(candidate), "job_id": str(job_id)}).json()["match_score"]


def test_scores_stay_between_0_and_100(client):
    assert single(client, ALI, NO_SKILLS) == 90.0  # was 9000
    assert single(client, ALI, DATA) == 25.0
    ranking = client.post("/match/bulk", json={"job_id": str(NO_SKILLS)}).json()["rankings"]
    assert [row["match_score"] for row in ranking] == [90.0, 80.0]


@pytest.mark.parametrize("job_id", [NO_SKILLS, DATA])
def test_report_uses_the_score_shown_on_screen(client, monkeypatch, job_id):
    received = {}
    monkeypatch.setattr(match, "generate_match_report", lambda data: received.update(data) or b"%PDF")
    client.get(f"/match/report/{ALI}/{job_id}")
    assert received["match_score"] == single(client, ALI, job_id)


def test_dashboard_keeps_one_score_per_job(client):
    single(client, ALI, NO_SKILLS)
    single(client, ALI, DATA)  # used to overwrite the first score
    stats = client.get("/match/dashboard/stats").json()
    assert stats["average_score"] == 57.5
    assert [(c["name"], c["score"], c["job_title"]) for c in stats["top_candidates"]] == [("Ali", 90.0, "Developer")]
    listed = {c["name"]: c["score"] for c in client.get("/upload/candidates").json()["candidates"]}
    assert listed == {"Ali": 90.0, "محمد علي": None}


def test_old_scores_disappear_with_the_job_or_the_candidate(client):
    for target in (NO_SKILLS, DATA):
        single(client, ALI, target)
    client.put(f"/jobs/{NO_SKILLS}", json={"title": "Developer", "description": "new"})
    assert client.get("/match/dashboard/stats").json()["average_score"] == 25.0
    client.delete(f"/upload/candidates/{ALI}")
    assert client.get("/match/dashboard/stats").json()["top_candidates"] == []


def test_report_with_arabic_names(client):
    response = client.get(f"/match/report/{ARABIC}/{ARABIC_JOB}")
    assert response.status_code == 200 and response.content.startswith(b"%PDF")
    assert "محمد_علي" in unquote(response.headers["content-disposition"])


def test_missing_candidate_is_404_and_bad_id_is_400(client):
    for method in ("GET", "DELETE"):
        assert client.request(method, f"/upload/candidates/{ObjectId()}").status_code == 404
        assert client.request(method, "/upload/candidates/not-an-id").status_code == 400
