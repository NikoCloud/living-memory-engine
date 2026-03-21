import requests
api = "http://127.0.0.1:8767"

# Register a test character
resp = requests.post(f"{api}/character/register", json={
    "id": "test_char",
    "name": "Test Character",
    "base_traits": {"warmth": 0.5, "confidence": 0.6}
})
print("Register:", resp.status_code, resp.json())

# Get character
resp = requests.get(f"{api}/character/test_char")
print("Get character:", resp.status_code, resp.json())

# Get context (should be no episodes)
resp = requests.get(f"{api}/character/test_char/context")
print("Context:", resp.status_code, resp.json())
