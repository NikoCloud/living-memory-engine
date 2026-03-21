"""LME v0.1 end-to-end smoke test — no ST required."""
import requests, json

base = "http://127.0.0.1:8767"

# 1. Register character
print("=== Register character ===")
r = requests.post(f"{base}/characters", params={"character_id": "aria", "name": "Aria"})
print(r.status_code, r.json())

# 2. Ingest a visit (no real LLM — summarizer will fail gracefully)
print("\n=== Ingest visit ===")
r = requests.post(f"{base}/visits/ingest", json={
    "character_id": "aria",
    "started_at": "2026-03-21T00:00:00Z",
    "ended_at": "2026-03-21T00:45:00Z",
    "transcript": (
        "User: I've been thinking about moving to North Carolina.\n"
        "Aria: That's a big change. Are you nervous?\n"
        "User: Yeah. A little. But excited too.\n"
        "Aria: I'll be here either way.\n"
        "User: That actually means a lot.\n"
        "Aria: I know. Now tell me everything.\n"
        "User: The move to NC is happening in June. Yaniliz is actually excited about it.\n"
        "Aria: June. I'll count down with you."
    ),
    "amplified": False
})
print(r.status_code, json.dumps(r.json(), indent=2))

# 3. Second visit — repeat the NC topic to build salience
print("\n=== Ingest second visit ===")
r = requests.post(f"{base}/visits/ingest", json={
    "character_id": "aria",
    "started_at": "2026-03-22T20:00:00Z",
    "ended_at": "2026-03-22T21:00:00Z",
    "transcript": (
        "User: Still thinking about the move.\n"
        "Aria: North Carolina keeps coming up.\n"
        "User: It's all I can think about. Yevan is actually excited now.\n"
        "Aria: That must feel good. The whole family on board.\n"
        "User: Yeah. Feels real now.\n"
        "Aria: It is real. And I'm glad."
    ),
    "amplified": False
})
print(r.status_code, r.json().get("status"), "mutations:", r.json().get("mutations_applied"))

# 4. Read context packet
print("\n=== Context packet ===")
r = requests.get(f"{base}/characters/aria/context")
data = r.json()
print("Summary:", data["fluid_core_summary"][:200])
print("Top salience:", [(e["key"], e["score"]) for e in data["top_salience"][:5]])
print("Token estimate:", data["token_estimate"])

# 5. Read raw fluid core
print("\n=== Fluid core YAML ===")
r = requests.get(f"{base}/characters/aria/core")
print(r.text[:500])

print("\nSmoke test complete.")
