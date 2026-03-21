"""
LME v0.2 — FastAPI main application
"""

import os
import threading
from datetime import datetime
from typing import Dict, List, Optional
from pathlib import Path

import json as json_mod
import requests
from fastapi import FastAPI, HTTPException, BackgroundTasks
from pydantic import BaseModel

from .config import Config
from .database import connect, create_tables
from .fluid_core import FluidCore
from .summarizer import Summarizer, get_summarizer_from_env

# --- Pydantic models ---

class IngestRequest(BaseModel):
    character_id: str
    session_id: str
    messages: List[Dict[str, str]]
    metadata: Dict[str, str]


class ForgetRequest(BaseModel):
    character_id: str
    episode_id: Optional[str] = None
    query: Optional[str] = None
    rollback_deltas: bool = True


# --- Globals ---

config = Config()
config.validate()

db_path = Path(config.db_dir) / "lme.sqlite"
conn = connect(db_path)
create_tables(conn)

summarizer = get_summarizer_from_env()

# per-character locks to serialize writes
locks: Dict[str, threading.Lock] = {}

app = FastAPI(title="Living Memory Engine", version="0.2.0")


def get_lock(char_id: str) -> threading.Lock:
    if char_id not in locks:
        locks[char_id] = threading.Lock()
    return locks[char_id]


# --- Routes ---

@app.get("/health")
def health():
    return {"status": "ok", "version": "0.2.0", "db": str(db_path)}


@app.post("/ingest")
def ingest(req: IngestRequest, background_tasks: BackgroundTasks):
    """Ingest a full conversation session as one episode."""
    lock = get_lock(req.character_id)
    if not lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Another ingestion is already in progress for this character")

    try:
        cur = conn.cursor()
        # SQLite starts transaction implicitly on first DML; no explicit BEGIN needed

        # Load or create character
        cur.execute("SELECT id, base_traits_json, current_deltas_json FROM characters WHERE id = ?", (req.character_id,))
        row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Character not found")
        char_id, base_json, deltas_json = row["id"], row["base_traits_json"], row["current_deltas_json"]

        fluid = FluidCore.load(char_id, base_json, deltas_json)

        # Summarize
        try:
            summary = summarizer.summarize(req.messages, req.metadata)
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"Summarizer failed: {e}")

        # Compute recurrence salience: count prior episodes sharing at least one topic
        topics = summary.get("topics", [])
        if topics:
            placeholders = ",".join("?" * len(topics))
            query = f"""
                SELECT COUNT(DISTINCT ep.id) as cnt
                FROM episode_topics et
                JOIN episodes ep ON et.episode_id = ep.id
                WHERE et.topic IN ({placeholders}) AND ep.character_id = ?
            """
            cur.execute(query, topics + [char_id])
            recurrence_count = cur.fetchone()["cnt"] or 0
        else:
            recurrence_count = 0
        salience = 1.0 + 0.1 * recurrence_count

        # Insert episode
        episode_id = req.session_id
        summary_json = json_mod.dumps(summary)
        search_text = " ".join(topics + [summary.get("emotional_tone", "")] + summary.get("key_phrases", [])).lower()

        cur.execute(
            """
            INSERT INTO episodes (id, character_id, start_time, end_time, summary_json, salience, search_text)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                episode_id,
                char_id,
                req.metadata.get("start_time", datetime.utcnow().isoformat()),
                req.metadata.get("end_time", datetime.utcnow().isoformat()),
                summary_json,
                salience,
                search_text,
            )
        )

        # Insert topics
        for topic in topics:
            cur.execute("INSERT INTO episode_topics (episode_id, topic) VALUES (?, ?)", (episode_id, topic))

        # Apply trait deltas and suppression
        for trait, delta in summary.get("delta", {}).items():
            fluid.apply_delta(trait, delta, max_delta=config.max_delta_per_visit)
        for trait, factor in summary.get("suppress", {}).items():
            fluid.set_suppress(trait, factor)

        # Log trait changes
        for trait, new_delta in fluid.current_deltas.items():
            delta_val = summary.get("delta", {}).get(trait, 0.0)
            cur.execute(
                "INSERT INTO trait_log (character_id, trait_name, old_value, new_value, delta, episode_id, evidence) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    char_id,
                    trait,
                    0.0,
                    new_delta,
                    delta_val,
                    episode_id,
                    json_mod.dumps({"topics": topics, "key_phrases": summary.get("key_phrases", [])})
                )
            )

        # Snapshot suppressants for this episode (before reset)
        cur.execute(
            "INSERT INTO suppress_snapshots (character_id, episode_id, suppress_json) VALUES (?, ?, ?)",
            (char_id, episode_id, json_mod.dumps(fluid.suppress))
        )

        # Reset suppressants for next episode (in-memory; not persisted)
        fluid.reset_suppress()

        # Update character deltas
        new_deltas_json = json_mod.dumps(fluid.to_persist()["current_deltas"])
        cur.execute(
            "UPDATE characters SET current_deltas_json = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (new_deltas_json, char_id)
        )

        conn.commit()

        return {
            "episode_id": episode_id,
            "salience": salience,
            "effective_traits": fluid.compute_effective()
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        lock.release()


@app.post("/lme-forget")
def forget(req: ForgetRequest, background_tasks: BackgroundTasks):
    """Reduce salience of matching episodes and optionally rollback trait deltas."""
    lock = get_lock(req.character_id)
    if not lock.acquire(blocking=True, timeout=10):
        raise HTTPException(status_code=409, detail="Could not acquire lock for character")

    try:
        cur = conn.cursor()
        cur.execute("BEGIN")

        # Find target episodes
        if req.episode_id:
            cur.execute(
                "SELECT id, salience FROM episodes WHERE id = ? AND character_id = ?",
                (req.episode_id, req.character_id)
            )
            rows = [dict(row) for row in cur.fetchall()]
        elif req.query:
            pattern = f"%{req.query.lower()}%"
            cur.execute(
                "SELECT id, salience FROM episodes WHERE character_id = ? AND search_text LIKE ?",
                (req.character_id, pattern)
            )
            rows = [dict(row) for row in cur.fetchall()]
        else:
            raise HTTPException(status_code=400, detail="Must provide episode_id or query")

        if not rows:
            raise HTTPException(status_code=404, detail="No matching episodes found")

        # Rollback deltas if requested
        if req.rollback_deltas:
            episode_ids = [r["id"] for r in rows]
            placeholders = ",".join("?" * len(episode_ids))
            cur.execute(
                f"SELECT trait_name, SUM(delta) as total_delta FROM trait_log WHERE episode_id IN ({placeholders}) GROUP BY trait_name",
                episode_ids
            )
            delta_rows = cur.fetchall()
            
            cur.execute("SELECT current_deltas_json FROM characters WHERE id = ?", (req.character_id,))
            char_row = cur.fetchone()
            current_deltas = json_mod.loads(char_row["current_deltas_json"])
            
            for row in delta_rows:
                trait = row["trait_name"]
                total_delta = row["total_delta"]
                current_deltas[trait] = current_deltas.get(trait, 0.0) - total_delta
                
            cur.execute(
                "UPDATE characters SET current_deltas_json = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (json_mod.dumps(current_deltas), req.character_id)
            )

        # Reduce salience (set to very low)
        for ep in rows:
            cur.execute("UPDATE episodes SET salience = 0.0 WHERE id = ?", (ep["id"],))

        conn.commit()
        return {"forgotten_episodes": len(rows), "rollback_applied": req.rollback_deltas}
    finally:
        lock.release()


@app.post("/admin/decay")
def admin_decay(background_tasks: BackgroundTasks):
    """Nightly decay: reduce salience of all episodes by factor."""
    if not config.decay_enabled:
        raise HTTPException(status_code=403, detail="Decay disabled")
    cur = conn.cursor()
    cur.execute("SELECT id, salience FROM episodes")
    rows = cur.fetchall()
    count = 0
    for row in rows:
        new_salience = row["salience"] * config.decay_salience_factor
        if new_salience < 0.01:
            new_salience = 0.0
        cur.execute("UPDATE episodes SET salience = ? WHERE id = ?", (new_salience, row["id"]))
        count += 1
    conn.commit()
    return {"updated_episodes": count, "factor": config.decay_salience_factor}


# --- Character management endpoints ---

@app.get("/characters")
def list_characters():
    cur = conn.cursor()
    cur.execute("SELECT id, name FROM characters")
    rows = cur.fetchall()
    return [{"id": r["id"], "name": r["name"]} for r in rows]

@app.post("/character/register")
def register_character(req: dict):
    cur = conn.cursor()
    cur.execute("SELECT id FROM characters WHERE id = ?", (req["id"],))
    if cur.fetchone():
        raise HTTPException(status_code=409, detail="Character already exists")
    cur.execute(
        "INSERT INTO characters (id, name, base_traits_json, current_deltas_json) VALUES (?, ?, ?, ?)",
        (
            req["id"],
            req.get("name", req["id"]),
            json_mod.dumps(req["base_traits"]),
            json_mod.dumps(req.get("current_deltas", {}))
        )
    )
    conn.commit()
    return {"status": "registered", "character_id": req["id"]}

@app.get("/character/{character_id}")
def get_character(character_id: str):
    cur = conn.cursor()
    cur.execute("SELECT base_traits_json, current_deltas_json FROM characters WHERE id = ?", (character_id,))
    row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Character not found")
    fluid = FluidCore.load(character_id, row["base_traits_json"], row["current_deltas_json"])
    return {
        "character_id": character_id,
        "base_traits": fluid.base_traits,
        "current_deltas": fluid.current_deltas,
        "effective_traits": fluid.compute_effective()
    }

@app.get("/character/{character_id}/traits")
def get_traits(character_id: str):
    cur = conn.cursor()
    cur.execute("SELECT base_traits_json, current_deltas_json FROM characters WHERE id = ?", (character_id,))
    row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Character not found")
    fluid = FluidCore.load(character_id, row["base_traits_json"], row["current_deltas_json"])
    return {"character_id": character_id, "effective_traits": fluid.compute_effective()}

@app.get("/character/{character_id}/context")
def get_context(character_id: str, limit: int = 5):
    cur = conn.cursor()
    cur.execute("SELECT base_traits_json, current_deltas_json FROM characters WHERE id = ?", (character_id,))
    row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Character not found")
    fluid = FluidCore.load(character_id, row["base_traits_json"], row["current_deltas_json"])
    
    cur.execute(
        "SELECT id, start_time, salience, summary_json FROM episodes WHERE character_id = ? ORDER BY created_at DESC LIMIT ?",
        (character_id, limit)
    )
    episodes = []
    for r in cur.fetchall():
        ep = dict(r)
        ep["summary"] = json_mod.loads(ep["summary_json"])
        del ep["summary_json"]
        episodes.append(ep)
    return {
        "character_id": character_id,
        "effective_traits": fluid.compute_effective(),
        "recent_episodes": episodes
    }


# --- Startup ---

@app.on_event("startup")
def startup():
    pass
