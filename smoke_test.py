#!/usr/bin/env python3
"""Single-shot LME ingestion test with correct configuration."""

import os
import json
import requests
import time
from pathlib import Path

# Config
os.environ["LME_SUMMARIZER_ENDPOINT"] = "http://100.67.149.111:5001/v1"
os.environ["LME_SUMMARIZER_MODEL"] = "qwen3-14b"
os.environ["LME_DB_DIR"] = "./lme_data"

# Start server in background
import subprocess
server = subprocess.Popen(
    ["python", "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "8771"],
    cwd=Path(__file__).parent,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
)
print("Waiting for server to start...")
time.sleep(6)

# Ping health
try:
    health = requests.get("http://127.0.0.1:8771/health", timeout=3)
    print("Health:", health.json())
except Exception as e:
    print("Server not responding:", e)
    server.terminate()
    raise

# Load demo session
with open('demo_session.json', 'r') as f:
    session = json.load(f)

# Ensure character_id present
if 'character_id' not in session:
    session['character_id'] = 'aria'

# Ingest
print("\nIngesting session...")
resp = requests.post("http://127.0.0.1:8771/ingest", json=session, timeout=30)
print("Status:", resp.status_code)
print("Response:", resp.json() if resp.ok else resp.text)

# Cleanup
server.terminate()
server.wait(timeout=5)
print("\nServer stopped.")
