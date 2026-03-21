#!/usr/bin/env python3
"""Final LME ingestion test using OpenRouter."""

import os
import json
import requests
import time
from pathlib import Path

# Config
os.environ["LME_SUMMARIZER_ENDPOINT"] = "https://openrouter.ai/api/v1"
os.environ["LME_SUMMARIZER_MODEL"] = "openrouter/anthropic/claude-haiku-4-5"
os.environ["LME_DB_DIR"] = "./lme_data"

# Start server
import subprocess
server = subprocess.Popen(
    ["python", "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "8772"],
    cwd=Path(__file__).parent,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
)
print("Waiting for server...")
time.sleep(6)

# Health
try:
    health = requests.get("http://127.0.0.1:8772/health", timeout=3)
    print("Health:", health.json())
except Exception as e:
    print("Server not responding:", e)
    server.terminate()
    raise

# Load demo session
with open('demo_session.json', 'r') as f:
    session = json.load(f)

# Ingest
print("\nIngesting with OpenRouter (Claude Haiku)...")
resp = requests.post("http://127.0.0.1:8772/ingest", json=session, timeout=60)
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
