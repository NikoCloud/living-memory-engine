import requests
api = "http://127.0.0.1:8767"
try:
    with open('test_session.json', 'r') as f:
        data = {"character_id": "test_char", "session_id": "test_session_001", "messages": data["messages"], "metadata": data["metadata"]}
    # Actually need to load json first
except: pass

Better: use this script:
