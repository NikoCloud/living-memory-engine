#!/usr/bin/env python3
"""Final LME ingestion test using OpenRouter GPT-5.4 Mini."""

import os
import json
import requests
import time
from pathlib import Path

# Load OpenRouter key from OpenClaw config
config_path = Path(r"C:/Users/mizua/.openclaw/openclaw.json")
with open(config_path) as f:
    cfg = json.load(f)
api_key = cfg["models"]["providers"]["openrouter"]["apiKey"]

# Config — set BEFORE importing backend
os.environ["LME_SUMMARIZER_ENDPOINT"] = "https://openrouter.ai/api/v1"
os.environ["LME_SUMMARIZER_MODEL"] = "openai/gpt-5.4-mini"
os.environ["LME_DB_DIR"] = "./lme_data"
os.environ["OPENROUTER_API_KEY"] = api_key

# Start server
import subprocess
server = subprocess.Popen(
    ["python", "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "8773"],
    cwd=Path(__file__).parent,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
)
print("Waiting for server...")
time.sleep(6)

# Health
try:
    health = requests.get("http://127.0.0.1:8773/health", timeout=3)
    print("Health:", health.json())
except Exception as e:
    print("Server not responding:", e)
    server.terminate()
    raise

# Load demo session
with open('demo_session.json', 'r') as f:
    session = json.load(f)

# Ingest
print("\nIngesting with OpenRouter GPT-5.4 Mini...")
headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
# (Skip manual summarizer — just test full pipeline)

# Full ingest via API
resp = requests.post("http://127.0.0.1:8773/ingest", json=session, timeout=60)
print("\nAPI response:")
print("Status:", resp.status_code)
if resp.ok:
    result = resp.json()
    print("Episode:", result.get("episode_id"))
    print("Salience:", result.get("salience"))
    print("Effective traits:")
    for k, v in sorted(result.get("effective_traits", {}).items()):
        print(f"  {k}: {v:.3f}")
else:
    print("Error:", resp.text)

# Cleanup
server.terminate()
server.wait(timeout=5)
print("\nServer stopped.")
