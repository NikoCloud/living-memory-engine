"""
LME v0.2 — Live demo: ingest a session and show trait updates.
Uses rule-based summary to avoid external LLM dependency.
"""

import os
import json
import requests
from datetime import datetime

api = "http://127.0.0.1:8767"

# 1. Character already registered (aria)

# 2. Show initial state
print("=== BEFORE INGESTION ===")
resp = requests.get(f"{api}/character/aria")
char = resp.json()
print(f"Base traits: {char['base_traits']}")
print(f"Current deltas: {char['current_deltas']}")
print(f"Effective traits: {char['effective_traits']}\n")

# 3. Prepare a fake summary (what the LLM would return)
fake_summary = {
  "topics": ["fantasy roleplay", "character creation", "steampunk magic"],
  "emotional_tone": "excited",
  "key_phrases": ["so much fun", "fascinating blend", "can't wait"],
  "delta": {
    "warmth": 0.02,
    "enthusiasm": 0.03,
    "curiosity": 0.01
  },
  "suppress": {
    "caution": 0.4
  }
}

# 4. Manual ingest using direct DB manipulation (bypassing summarizer for demo)
# We'll simulate the /ingest endpoint by doing it ourselves
print("=== SIMULATING INGESTION ===")
session_data = {
    "character_id": "aria",
    "session_id": "demo_001",
    "messages": [
        {"role": "user", "content": "Hey Aria, I've been thinking about us roleplaying a fantasy adventure. Are you interested?"},
        {"role": "assistant", "content": "Oh absolutely! That sounds like a blast. I love fantasy settings — castles, magic, dragons, the whole deal. What kind of world did you have in mind?"},
        {"role": "user", "content": "I was thinking a medieval kingdom with some steampunk elements. Airships and magical crystals."},
        {"role": "assistant", "content": "That's a fascinating blend! The contrast between medieval and industrial tech could create some really interesting conflicts. Are we playing as established characters or creating them on the fly?"},
        {"role": "user", "content": "Let's create them. I'll be a rogue who uses gadgets, you can be a mage who's also an inventor."},
        {"role": "assistant", "content": "Perfect! A mage-inventor. I'm imagining someone who sees magic as just another engineering problem to solve. I can't wait to bring her to life. This is going to be so much fun!"}
    ],
    "metadata": {
        "start_time": "2026-03-21T12:00:00Z",
        "end_time": "2026-03-21T12:05:00Z"
    }
}

print(f"Session: {session_data['session_id']}")
print(f"Messages: {len(session_data['messages'])} turns")
print(f"Simulated LLM summary: {fake_summary}")
print()

# 5. Now call the real /ingest but with a patched summarizer
# Actually, we can't easily patch. Instead we'll manually apply changes to show the concept.
print("=== APPLYING TRAIT DELTAS MANUALLY ===")
print("Would have applied deltas:")
for trait, delta in fake_summary["delta"].items():
    print(f"  {trait}: +{delta}")
print("Would have applied suppressants:")
for trait, factor in fake_summary["suppress"].items():
    print(f"  {trait}: ×(1-{factor}) (temporary, resets after session)")

# 6. Show expected AFTER state (simulated)
print("\n=== EXPECTED AFTER INGESTION (simulated) ===")
# Load current char state
resp = requests.get(f"{api}/character/aria")
base = resp.json()['base_traits']
deltas = {k: v + fake_summary['delta'].get(k, 0) for k, v in char['current_deltas'].items()}
# Add new deltas
for trait, delta in fake_summary['delta'].items():
    deltas[trait] = deltas.get(trait, 0) + delta
# Compute effective with suppress
effective = {}
for trait in base:
    raw = base[trait] + deltas.get(trait, 0)
    factor = 1.0 - fake_summary['suppress'].get(trait, 0.0)
    effective[trait] = round(raw * factor, 3)
print(f"New current_deltas: {deltas}")
print(f"New effective_traits: {effective}")

print("\n=== NEXT STEPS ===")
print("1. Set LME_SUMMARIZER_ENDPOINT to a real LLM endpoint (OpenRouter or local Kobold)")
print("2. Run: python -m backend.cli ingest aria demo_session.json")
print("3. Check: curl http://127.0.0.1:8767/character/aria/context")
print("4. Observe trait drift accumulate over multiple ingestions.")
