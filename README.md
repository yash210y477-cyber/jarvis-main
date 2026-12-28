# JARVIS

A local desktop AI assistant. A React/Vite UI talks to a FastAPI core that owns
everything privileged: AI providers, tools, memory, voice, messaging and the
Windows desktop.

```
React UI (Vite)  ──HTTP/WebSocket──▶  FastAPI core  ──▶  AI providers
      │                                   ├── SQLite memory
                                          ├── tools (apps, files, mail, calendar, …)
                                          └── system monitor / voice
```

The backend is the single source of truth. The UI only displays state; launching
apps, reading files and controlling the system happen in Python.

## What it does

- **Chat** with a fallback chain across free and paid providers (Groq, Z.ai,
  OpenRouter, Ollama, Anthropic) plus offline local intents that need no model.
- **54 tools**: open/close apps, files, screenshots, screen reading and typing,
  browser tabs, WhatsApp/Telegram messaging, reminders, email (SMTP/IMAP),
  calendar (`.ics` files), image generation, volume/media, clipboard, shell.
- **Memory**: SQLite conversation store, profile/facts/notes, semantic search
  with a local embedding model, folder/document indexing.
- **Voice**: Whisper speech-to-text, SAPI/Edge text-to-speech, push-to-talk
  companion, Telegram voice calls.
- **Approvals**: tools that change the machine ask first; the chat shows an
  ALLOW/CANCEL card.

## Layout

```
backend/        FastAPI app, providers, tools, memory, voice, tests
frontend/mina/  React + TypeScript + Vite + Tailwind chat UI
.github/        CI workflow (backend test suite)
```

## Requirements

- Windows 10/11 for the desktop, voice and Windows-specific tools
  (the backend still starts on Linux/macOS, minus those features)
- Python 3.11+
- Node.js 18+ (22 recommended)

## Setup

### Backend

```bat
cd backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
```

Then edit `backend\.env` and add at least one provider key (see
[Environment variables](#environment-variables)).

Optional extras:

```bat
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt    :: pytest + httpx
.venv\Scripts\python.exe -m pip install -r requirements-voice.txt  :: voice pipeline
```

### Frontend

```bat
cd frontend\mina
npm install
copy .env.example .env
```

The frontend `.env` is optional: without it the UI calls
`http://127.0.0.1:8080` and sends no token.

## Run

Backend (terminal 1):

```bat
cd backend
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8080
```

Frontend (terminal 2):

```bat
cd frontend\mina
npm run dev
```

Open <http://127.0.0.1:5173>. API docs: <http://127.0.0.1:8080/docs>.

Production frontend build:

```bat
cd frontend\mina
npm run build      :: output in dist/
```

## Environment variables

Backend variables live in `backend\.env` (start from `backend\.env.example`).
The server uses no AI provider key at all. `GROQ_API_KEY`, `OPENROUTER_API_KEY`,
`ZAI_API_KEY` and `ANTHROPIC_API_KEY` are ignored by the app, even if they are
still set. Chat runs in the browser: Local (Ollama) or Online with the user's
own API key. Drawing uses a keyless image service.

| Variable | Purpose |
| --- | --- |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `ENABLE_OLLAMA` | Local model, no API key |
| `JARVIS_LOCAL_TOKEN` | Require `X-Jarvis-Token` on state-changing requests |
| `JARVIS_PUBLIC_ORIGINS` | Comma-separated UI origins allowed without the token (a published frontend) |
| `JARVIS_PASSWORD` | Public deploy login (HTTP Basic auth, any username); empty = no prompt |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_SSL` | Sending email |
| `IMAP_HOST`, `IMAP_PORT` | Reading the inbox (uses `SMTP_USER`/`SMTP_PASSWORD`) |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ALLOWED_CHAT_IDS` | Telegram bridge |
| `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, `TELEGRAM_CALL_*` | Telegram voice calls |
| `JARVIS_BRIEFING_HOUR`, `JARVIS_BRIEFING_MINUTE` | Morning briefing time |
| `JARVIS_NOTIFICATIONS`, `JARVIS_LANGUAGE` | Toast notifications, reply language |
| `SEMANTIC_MEMORY`, `SEMANTIC_MODEL`, `SEMANTIC_TOP_K`, `SEMANTIC_MIN_SCORE` | Semantic memory |
| `TTS_ENGINE`, `TTS_SAPI_VOICE`, `TTS_VOICE` | Text-to-speech voice |
| `IMAGE_ENABLED` | Drawing with the keyless image service (1 = on, default) |
| `SCREEN_WATCH_INTERVAL`, `SCREEN_WATCH_COOLDOWN`, `SCREEN_WATCH_SPEAK` | Screen watching |
| `JARVIS_TOOLS_DIR` | Where bundled tool runtimes are stored |

Frontend variables live in `frontend\mina\.env`:

| Variable | Purpose |
| --- | --- |
| `VITE_API_URL` | Backend origin (default `http://127.0.0.1:8080`) |
| `VITE_JARVIS_TOKEN` | Must match `JARVIS_LOCAL_TOKEN`; empty when unused |

## Tests

```bat
cd backend
.venv\Scripts\python.exe -m pytest
```

`.github/workflows/ci.yml` runs the same suite on Ubuntu for every push.

## Security

- `backend/.env` and `frontend/mina/.env` are not tracked and are not part of
  this archive; only `.env.example` files are.
- CORS allows local UI origins only, and cross-site state-changing requests are
  rejected.
- Online API keys stay in the browser; they are never sent to the server, logs or database.
- Server responses carry a strict Content-Security-Policy, nosniff, frame-deny,
  no-referrer and a permissions policy that only allows the microphone on the page.
- Login is limited to 10 failed tries per IP in 10 minutes.
- Set `JARVIS_LOCAL_TOKEN` if other local processes should not be able to drive
  the assistant.

## Deploy full stack (Render, Docker)

`Dockerfile` builds one image: the Vite UI is built and FastAPI serves it on
`$PORT`, so one URL is the whole app. `render.yaml` is a Render Blueprint for
the free plan.

1. Push this branch to GitHub.
2. On Render: **New +** -> **Blueprint** -> pick the repo (it reads
   `render.yaml`).
3. Fill only `JARVIS_PASSWORD` (the login). No AI key is needed on Render:
   users chat with Local (Ollama) or their own Online API key.
4. Deploy. Open the URL: the browser asks for a username and password. Any
   username works; the password is `JARVIS_PASSWORD`.

The server image uses `backend/requirements-server.txt` (no voice, no local
embeddings, no Windows packages). Chat, providers, memory, reminders, files
and pure-Python tools work. The free plan sleeps after 15 minutes without
traffic, and its disk is temporary: data in `backend/data` resets on restart.

### Control your own PC from the public URL

The easiest way: open **Settings -> Connect your PC** and press **Allow and set up
this PC**. The browser downloads `JARVIS-Setup.exe`. Open it and press Yes on the
Windows prompt. The installer asks for the server URL, your username and your
password (the main account uses `JARVIS_PASSWORD`). It logs in, downloads the
agent code from this server, installs Python and the PC support files into
`%LOCALAPPDATA%\JarvisAgent`, starts the agent now and registers it to start at
every Windows login. It adds a Start Menu entry and an entry in Add/Remove
Programs, with an uninstaller that stops the agent and removes the startup
entry. The password is not saved on the PC. The user does not need the JARVIS
project or a terminal, and never starts the agent again. When a PC feature is
used and the PC is offline, JARVIS first asks the user's permission in a dialog.

The installer source is in `installer/` (`jarvis-setup.iss`, `install-agent.ps1`,
`uninstall-agent.ps1`). Build it with Inno Setup 6:
`ISCC.exe installer\jarvis-setup.iss`. It writes `backend/static/JARVIS-Setup.exe`,
which the server serves at `/device/installer.exe`. The old `.cmd` download at
`/device/setup.cmd` still works.

Every account can use all website features (apps, stats, screen, voice, push to
talk, notifications) on its own PC.

The manual way (any computer JARVIS should control):

```bat
cd backend
.\.venv\Scripts\python.exe device_agent.py --server https://<your-service>.onrender.com --username <your username> --password <your password>
```

Each account connects its own PC. The main account uses the server password
(`JARVIS_PASSWORD`); a member logs in with their own username and password.
Settings shows the exact command with a Copy button and the online status.

Keep that window open. The agent connects out to the server, so no router
port is needed. While it is connected, the public page runs these on your PC:
open/close apps, volume, screenshots, screen reading, the speaker (voice
replies and preview), push-to-talk (Ctrl+Alt), notifications and Telegram
calls. Check `GET /device/status`: `{"success": true, "online": true}`.
Without the agent, chat and memory still work, and apps or PC stats on a public
server return a clear offline error instead of using the server itself.

## Web research (live answers with sources)

When a question needs current facts, JARVIS searches the web, reads the top
pages and gives the existing LLM the facts with numbered sources. No AI key is
needed on the server: the browser chat uses the user's own key, and the local
Ollama model writes the reply on the server.

- **Jina Search** finds the pages and **Jina Reader** reads any page that needs
  more text. One key from <https://jina.ai/api-key/> runs both; set
  `JINA_API_KEY` (the free key gives 10M tokens).
- `WEB_SEARCH_ENABLED=true` turns the feature on. It is on by default; with no
  `JINA_API_KEY` it stays off and chat works as before.

The modules live in `backend/web_research/`: `jina_search.py`,
`jina_reader.py`, `source_manager.py` and `research_agent.py`. `POST /research`
with `{"query": "..."}` returns the numbered sources and their page text. The
browser chat calls it for research questions and shows the source links under
the answer, the server agent has a `web_research` tool, and server chat uses
it for research tasks. In the chat box, the **Web** button turns web search on
for every message, even when the message has no research words.

## Deploy (frontend)

The UI is published as a static site on Freebuff Sites:

- Production: <https://jarvis-ui-clqyni.freebuff.site>
- Preview: <https://jarvis-ui-clqyni-preview.freebuff.site>

The published build calls `http://127.0.0.1:8080`, so it reaches only the
backend that runs on that computer. Put the site origins in
`JARVIS_PUBLIC_ORIGINS` in `backend\.env` so the backend accepts those calls
without the local token. The token stays out of the public build.

To publish a new build (site id and URLs are in `frontend/mina/site/site.json`):

```bat
cd frontend\mina
set VITE_API_URL=http://127.0.0.1:8080
set VITE_JARVIS_TOKEN=
npm run build
```

Then deploy `frontend/mina/deploy.json` (worker `site/worker.js`, assets `dist/`).

## TiDB Cloud database

The app can keep accounts and all user data in TiDB Cloud (MySQL compatible)
instead of the local SQLite file. Each account gets its own tables.

1. Create a free TiDB Cloud Serverless cluster and open **Connect**.
2. Copy the host, port (4000), user and password.
3. Set these env vars on Render (blueprint already lists them):
   `TIDB_HOST`, `TIDB_PORT=4000`, `TIDB_USER`, `TIDB_PASSWORD`,
   `TIDB_DATABASE=jarvis`.
4. Deploy. Tables are created on first start.

TLS is on by default. Set `TIDB_SSL=0` to turn it off (local MySQL only) or
`TIDB_SSL_CA` to a CA file path. Leave `TIDB_HOST` empty to use SQLite.

## Known limitations

- Replies are not streamed token-by-token; the UI shows a typing indicator.
- Voice needs the optional dependencies and a working microphone; without them
  the API reports voice as unavailable instead of crashing.
- The public deploy has a login page. Each account has private chats, memory and
  settings. Opening apps and PC stats work for every account, on the PC that runs
  the device agent. Screen, notifications, speaker and Telegram calls stay with
  the main account.
- Desktop automation (app launching, window control, TTS) is Windows-only.
