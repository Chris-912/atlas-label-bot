# Atlas Label Bot

Human-in-the-loop AI assistant for Atlas video segment labeling: paste segments, verify labels against video, auto-correct to Atlas standards, and copy results back.

## Features

- **Paste all segments** — Atlas UI or compact timestamp format
- **Correct labels (text only)** — rulebook auto-fix, preserves your paste layout
- **Correct with video** — precision observation → Atlas label → confidence score
- **Single segment lab** — upload one clip, analyze, review, save corrections
- **Rules in `/rules`** — versioned Atlas standards (v0.3.0)
- **Prompts in `/prompts`** — observer, final verifier, generator, critic

## Architecture

```
Video segment
    → Vision observer (action inventory, no final label)
    → Local label generator (Atlas rules)
    → Deterministic validator + local critic + auto-fix
    → Final output (label + CONFIDENCE)
```

Typically **1 vision API call per segment** in batch mode.

## Prerequisites

- Python 3.10+
- Node.js 18+
- FFmpeg (recommended for frame extraction)
- An AI API key (Google Gemini, Groq, OpenRouter, or OpenAI)

## Quick start

### 1. Clone and configure

```bash
git clone <your-repo-url>
cd atlas-label-bot
copy .env.example .env   # Windows
# cp .env.example .env   # macOS/Linux
```

Edit `.env` and set `AI_API_KEY`. **Never commit `.env`.**

### 2. Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --app-dir . --host 127.0.0.1 --port 8000
```

Health check: http://127.0.0.1:8000/api/health

### 3. Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173

### 4. Tests

```powershell
cd backend
pytest
```

## Usage

1. Paste your Atlas segment list (numbers, timestamps, labels)
2. Optionally attach the source video
3. Click **Correct labels** (text) or **Correct with video**
4. Review ~~original~~ → **corrected** per segment
5. **Copy corrected** — paste into Atlas

## Environment variables

See [`.env.example`](.env.example).

| Variable | Purpose |
|----------|---------|
| `AI_API_KEY` | Provider API key (mock mode if empty) |
| `AI_PROVIDER` | `google`, `groq`, `openrouter`, or `openai` |
| `AI_MODEL` | Model name for your provider |
| `VISION_MAX_FRAMES` | Frames sent per vision call |
| `VISION_MAX_TOKENS` | Max tokens per vision response |
| `RULES_IN_PROMPT` | Inject Atlas rulebook into AI prompts |
| `DATABASE_URL` | SQLite (default) or PostgreSQL |

## API endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/segments` | Upload segment video |
| POST | `/api/segments/{id}/analyze` | Full analysis pipeline |
| GET | `/api/segments/{id}` | Segment detail |
| POST | `/api/reviews` | Save human correction |
| POST | `/api/labels/correct` | Text-only batch correction |
| POST | `/api/batch/correct` | Video-verified batch correction |

## Project layout

```
atlas-label-bot/
├── backend/app/       # FastAPI, AI pipeline, validation
├── frontend/src/      # React review UI
├── rules/             # Atlas standards (JSON)
├── prompts/           # AI system prompts
├── test_videos/       # Local test clips (gitignored)
└── evaluation/        # Gold dataset / metrics (future)
```

## Security

- **Do not commit** `.env`, API keys, or task videos
- `.env` is gitignored; use `.env.example` as template
- Rotate any key that was ever pasted into chat or committed by mistake

## License

Private / internal use unless otherwise specified.
