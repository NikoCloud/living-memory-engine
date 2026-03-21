#!/usr/bin/env python3
"""Manual LME ingestion test — simulate summarizer output."""

import os
import json
import sqlite3
from pathlib import Path
from datetime import datetime

# Config
os.environ["LME_DB_DIR"] = "./lme_data_test_smoke"
db_path = Path(os.environ["LME_DB_DIR"]) / "lme.sqlite"

# Connect and reset DB for clean test
if db_path.exists():
    db_path.unlink()
conn = sqlite3.connect(db_path, check_same_thread=False)
conn.row_factory = sqlite3.Row
from backend.database import create_tables
create_tables(conn)

# Register character Aria
cur = conn.cursor()
cur.execute(
    "INSERT INTO characters (id, name, base_traits_json, current_deltas_json) VALUES (?, ?, ?, ?)",
    ("aria", "Aria", json.dumps({
        "warmth": 0.8, "confidence": 0.7, "formality": 0.4,
        "curiosity": 0.9, "enthusiasm": 0.85, "imagination": 0.75,
        "empathy": 0.8, "caution": 0.3
    }), json.dumps({}))
)
conn.commit()

# Simulated summary (what LLM would return)
summary = {
    "topics": ["fantasy roleplay", "character creation", "steampunk magic"],
    "emotional_tone": "excited",
    "key_phrases": ["so much fun", "fascinating blend", "can't wait"],
    "delta": {"warmth": 0.02, "enthusiasm": 0.03, "curiosity": 0.01},
    "suppress": {"caution": 0.4}  # dampen caution by 40% this session
}

# Simulate ingestion steps
character_id = "aria"
session_id = "demo_001"
topics = summary["topics"]
salience = 1.0  # first episode

# Insert episode
cur.execute(
    "INSERT INTO episodes (id, character_id, start_time, end_time, summary_json, salience, search_text) VALUES (?, ?, ?, ?, ?, ?, ?)",
    (
        session_id,
        character_id,
        "2026-03-21T12:00:00Z",
        "2026-03-21T12:05:00Z",
        json.dumps(summary),
        salience,
        " ".join(topics + [summary["emotional_tone"]] + summary["key_phrases"]).lower()
    )
)

# Insert topics
for topic in topics:
    cur.execute("INSERT INTO episode_topics (episode_id, topic) VALUES (?, ?)", (session_id, topic))

# Load current deltas
cur.execute("SELECT current_deltas_json FROM characters WHERE id = ?", (character_id,))
row = cur.fetchone()
current_deltas = json.loads(row["current_deltas_json"])

# Apply deltas
for trait, delta in summary["delta"].items():
    current_deltas[trait] = current_deltas.get(trait, 0.0) + delta

# Save updated deltas
cur.execute(
    "UPDATE characters SET current_deltas_json = ? WHERE id = ?",
    (json.dumps(current_deltas), character_id)
)

# Insert trait log (delta contribution only)
for trait, delta in summary["delta"].items():
    cur.execute(
        "INSERT INTO trait_log (character_id, trait_name, old_value, new_value, delta, episode_id, evidence) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (character_id, trait, 0.0, current_deltas[trait], delta, session_id,
         json.dumps({"topics": topics, "key_phrases": summary["key_phrases"]}))
    )

# Snapshot suppressants
cur.execute(
    "INSERT INTO suppress_snapshots (character_id, episode_id, suppress_json) VALUES (?, ?, ?)",
    (character_id, session_id, json.dumps(summary["suppress"]))
)

conn.commit()

# Get final effective traits
base_traits = {"warmth": 0.8, "confidence": 0.7, "formality": 0.4,
               "curiosity": 0.9, "enthusiasm": 0.85, "imagination": 0.75,
               "empathy": 0.8, "caution": 0.3}

effective = {}
suppress = summary["suppress"]
for trait, base in base_traits.items():
    delta = current_deltas.get(trait, 0.0)
    raw = base + delta
    factor = 1.0 - suppress.get(trait, 0.0)
    effective[trait] = round(raw * factor, 3)

print("=== MANUAL INGESTION SIMULATION ===")
print(f"Character: {character_id}")
print(f"Episode: {session_id}")
print(f"Summary: {summary}")
print(f"\nCurrent deltas: {current_deltas}")
print(f"\nEffective traits (base+deltas with suppress):")
for k, v in sorted(effective.items()):
    print(f"  {k}: {v}")

# Verify storage
cur.execute("SELECT COUNT(*) FROM episodes WHERE character_id = ?", (character_id,))
ep_count = cur.fetchone()[0]
print(f"\nEpisodes stored: {ep_count}")
cur.execute("SELECT * FROM characters WHERE id = ?", (character_id,))
char = dict(cur.fetchone())
print(f"Stored deltas: {json.loads(char['current_deltas_json'])}")

conn.close()
print("\nDone.")
