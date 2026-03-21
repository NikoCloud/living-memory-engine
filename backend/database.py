"""
LME Database Schema
-------------------
Multi-character SQLite with FTS5 for full-text search.
All tables scoped by character_id.
"""

import sqlite3
from pathlib import Path


SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

-- Characters registry
CREATE TABLE IF NOT EXISTS characters (
    id          TEXT PRIMARY KEY,          -- slug: "aria", "eve", "nyx"
    name        TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    config_path TEXT NOT NULL              -- path to fluid_core.yaml
);

-- Episodic log: one row per visit
CREATE TABLE IF NOT EXISTS visits (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    character_id    TEXT NOT NULL REFERENCES characters(id),
    started_at      TEXT NOT NULL,
    ended_at        TEXT NOT NULL,
    raw_summary     TEXT,                  -- LLM-generated visit summary
    emotional_tone  TEXT,                  -- extracted: positive/negative/mixed/neutral
    intensity       REAL DEFAULT 0.5,      -- 0.0-1.0, from summarizer
    topics          TEXT,                  -- comma-separated extracted topics
    key_expressions TEXT,                  -- notable phrases/callbacks
    amplified       INTEGER DEFAULT 0      -- 1 if user starred this visit
);

-- Salience scores: one row per (character, topic/fact)
CREATE TABLE IF NOT EXISTS salience_scores (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    character_id    TEXT NOT NULL REFERENCES characters(id),
    key             TEXT NOT NULL,         -- normalized topic/fact key
    raw_text        TEXT NOT NULL,         -- canonical text representation
    mention_count   INTEGER DEFAULT 1,
    first_seen      TEXT NOT NULL,
    last_mentioned  TEXT NOT NULL,
    score           REAL DEFAULT 0.0,      -- computed salience (0.0-1.0)
    decayed_at      TEXT,                  -- last decay calculation timestamp
    UNIQUE(character_id, key)
);

-- Character development log: audit trail for fluid core mutations
CREATE TABLE IF NOT EXISTS mutation_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    character_id    TEXT NOT NULL REFERENCES characters(id),
    timestamp       TEXT NOT NULL,
    parameter       TEXT NOT NULL,         -- e.g. "Personality.Stoic"
    tier            TEXT NOT NULL,         -- Ephemeral/Fluid/Solid/Bedrock
    old_value       TEXT,
    new_value       TEXT NOT NULL,
    evidence        TEXT NOT NULL,         -- summary of triggering evidence
    visit_count     INTEGER NOT NULL       -- how many visits triggered this
);

-- FTS5 virtual table over visits for topic search
CREATE VIRTUAL TABLE IF NOT EXISTS visits_fts USING fts5(
    raw_summary,
    topics,
    key_expressions,
    content='visits',
    content_rowid='id'
);

-- FTS5 triggers to keep visits_fts in sync
CREATE TRIGGER IF NOT EXISTS visits_ai AFTER INSERT ON visits BEGIN
    INSERT INTO visits_fts(rowid, raw_summary, topics, key_expressions)
    VALUES (new.id, new.raw_summary, new.topics, new.key_expressions);
END;

CREATE TRIGGER IF NOT EXISTS visits_ad AFTER DELETE ON visits BEGIN
    INSERT INTO visits_fts(visits_fts, rowid, raw_summary, topics, key_expressions)
    VALUES ('delete', old.id, old.raw_summary, old.topics, old.key_expressions);
END;

CREATE TRIGGER IF NOT EXISTS visits_au AFTER UPDATE ON visits BEGIN
    INSERT INTO visits_fts(visits_fts, rowid, raw_summary, topics, key_expressions)
    VALUES ('delete', old.id, old.raw_summary, old.topics, old.key_expressions);
    INSERT INTO visits_fts(rowid, raw_summary, topics, key_expressions)
    VALUES (new.id, new.raw_summary, new.topics, new.key_expressions);
END;
"""


def connect(db_path: str | Path) -> sqlite3.Connection:
    """Connect to LME database and ensure schema exists."""
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def get_character(conn: sqlite3.Connection, character_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM characters WHERE id = ?", (character_id,)
    ).fetchone()


def create_character(
    conn: sqlite3.Connection,
    character_id: str,
    name: str,
    config_path: str,
) -> None:
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn.execute(
        "INSERT OR IGNORE INTO characters (id, name, created_at, config_path) VALUES (?,?,?,?)",
        (character_id, name, now, config_path),
    )
    conn.commit()


def list_characters(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM characters ORDER BY name").fetchall()
