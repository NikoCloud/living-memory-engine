"""
LME v0.2 — Sentinel Daemon
Auto-restarts the LME engine if it crashes.
"""

import os
import subprocess
import time
import requests
from pathlib import Path

def check_health(url: str) -> bool:
    try:
        resp = requests.get(url, timeout=3)
        return resp.status_code == 200
    except:
        return False

def run_sentinel():
    base_dir = Path(__file__).parent.parent
    cmd = [
        "python", "-m", "uvicorn", "backend.main:app",
        "--host", "127.0.0.1", "--port", "8767"
    ]
    
    # Environment variables should be set externally
    print(f"LME Sentinel starting engine at http://127.0.0.1:8767")
    
    while True:
        if not check_health("http://127.0.0.1:8767/health"):
            print("LME engine down. Restarting...")
            proc = subprocess.Popen(cmd, cwd=base_dir)
            # Give it time to start
            time.sleep(10)
        else:
            time.sleep(30)

if __name__ == "__main__":
    run_sentinel()
