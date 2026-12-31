from contextlib import asynccontextmanager
import sqlite3
from typing import Annotated
import httpx
from fastapi import FastAPI, HTTPException, Query, Response
from pydantic import BaseModel, Field, StringConstraints
from .database import database, initialize
from .ai import OllamaConfigError, ask_ollama

@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize()
    yield

app = FastAPI(title="Local AI CRUD API", version="1.0.0", lifespan=lifespan)

NonEmptyTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
NonEmptyQuestion = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10000)]

class NoteInput(BaseModel):
    title: NonEmptyTitle
    content: str = Field(max_length=100000)

class Note(NoteInput):
    id: int
    created_at: str
    updated_at: str

class AskInput(BaseModel):
    question: NonEmptyQuestion

class Answer(BaseModel):
    id: int
    question: str
    answer: str
    model: str
    created_at: str

@app.get("/")
def root():
    return {
        "name": app.title,
        "version": app.version,
        "status": "ok",
        "docs": "/docs",
        "health": "/health",
        "notes": "/notes",
        "ai_history": "/ai/history",
    }

@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)

@app.get("/health")
def health():
    try:
        with database() as db:
            db.execute("SELECT 1").fetchone()
    except sqlite3.Error as exc:
        raise HTTPException(503, "Database unavailable") from exc
    return {"status": "ok", "database": "ok"}

@app.post("/notes", response_model=Note, status_code=201)
def create_note(note: NoteInput):
    with database() as db:
        cursor = db.execute("INSERT INTO notes (title, content) VALUES (?, ?)", (note.title, note.content))
        return dict(db.execute("SELECT * FROM notes WHERE id = ?", (cursor.lastrowid,)).fetchone())

@app.get("/notes", response_model=list[Note])
def list_notes(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200)):
    with database() as db:
        return [dict(row) for row in db.execute("SELECT * FROM notes ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset))]

@app.get("/notes/{note_id}", response_model=Note)
def get_note(note_id: int):
    with database() as db:
        row = db.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Note not found")
        return dict(row)

@app.put("/notes/{note_id}", response_model=Note)
def update_note(note_id: int, note: NoteInput):
    with database() as db:
        cursor = db.execute("""UPDATE notes SET title = ?, content = ?,
            updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id = ?""",
            (note.title, note.content, note_id))
        if cursor.rowcount == 0:
            raise HTTPException(404, "Note not found")
        return dict(db.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone())

@app.delete("/notes/{note_id}", status_code=204)
def delete_note(note_id: int):
    with database() as db:
        if db.execute("DELETE FROM notes WHERE id = ?", (note_id,)).rowcount == 0:
            raise HTTPException(404, "Note not found")

@app.post("/ai/ask", response_model=Answer, status_code=201)
async def ask(request: AskInput):
    try:
        answer, model = await ask_ollama(request.question)
    except OllamaConfigError as exc:
        raise HTTPException(500, str(exc)) from exc
    except httpx.TimeoutException as exc:
        raise HTTPException(504, "Ollama timed out") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(503, "Ollama unavailable or returned an invalid response") from exc
    with database() as db:
        cursor = db.execute("INSERT INTO qa_history (question, answer, model) VALUES (?, ?, ?)",
                            (request.question, answer, model))
        return dict(db.execute("SELECT * FROM qa_history WHERE id = ?", (cursor.lastrowid,)).fetchone())

@app.get("/ai/history", response_model=list[Answer])
def history(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200)):
    with database() as db:
        return [dict(row) for row in db.execute("SELECT * FROM qa_history ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset))]
