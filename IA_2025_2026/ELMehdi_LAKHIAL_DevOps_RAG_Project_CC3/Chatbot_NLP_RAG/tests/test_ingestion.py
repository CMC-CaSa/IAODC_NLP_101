"""File reading and project reset. No database, Gemini key or network needed.

Needs: pip install pytest mongomock-motor
Run from the project folder:  python -m pytest tests
"""

import asyncio
import importlib.util
import os
import sys
import types
from pathlib import Path

import docx
import pytest

pytest.importorskip("mongomock_motor")
chroma = pytest.importorskip("langchain_chroma")
from langchain_core.embeddings import DeterministicFakeEmbedding  # noqa: E402
from mongomock_motor import AsyncMongoMockClient  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
os.environ.update(
    JWT_SECRET="test-secret-" * 4, KEY_GEMINI="fake-gemini-key-for-tests", APP_NAME="test", APP_VERSION="0",
    MAX_TOKENS="1", MAX_FILE_SIZE="1", FILE_ALLOWED_EXTNSIONS='["text/plain"]', FILE_UPLOAD_CHANK_SIZE="1024",
    MONGODB_URI="mongodb://unused", MONGODB_DB_NAME="test", MONGODB_COLLECTION_NAME="files",
    MONGODB_PROJECT_COLLECTION="projects",
)
if "countroller.RetrievalController" not in sys.modules:  # it would connect to Gemini
    fake = types.ModuleType("countroller.RetrievalController")
    fake.RAGController = object
    sys.modules[fake.__name__] = fake


def load_real(package, name):
    """The access control tests replace these modules with fake ones: load the real files."""
    path = ROOT / "src" / package / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"{package}.real_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


import countroller  # noqa: E402, F401  (parent packages of the files loaded below)
import models  # noqa: E402, F401

ProcessController = load_real("countroller", "procces").ProcessController
ProjectModel = load_real("models", "ProjectModel").ProjectModel
chunkModel = load_real("models", "chunkModel").chunkModel
from models.enums.roles import roles  # noqa: E402
from routes import data_load  # noqa: E402
from routes.schema.data_validation import DataValidationRequest  # noqa: E402


@pytest.fixture
def controller(tmp_path):
    controller = ProcessController.__new__(ProcessController)  # no folder created in src/assets
    controller.project_file_path = str(tmp_path)
    return controller


@pytest.mark.parametrize("name", ["cv.docx", "CV.DOCX"])
def test_word_files_are_read(controller, tmp_path, name):
    document = docx.Document()
    document.add_paragraph("hello")
    document.save(str(tmp_path / name))
    assert controller.get_content_file(name)[0].page_content == "hello"


def test_reset_clears_only_this_project(monkeypatch):
    client = AsyncMongoMockClient()
    store = chroma.Chroma(collection_name="reset", embedding_function=DeterministicFakeEmbedding(size=8))
    monkeypatch.setattr(data_load, "ProjectModel", ProjectModel)
    monkeypatch.setattr(data_load, "chunkModel", chunkModel)
    monkeypatch.setattr(data_load, "RAGController", lambda db_client: types.SimpleNamespace(vector_store=store))
    monkeypatch.setattr(data_load, "ProcessController", lambda project_id: types.SimpleNamespace(
        get_content_file=lambda file_name: [], process_file=lambda **_: ["chunk"], has_code=lambda chunk: False))

    async def scenario():
        projects = await ProjectModel.instance(client)
        await projects.get_project_by_id("user")  # created by the first call, read by the next one
        project_id = str((await projects.get_project_by_id("user")).id)
        chunks = (await chunkModel.instance(client)).collection
        files = client["test"]["files_metadata"]
        for order, owner in enumerate((project_id, "other")):
            await chunks.insert_one({"chunk_project_id": owner, "chunk_order": order})
            await files.insert_one({"project_id": owner, "status_chunk": True})
            store.add_texts([owner], metadatas=[{"chunk_project_id": owner}])

        request = types.SimpleNamespace(app=types.SimpleNamespace(mongodb_client=client, mongodb=client["test"]))
        await data_load.validate_data_load(request, roles.USER, DataValidationRequest(file_name="a.txt", re_set=1), {})

        assert [c["chunk_project_id"] async for c in chunks.find({})] == ["other"]
        assert [f["project_id"] async for f in files.find({"status_chunk": True})] == ["other"]
        assert store.get()["documents"] == ["other"]

    asyncio.run(scenario())
