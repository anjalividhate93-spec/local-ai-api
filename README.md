# Local AI-Powered CRUD API

**Author:** Anjali Vidhate

A FastAPI backend that stores notes and AI Q&A history in SQLite, answers questions locally using Ollama and a Llama model (no paid API keys), and runs continuously as a Linux `systemd` background service.

## Requirements

- Linux / WSL (Ubuntu) with `systemd` enabled
- Python 3.11 or newer
- Ollama with the `llama3.2:1b` model installed locally

## How to Install and Run

### 1. Install Ollama and pull the model

```bash
sudo apt update
sudo apt install -y python3-venv python3-pip git curl zstd
curl -fsSL https://ollama.com/install.sh | sh
ollama pull llama3.2:1b
ollama list
```

### 2. Set up the Python virtual environment and install dependencies

```bash
cd ~/local-ai-api
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 3. Run manually (for testing)

```bash
export OLLAMA_MODEL=llama3.2:1b
export OLLAMA_TIMEOUT=300
uvicorn app.main:app --port 8000 --reload
```

Open `http://localhost:8000/docs` in your browser for interactive Swagger UI. SQLite creates `data/app.db` automatically on startup.

### 4. Run as a Linux `systemd` service

Update `User`, `WorkingDirectory`, and `ExecStart` in `local-ai-api.service` if your Linux username differs, then run:

```bash
sudo cp local-ai-api.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now local-ai-api
systemctl status local-ai-api
```

Check auto-restart and request logs:

```bash
sudo systemctl kill -s SIGKILL local-ai-api
sleep 5
systemctl status local-ai-api --no-pager
journalctl -u local-ai-api -n 30 --no-pager
```

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/` | API info and route links |
| `GET` | `/health` | API and SQLite database health check |
| `POST` | `/notes` | Create a note (`201`) |
| `GET` | `/notes` | List notes (`offset` and `limit`, 1–200) |
| `GET` | `/notes/{note_id}` | Read a single note (`404` if missing) |
| `PUT` | `/notes/{note_id}` | Replace note title and content (`404` if missing) |
| `DELETE` | `/notes/{note_id}` | Delete a note (`204`, or `404` if missing) |
| `POST` | `/ai/ask` | Send question to local Llama model, return answer, and save to DB (`201`) |
| `GET` | `/ai/history` | List saved Q&A history (`offset` and `limit`, 1–200) |

- Missing notes return `404`.
- Ollama unavailable or invalid response returns `503`; timeout returns `504`.
- Invalid Ollama environment configuration returns `500`.
- Failed `/ai/ask` requests are not saved to history.

## Model Used and Why

- **Model:** `llama3.2:1b` (1.3 GB) via local Ollama
- **Why:** It is the lightweight, laptop-friendly local Llama model recommended by the project guide. It runs fully offline without any paid API key and uses much less memory than larger models while still answering general questions clearly.

## Configuration

| Variable | Default |
| --- | --- |
| `DATABASE_PATH` | `data/app.db` |
| `OLLAMA_URL` | `http://127.0.0.1:11434` |
| `OLLAMA_MODEL` | `llama3.2` (set to `llama3.2:1b` in `local-ai-api.service`) |
| `OLLAMA_TIMEOUT` | `120` (set to `300` in `local-ai-api.service` for first model load) |

## Problem Faced and How I Solved It

**Problem:** Running `sudo systemctl enable --now ollama` inside Ubuntu (WSL) failed with `Unit ollama.service does not exist`, even though `which ollama` returned `/usr/local/bin/ollama`.

**Solution:** After confirming `systemd` was active (`ps -p 1 -o comm=` returned `systemd`), I re-ran the official Linux Ollama installer (`curl -fsSL https://ollama.com/install.sh | sh`), which properly created and enabled `ollama.service`. I also set `OLLAMA_TIMEOUT=300` because the first `llama3.2:1b` response took ~83 seconds to load.

## Screenshots

### 1. Ollama Model List and API Reply
![Ollama list and API generate response](screenshots/screenshot1-ollama.png)

### 2. FastAPI `/docs` Endpoints and Successful Request
![FastAPI Swagger UI docs](screenshots/screenshot2-docs.jpg)

### 3. `/ai/ask` Response and Saved `/ai/history`
![AI ask response and saved history](screenshots/screenshot3-ai.jpg)

### 4. `systemd` Service Status After `SIGKILL` Auto-Restart
![systemd service auto-restart status](screenshots/screenshot4-status.png)

### 5. `journalctl` Logs Showing Requests
![journalctl service logs](screenshots/screenshot5-logs.png)

## Automated Tests

```bash
pip install -r requirements-dev.txt
pytest -v
```

Tests use a temporary SQLite database and mocked Ollama responses, so a running model is not required for the test suite.
