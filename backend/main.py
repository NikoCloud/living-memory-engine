"""
LME FastAPI — Main Application
--------------------------------
Minimal endpoints for v0.1:
  POST /characters                  - register a character
  GET  /characters                  - list characters
  POST /visits/ingest               - ingest a completed visit
  GET  /characters/{id}/context     - get context packet for LLM injection
  GET  /characters/{id}/salience    - inspect salience scores
  GET  /characters/{id}/core        - read fluid core YAML
  POST /characters/{id}/amplify/{visit_id}  - star a visit
  POST /admin/decay                 - run decay on all characters
"""

import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse

from .database import connect, create_character, list_characters, get_character
from .fluid_core import initialize_character, read_core, get_summary, check_and_apply_mutations
from .models import LMEConfig, Character, VisitIngestion, ContextPacket
from .salience import update_salience, get_top_salience, run_decay
from .summarizer import summarize_visit

# Load config from env
config = LMEConfig(
    db_path=os.getenv("LME_DB_PATH", "./lme.sqlite"),
    characters_dir=os.getenv("LME_CHARACTERS_DIR", "./characters"),
    decay_factor=float(os.getenv("LME_DECAY_FACTOR", "0.05")),
    consolidation_window_days=int(os.getenv("LME_WINDOW_DAYS", "90")),
    token_budget=int(os.getenv("LME_TOKEN_BUDGET", "1200")),
    summarizer_base_url=os.getenv("LME_SUMMARIZER_URL", "http://localhost:5001/v1"),
    summarizer_api_key=os.getenv("LME_SUMMARIZER_KEY", "none"),
    summarizer_model=os.getenv("LME_SUMMARIZER_MODEL", "default"),
    emotional_weighting=os.getenv("LME_EMOTIONAL_WEIGHTING", "false").lower() == "true",
)

db_conn = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global db_conn
    Path(config.characters_dir).mkdir(parents=True, exist_ok=True)
    db_conn = connect(config.db_path)
    yield
    if db_conn:
        db_conn.close()


app = FastAPI(
    title="Living Memory Engine",
    version="0.1.0",
    description="Persistent, evolving character memory. Salience emerges through recurrence.",
    lifespan=lifespan,
)


@app.get("/health")
def health():
    return {"status": "ok", "version": "0.1.0"}


@app.post("/characters", response_model=Character)
def register_character(character_id: str, name: str):
    """Register a new character. Creates directory and default fluid core."""
    if get_character(db_conn, character_id):
        raise HTTPException(status_code=409, detail="Character already exists")
    core_path = initialize_character(config, character_id, name)
    create_character(db_conn, character_id, name, str(core_path))
    return Character(id=character_id, name=name, config_path=str(core_path))


@app.get("/characters")
def list_all_characters():
    rows = list_characters(db_conn)
    return [dict(r) for r in rows]


@app.post("/visits/ingest")
async def ingest_visit(visit: VisitIngestion):
    """Ingest a completed visit: summarize, score salience, check mutations."""
    char = get_character(db_conn, visit.character_id)
    if not char:
        raise HTTPException(status_code=404, detail="Character not found")

    char_name = char["name"]

    # 1. Summarize
    summary_data = await summarize_visit(char_name, visit.transcript, config)

    # 2. Store visit
    db_conn.execute(
        """INSERT INTO visits
           (character_id, started_at, ended_at, raw_summary, emotional_tone,
            intensity, topics, key_expressions, amplified)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (
            visit.character_id,
            visit.started_at,
            visit.ended_at,
            summary_data["summary"],
            summary_data["emotional_tone"],
            summary_data["intensity"],
            ", ".join(summary_data["topics"]),
            ", ".join(summary_data["key_expressions"]),
            1 if visit.amplified else 0,
        )
    )
    db_conn.commit()

    # 3. Update salience
    update_salience(
        db_conn,
        visit.character_id,
        summary_data["topics"],
        config,
        amplified=visit.amplified,
        intensity=summary_data["intensity"],
    )

    # 4. Check mutations
    top = get_top_salience(db_conn, visit.character_id, limit=20)
    mutations = check_and_apply_mutations(
        db_conn, config, visit.character_id, top, summary_data["summary"]
    )

    return {
        "status": "ok",
        "summary": summary_data["summary"],
        "topics_scored": len(summary_data["topics"]),
        "mutations_applied": len(mutations),
        "mutations": [m.model_dump() for m in mutations],
    }


@app.get("/characters/{character_id}/context", response_model=ContextPacket)
def get_context(character_id: str, top_n: int = 10, recent_n: int = 3):
    """Assemble the context packet for LLM injection."""
    char = get_character(db_conn, character_id)
    if not char:
        raise HTTPException(status_code=404, detail="Character not found")

    # Fluid core summary
    summary = get_summary(config, character_id)

    # Recent visits
    rows = db_conn.execute(
        """SELECT raw_summary FROM visits
           WHERE character_id=? AND raw_summary IS NOT NULL
           ORDER BY ended_at DESC LIMIT ?""",
        (character_id, recent_n)
    ).fetchall()
    recent = [r["raw_summary"] for r in rows]

    # Top salience
    top = get_top_salience(db_conn, character_id, limit=top_n)

    # Rough token estimate (4 chars per token)
    total_text = summary + " ".join(recent)
    token_est = len(total_text) // 4

    return ContextPacket(
        character_id=character_id,
        fluid_core_summary=summary,
        recent_visits=recent,
        top_salience=top,
        token_estimate=token_est,
    )


@app.get("/characters/{character_id}/salience")
def get_salience(character_id: str, limit: int = 20, min_score: float = 0.0):
    """Inspect salience scores for a character."""
    char = get_character(db_conn, character_id)
    if not char:
        raise HTTPException(status_code=404, detail="Character not found")
    top = get_top_salience(db_conn, character_id, limit=limit, min_score=min_score)
    return {"character_id": character_id, "entries": [e.model_dump() for e in top]}


@app.get("/characters/{character_id}/core", response_class=PlainTextResponse)
def get_fluid_core(character_id: str):
    """Return raw YAML fluid core for inspection."""
    char = get_character(db_conn, character_id)
    if not char:
        raise HTTPException(status_code=404, detail="Character not found")
    core_path = Path(char["config_path"])
    if not core_path.exists():
        return "# No fluid core found"
    return core_path.read_text(encoding="utf-8")


@app.post("/characters/{character_id}/amplify/{visit_id}")
def amplify_visit(character_id: str, visit_id: int):
    """Star a visit — immediately boosts salience of its topics."""
    char = get_character(db_conn, character_id)
    if not char:
        raise HTTPException(status_code=404, detail="Character not found")

    visit = db_conn.execute(
        "SELECT * FROM visits WHERE id=? AND character_id=?",
        (visit_id, character_id)
    ).fetchone()
    if not visit:
        raise HTTPException(status_code=404, detail="Visit not found")

    db_conn.execute(
        "UPDATE visits SET amplified=1 WHERE id=?", (visit_id,)
    )
    db_conn.commit()

    topics = [t.strip() for t in (visit["topics"] or "").split(",") if t.strip()]
    update_salience(
        db_conn, character_id, topics, config,
        amplified=True, intensity=visit["intensity"] or 0.5
    )

    return {"status": "ok", "visit_id": visit_id, "topics_amplified": topics}


@app.post("/admin/decay")
def admin_decay():
    """Run salience decay on all characters."""
    chars = list_characters(db_conn)
    results = {}
    for char in chars:
        n = run_decay(db_conn, char["id"], config)
        results[char["id"]] = n
    return {"status": "ok", "updated": results}
