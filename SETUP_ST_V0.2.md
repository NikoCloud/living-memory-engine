# LME v0.2 — SillyTavern Setup & Testing Guide

**Status:** Backend-only. ST hook integration is v0.3 (not yet implemented). You can test the ingestion pipeline manually via CLI or API.

---

## Prerequisites

- Python 3.11+
- Git
- Access to an OpenAI-compatible LLM endpoint for summarization (e.g., KoboldCPP, OpenRouter, local model)
- Port 8767 available

---

## Step 1: Clone & Install

```bash
cd C:/Users/mizua/clawd
git clone https://github.com/NikoCloud/living-memory-engine lme-review
cd lme-review
python -m venv .venv
.venv\Scripts\activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

---

## Step 2: Configure Environment

Set these variables **before** starting the server:

```bash
# Required: Summarizer endpoint (OpenAI-compatible)
set LME_SUMMARIZER_ENDPOINT=http://localhost:5001/v1
set LME_SUMMARIZER_MODEL=qwen3-14b  # or whatever model is loaded

# Optional: Directories (defaults shown)
set LME_DB_DIR=./lme_data
set LME_CHARACTERS_DIR=./characters

# Optional: Decay (default disabled)
set LME_DECAY_ENABLED=false
```

Replace `http://localhost:5001/v1` with your actual summarizer endpoint. If using OpenRouter, use `https://openrouter.ai/api/v1`.

---

## Step 3: Start the Engine

```bash
uvicorn backend.main:app --host 127.0.0.1 --port 8767
```

You should see:
```
INFO:     Uvicorn running on http://127.0.0.1:8767
```

Verify health:
```bash
curl http://127.0.0.1:8767/health
# Expected: {"status":"ok","version":"0.2.0","db":"..."}
```

---

## Step 4: Register a Character

Your character card should have a `base_traits` section. Example `aria.yaml`:

```yaml
base_traits:
  warmth: 0.8
  confidence: 0.7
  formality: 0.4
  curiosity: 0.6
  enthusiasm: 0.9
```

Register via CLI:

```bash
python -m backend.cli characters register aria characters/aria.yaml
```

Or via API:

```bash
curl -X POST http://127.0.0.1:8767/character/register \
  -H "Content-Type: application/json" \
  -d '{"id":"aria","name":"Aria","base_traits":{"warmth":0.8,"confidence":0.7}}'
```

Verify:

```bash
curl http://127.0.0.1:8767/character/aria
# Returns base_traits, current_deltas (empty), effective_traits (equals base)
```

---

## Step 5: Ingest a Session

Create a session JSON file (`test_session.json`):

```json
{
  "session_id": "test_001",
  "messages": [
    {"role": "user", "content": "Hello Aria!"},
    {"role": "assistant", "content": "Hi there! Great to see you. How's your day going?"},
    {"role": "user", "content": "Pretty good. Excited about the weekend."},
    {"role": "assistant", "content": "Nice! Anything fun planned?"}
  ],
  "metadata": {
    "start_time": "2026-03-21T11:00:00Z",
    "end_time": "2026-03-21T11:05:00Z"
  }
}
```

**Option A: CLI ingest**

```bash
python -m backend.cli ingest aria test_session.json
```

**Option B: Direct API call**

```bash
curl -X POST http://127.0.0.1:8767/ingest \
  -H "Content-Type: application/json" \
  -d @test_session.json
```

Expected response (200 OK):
```json
{
  "episode_id": "test_001",
  "salience": 1.0,
  "effective_traits": {"warmth":0.82,"confidence":0.71,...}
}
```

**Note:** The actual LLM summarizer must be reachable at `LME_SUMMARIZER_ENDPOINT`. If it's not set or unreachable, the ingest will fail with 502.

---

## Step 6: Run the Live Demo (Optional)

A demonstration script is provided that shows the full trait mutation effect:

```bash
python demo_manual.py
```

It will:
- Show Aria's initial traits
- Simulate a summarizer output
- Display expected delta application
- Show resulting effective traits

For a real ingestion using the actual summarizer, ensure your endpoint is running and then:

```bash
python -m backend.cli ingest aria demo_session.json
curl http://127.0.0.1:8767/character/aria/context
```

---

## Step 6: Verify Memory

Check character context:

```bash
curl http://127.0.0.1:8767/character/aria/context?limit=5
```

You should see an array `recent_episodes` with your ingested session. Salience may be `1.0` (first episode) or higher if topics recur.

Check traits:

```bash
curl http://127.0.0.1:8767/character/aria/traits
```

Deltas from the summarizer will be reflected in `effective_traits`.

---

## Step 7: Manual Forgetting (Optional)

```bash
curl -X POST http://127.0.0.1:8767/lme-forget \
  -H "Content-Type: application/json" \
  -d '{"character_id":"aria","query":"weekend","rollback_deltas":true}'
```

This sets salience of matching episodes to 0 and subtracts their trait deltas.

---

## What's Next (v0.3)

When the ST hook is ready, you'll:

1. Install the LME extension in SillyTavern (`extensions/lme/`)
2. Configure the extension with LME API URL (`http://localhost:8767`)
3. Enable per-character LME integration in ST character card (add `lme_character_id`)
4. ST will automatically call `/ingest` at session end and inject `summary` + `effective_traits` into the prompt.

For now, manual CLI/API testing is sufficient.

---

## Troubleshooting

- **Summarizer fails**: Check `LME_SUMMARIZER_ENDPOINT` is reachable and returns OpenAI-compatible responses.
- **Port already in use**: Kill any existing LME process or change port in command.
- **Character not found**: Ensure you registered it first.
- **Concurrent ingest error**: Only one session per character at a time. Close other ST instances.

---

**LME v0.2 is backend-only. ST integration coming in v0.3.**
