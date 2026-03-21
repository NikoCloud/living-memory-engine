"""
LME Salience Scorer
--------------------
Pure recurrence with exponential decay. No magic.

Score formula:
    base = mention_count / (1 + decay_factor * days_since_last_mention)
    if emotional_weighting enabled:
        score = base * intensity_multiplier
    score is clamped to [0.0, 1.0] after normalization across all entries.

The K variable (consolidation_window_days) controls how far back we look
when counting recurrences for threshold gating.
"""

import sqlite3
import math
from datetime import datetime, timezone
from typing import Optional

from .models import SalienceEntry, LMEConfig


def _days_since(last_mentioned: str) -> float:
    """Days elapsed since last_mentioned (ISO8601 string)."""
    try:
        last = datetime.fromisoformat(last_mentioned)
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        delta = datetime.now(timezone.utc) - last
        return max(0.0, delta.total_seconds() / 86400)
    except Exception:
        return 0.0


def compute_score(
    mention_count: int,
    last_mentioned: str,
    decay_factor: float = 0.05,
    intensity: float = 1.0,
    emotional_weighting: bool = False,
) -> float:
    """Compute salience score for a single entry."""
    days = _days_since(last_mentioned)
    base = mention_count / (1 + decay_factor * days)
    if emotional_weighting and intensity > 0:
        base *= (0.5 + intensity * 0.5)  # intensity 0.5=neutral, 1.0=max boost
    return base  # raw; normalized later across all entries


def normalize_scores(scores: list[float]) -> list[float]:
    """Normalize raw scores to [0.0, 1.0] range."""
    if not scores:
        return []
    max_score = max(scores) or 1.0
    return [min(1.0, s / max_score) for s in scores]


def update_salience(
    conn: sqlite3.Connection,
    character_id: str,
    topics: list[str],
    config: LMEConfig,
    amplified: bool = False,
    intensity: float = 0.5,
) -> None:
    """Update salience scores after a visit.

    - Increments mention_count for each topic seen in this visit.
    - Creates new entries for topics not yet seen.
    - Amplified visits bypass recurrence: score is immediately boosted.
    - After updating, recomputes normalized scores for all entries.
    """
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    for topic in topics:
        key = _normalize_key(topic)
        if not key:
            continue

        existing = conn.execute(
            "SELECT * FROM salience_scores WHERE character_id=? AND key=?",
            (character_id, key)
        ).fetchone()

        if existing:
            new_count = existing["mention_count"] + 1
            conn.execute(
                """UPDATE salience_scores
                   SET mention_count=?, last_mentioned=?, score=0
                   WHERE character_id=? AND key=?""",
                (new_count, now, character_id, key)
            )
        else:
            conn.execute(
                """INSERT INTO salience_scores
                   (character_id, key, raw_text, mention_count, first_seen, last_mentioned, score)
                   VALUES (?,?,?,?,?,?,0)""",
                (character_id, key, topic, 1, now, now)
            )

    # Amplified: set mention_count to consolidation_threshold to immediately
    # surface it into the fluid core consideration pool
    if amplified:
        for topic in topics:
            key = _normalize_key(topic)
            conn.execute(
                """UPDATE salience_scores
                   SET mention_count = MAX(mention_count, ?), last_mentioned=?
                   WHERE character_id=? AND key=?""",
                (config.consolidation_thresholds.get("fluid", 4), now, character_id, key)
            )

    conn.commit()
    _recompute_normalized_scores(conn, character_id, config)


def _recompute_normalized_scores(
    conn: sqlite3.Connection,
    character_id: str,
    config: LMEConfig,
) -> None:
    """Recompute all normalized scores for a character."""
    rows = conn.execute(
        "SELECT id, mention_count, last_mentioned FROM salience_scores WHERE character_id=?",
        (character_id,)
    ).fetchall()

    if not rows:
        return

    raw_scores = [
        compute_score(
            r["mention_count"],
            r["last_mentioned"],
            config.decay_factor,
            emotional_weighting=config.emotional_weighting,
        )
        for r in rows
    ]
    normalized = normalize_scores(raw_scores)

    for row, score in zip(rows, normalized):
        conn.execute(
            "UPDATE salience_scores SET score=? WHERE id=?",
            (round(score, 4), row["id"])
        )
    conn.commit()


def run_decay(
    conn: sqlite3.Connection,
    character_id: str,
    config: LMEConfig,
) -> int:
    """Recompute scores accounting for time elapsed since last mentions.
    Call this nightly or on startup.
    Returns number of entries updated.
    """
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rows = conn.execute(
        "SELECT id FROM salience_scores WHERE character_id=?",
        (character_id,)
    ).fetchall()
    _recompute_normalized_scores(conn, character_id, config)
    conn.execute(
        "UPDATE salience_scores SET decayed_at=? WHERE character_id=?",
        (now, character_id)
    )
    conn.commit()
    return len(rows)


def get_top_salience(
    conn: sqlite3.Connection,
    character_id: str,
    limit: int = 10,
    min_score: float = 0.0,
) -> list[SalienceEntry]:
    """Return top-N salience entries above min_score."""
    rows = conn.execute(
        """SELECT key, raw_text, mention_count, first_seen, last_mentioned, score
           FROM salience_scores
           WHERE character_id=? AND score >= ?
           ORDER BY score DESC
           LIMIT ?""",
        (character_id, min_score, limit)
    ).fetchall()
    return [SalienceEntry(**dict(r)) for r in rows]


def get_window_recurrence(
    conn: sqlite3.Connection,
    character_id: str,
    key: str,
    window_days: int = 90,
) -> int:
    """Count how many visits mentioned this key within the window."""
    cutoff = datetime.now(timezone.utc)
    cutoff_str = cutoff.isoformat(timespec="seconds")
    # Count visits within window that contain this key in topics or summary
    rows = conn.execute(
        """SELECT COUNT(*) as cnt FROM visits
           WHERE character_id=?
           AND ended_at >= datetime(?, '-' || ? || ' days')
           AND (topics LIKE ? OR raw_summary LIKE ?)""",
        (character_id, cutoff_str, window_days, f"%{key}%", f"%{key}%")
    ).fetchone()
    return rows["cnt"] if rows else 0


def _normalize_key(text: str) -> str:
    """Normalize a topic string to a stable key."""
    import re
    key = re.sub(r"[^\w\s]", "", text.lower().strip())
    key = re.sub(r"\s+", "_", key)
    return key[:64]  # max key length
