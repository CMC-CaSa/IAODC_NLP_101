"""API tests without PyTorch or model weights.

Run from this project's folder:  python -m pytest tests
"""

import sys
import types
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class FakeModel:
    """Stands for model.sentiment_model: `ready` tells whether weights are loaded."""

    device, source, load_time, n_params, total_predictions = "cpu", "fake/model", 0.0, 0, 0
    ready = False

    def load(self):
        if not self.ready:
            raise RuntimeError("no weights")

    def predict(self, text):
        positive = "love" in text
        return {"sentiment": "positif" if positive else "negatif", "confidence": 0.9, "inference_ms": 1.0}


sys.modules["model"] = types.SimpleNamespace(sentiment_model=FakeModel())
import main  # noqa: E402

REVIEW = {"product_id": 1, "author": "a", "text": "I love it"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "DEMO_MODE", False)
    monkeypatch.setattr(main.sentiment_model, "ready", False, raising=False)
    with TestClient(main.app) as test_client:
        yield test_client


def test_without_weights_nothing_is_invented(client):
    assert client.post("/predict", json={"text": "I love it"}).status_code == 503
    assert client.post("/reviews", json=REVIEW).status_code == 503
    health = client.get("/health").json()
    assert (health["status"], health["model"]) == ("model_not_loaded", "none")


def test_with_a_model(client, monkeypatch):
    monkeypatch.setattr(main.sentiment_model, "ready", True, raising=False)
    good = client.post("/predict", json={"text": "I love it"}).json()
    bad = client.post("/predict", json={"text": "It broke"}).json()
    assert (good["label"], good["simulated"]) == (1, False)
    assert (bad["label"], bad["proba_neg"]) == (0, 0.9)
    assert client.get("/health").json()["model"] == "fake/model"


def test_demo_mode_is_marked_and_repeatable(client, monkeypatch):
    monkeypatch.setattr(main, "DEMO_MODE", True)
    answers = [client.post("/predict", json={"text": "Ce produit est nul"}).json() for _ in range(10)]
    assert all(answer == answers[0] for answer in answers)
    assert answers[0]["simulated"] is True and answers[0]["confidence"] == 0.5
    assert client.post("/reviews", json=REVIEW).json()["simulated"] is True
