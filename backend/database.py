"""
LME v0.2 — Database schema (SQLite)
"""

import sqlite3
from pathlib import Path
from typing import Optional


def connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def create_tables(conn: sqlite3.Connection):
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS characters (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            base_traits_json TEXT NOT NULL,
            current_deltas_json TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS episodes (
            id TEXT PRIMARY KEY,               -- session_id from ST
            character_id TEXT NOT NULL,
            start_time TIMESTAMP NOT NULL,
            end_time TIMESTAMP NOT NULL,
            summary_json TEXT NOT NULL,        -- full structured summary
            salience REAL NOT NULL,            -- initial salience (from recurrence)
            search_text TEXT,                  -- concatenated topics/tone/phrases
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (character_id) REFERENCES characters(id),
            UNIQUE(character_id, id)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS episode_topics (
            episode_id TEXT NOT NULL,
            topic TEXT NOT NULL,
            PRIMARY KEY (episode_id, topic),
            FOREIGN KEY (episode_id) REFERENCES episodes(id) ON DELETE CASCADE
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS trait_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            character_id TEXT NOT NULL,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            trait_name TEXT NOT NULL,
            old_value REAL NOT NULL,
            new_value REAL NOT NULL,
            delta REAL NOT NULL,
            episode_id TEXT,
            evidence TEXT,
            FOREIGN KEY (character_id) REFERENCES characters(id),
            FOREIGN KEY (episode_id) REFERENCES episodes(id)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS suppress_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            character_id TEXT NOT NULL,
            episode_id TEXT NOT NULL,
            suppress_json TEXT NOT NULL,       -- {"trait": factor}
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (character_id) REFERENCES characters(id),
            FOREIGN KEY (episode_id) REFERENCES episodes(id)
        )
        """
    )
    # Indexes
    conn.execute("CREATE INDEX IF NOT EXISTS idx_episodes_char ON episodes(character_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_episodes_salience ON episodes(salience DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_episode_topics_topic ON episode_topics(topic)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_trait_log_char ON trait_log(character_id)")
    conn.commit()
