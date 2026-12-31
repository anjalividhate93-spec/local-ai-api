import httpx
import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock
from app import database as db_module
from app import main

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db_module, "DB_PATH", tmp_path / "test.db")
    with TestClient(main.app) as client:
        yield client

def test_crud(client):
    response = client.post("/notes", json={"title": "First", "content": "Hello"})
    assert response.status_code == 201
    note_id = response.json()["id"]
    assert client.get(f"/notes/{note_id}").json()["title"] == "First"
    assert len(client.get("/notes").json()) == 1
    assert client.put(f"/notes/{note_id}", json={"title": "Edited", "content": "World"}).json()["title"] == "Edited"
    assert client.delete(f"/notes/{note_id}").status_code == 204
    assert client.get(f"/notes/{note_id}").status_code == 404
    assert client.delete(f"/notes/{note_id}").status_code == 404

def test_ai_history(client, monkeypatch):
    monkeypatch.setattr(main, "ask_ollama", AsyncMock(return_value=("Hello", "llama3.2")))
    response = client.post("/ai/ask", json={"question": "Hi"})
    assert response.status_code == 201
    assert response.json()["answer"] == "Hello"
    assert client.get("/ai/history").json()[0]["question"] == "Hi"

def test_ai_failure(client, monkeypatch):
    monkeypatch.setattr(main, "ask_ollama", AsyncMock(side_effect=httpx.ConnectError("offline")))
    assert client.post("/ai/ask", json={"question": "Hi"}).status_code == 503
    assert client.get("/ai/history").json() == []

def test_ai_timeout(client, monkeypatch):
    monkeypatch.setattr(main, "ask_ollama", AsyncMock(side_effect=httpx.ReadTimeout("timed out")))
    assert client.post("/ai/ask", json={"question": "Hi"}).status_code == 504
    assert client.get("/ai/history").json() == []

@pytest.mark.parametrize("payload", [[], "oops", {}, {"response": ""}, {"response": "   "}, {"response": 123}])
def test_ai_invalid_response(client, monkeypatch, payload):
    class FakeResponse:
        def raise_for_status(self):
            return None
        def json(self):
            return payload

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return None
        async def post(self, *args, **kwargs):
            return FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    response = client.post("/ai/ask", json={"question": "Hi"})
    assert response.status_code == 503
    assert client.get("/ai/history").json() == []

@pytest.mark.parametrize("env_key,env_val", [
    ("OLLAMA_TIMEOUT", "not-a-number"),
    ("OLLAMA_TIMEOUT", "-5"),
    ("OLLAMA_TIMEOUT", "inf"),
    ("OLLAMA_URL", "ftp://localhost:11434"),
    ("OLLAMA_MODEL", "   "),
])
def test_ai_invalid_config(client, monkeypatch, env_key, env_val):
    monkeypatch.setenv(env_key, env_val)
    response = client.post("/ai/ask", json={"question": "Hi"})
    assert response.status_code == 500
    assert client.get("/ai/history").json() == []

def test_pagination(client, monkeypatch):
    for i in range(1, 5):
        assert client.post("/notes", json={"title": f"Note {i}", "content": "body"}).status_code == 201
    notes_page = client.get("/notes?offset=1&limit=2").json()
    assert [n["title"] for n in notes_page] == ["Note 3", "Note 2"]

    for i in range(1, 4):
        monkeypatch.setattr(main, "ask_ollama", AsyncMock(return_value=(f"Ans {i}", "llama3.2")))
        assert client.post("/ai/ask", json={"question": f"Q{i}"}).status_code == 201
    history_page = client.get("/ai/history?offset=1&limit=1").json()
    assert [h["question"] for h in history_page] == ["Q2"]

def test_validation_and_health(client, monkeypatch):
    assert client.post("/notes", json={"title": "", "content": ""}).status_code == 422
    assert client.post("/notes", json={"title": "   ", "content": ""}).status_code == 422
    assert client.post("/ai/ask", json={"question": ""}).status_code == 422
    assert client.post("/ai/ask", json={"question": "   "}).status_code == 422

    created = client.post("/notes", json={"title": "  Trimmed  ", "content": " keep spaces "})
    assert created.status_code == 201
    assert created.json()["title"] == "Trimmed"
    assert created.json()["content"] == " keep spaces "

    monkeypatch.setattr(main, "ask_ollama", AsyncMock(return_value=("ok", "llama3.2")))
    asked = client.post("/ai/ask", json={"question": "  Hello?  "})
    assert asked.status_code == 201
    assert asked.json()["question"] == "Hello?"

    root = client.get("/")
    assert root.status_code == 200
    assert root.json()["docs"] == "/docs"
    assert client.get("/favicon.ico").status_code == 204

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "database": "ok"}

    with db_module.database() as db:
        mode = db.execute("PRAGMA journal_mode;").fetchone()[0]
    assert mode.lower() == "wal"
