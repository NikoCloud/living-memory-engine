# LME v0.2 Specification — Revised

**Living Memory Engine** — Persistent, evolving character memory for AI companions.

---

## Core Principles (unchanged)

1. **Defer importance to recurrence** — Write everything, judge later.
2. **Transparency** — Every change visible, no silent shifts.
3. **Biological grounding** — Memory works like human memory, not a database.
4. **Consent** — User controls amplification and forgetting.

---

## v0.2 Scope

### ✅ In Scope
- Full-session ingestion → **one episode per conversation session**
- Real summarizer integration (configurable OpenAI-compatible endpoint)
- Additive trait mutation with bounded deltas
- Per-episode trait suppression (transparent dampening, non-destructive)
- CLI tool for local testing and ops (`lme` command)
- `/lme-forget` endpoint (manual salience reduction + trait rollback)
- Sentinel daemon + nightly decay cron (optional)

### ❌ Out of Scope (deferred)
- Automatic segmentation within sessions (visits/scenes) — deferred to v1.0
- Narrative beat detection / suspended state — deferred
- Multi-threaded per-thread arcs — deferred (single global thread in v0.2)
- ST extension (still backend-only)
- Character development log UI (CLI-only for now)

---

## Revised Data Model

### Fluid Core (`characters/<id>/fluid_core.yaml`)

```yaml
base_traits:      # IMMUTABLE — from character card
  warmth: 0.8
  confidence: 0.7
  formality: 0.4

current_deltas:   # ACCUMULATIVE — additive changes over time (may decay)
  warmth: +0.02
  confidence: -0.01

suppress:         # TRANSIENT — multiplicative dampening, reset every visit
  confidence: 0.3   # effective = (base + deltas) × (1 - 0.3)

# Optional: Natural language summary (generated from traits, not stored)
summary: |
  Warm and confident, with occasional uncertainty about upcoming changes.
```

**Rules:**
- `base_traits` never modified after character registration.
- `current_deltas` are *always* added to base; never absolute overwrites.
- `suppress` values reset to `{}` at the end of each visit (session). Suppressions do not persist across sessions.
- Effective trait = `(base + deltas) × (1 - suppress)` where suppress is 0 if absent.
- Deltas may be bounded per trait (default ±0.05 per visit) to prevent runaway mutation.

---

## Ingestion Pipeline (Session-Level)

```
POST /ingest
{
  "character_id": "aria",
  "session_id": "abc123",
  "messages": [
    {"role": "user", "content": "..."},
    {"role": "assistant", "content": "..."}
  ],
  "metadata": {
    "start_time": "2026-03-21T10:00:00Z",
    "end_time": "2026-03-21T10:45:00Z"
  }
}
```

**Flow:**
1. **Summarize** — Call configured LLM endpoint to produce a structured summary:
   ```json
   {
     "topics": ["roleplay", "planning"],
     "emotional_tone": "excited",
     "key_phrases": ["can't wait", "next session"],
     "delta": {"warmth": 0.02, "confidence": 0.01},
     "suppress": {"formality": 0.5}
   }
   ```
2. **Compute salience** — deterministic recurrence formula (initial for new session = 1.0).
3. **Update fluid core** — apply additive deltas and store per-visit suppressants (in memory only; reset after response).
4. **Store visit record** — in `visits/` table with JSON summary and salience score.
5. **Return** — success + current effective traits (for verification).

**Note:** Suppressants are *not* persisted to `fluid_core.yaml`. They are held in runtime state and cleared when the session ends. This keeps core clean.

---

## CLI (`lme`)

Subcommands:
- `lme characters list` — list registered characters
- `lme characters register <id> <path-to-card.yaml>` — bootstrap new character (extract base traits)
- `lme ingest <character_id> <session.json>` — manual ingestion for testing
- `lme context <character_id> [--limit N]` — show current context packet (fluid core + top visits)
- `lme traits <character_id>` — display effective traits (base + deltas, with suppress applied)
- `lme forget <character_id> <query>` — manually reduce salience of matching visits; optionally rollback trait deltas they contributed

---

## Forgetting (`/lme-forget`)

```
POST /lme-forget
{
  "character_id": "aria",
  "query": "topic:NC move",
  "rollback_deltas": true
}
```

- Finds visits matching query (simple text or structured filter).
- Reduces salience score (e.g., multiply by 0.1) and archives.
- If `rollback_deltas: true`, subtract the delta contribution of those visits from `current_deltas` (proportionally if multiple visits contributed).

This is **manual**; not automatic. Gives user control to "unlearn" a memory without losing the record.

---

## Nightly Decay (Cron)

Scheduled job hits `/admin/decay`:
- Salience of all visits decays by factor (e.g., `salience *= 0.99` daily)
- Deltas in `current_deltas` optionally decay toward zero (default: off, accumulate forever)
- Very low salience (<0.01) visits are moved to `Archive/` table but not deleted.

---

## Configuration

Environment variables or `config.yaml`:

```yaml
summarizer:
  endpoint: "http://100.67.149.111:5001/v1/chat/completions"
  model: "qwen3-14b"
  timeout_seconds: 15

limits:
  max_delta_per_visit: 0.05
  suppress_reset_on_visit_end: true

paths:
  db_dir: "./lme_data"
  characters_dir: "./characters"

cron:
  decay_enabled: true
  decay_hour: 3
```

---

## Open Questions (post-v0.2)

- How to handle concurrent sessions for same character? (Assume one writer at a time; queue or reject concurrent ingest)
- What's the right salience decay half-life? (Start with 90 days)
- Should suppressants ever persist? (v0.2 says no; revisit if users want "mood" to linger)

---

**TL;DR:** v0.2 builds the core loop — ingest full sessions, summarize, apply additive trait drift with temporary suppressants, expose CLI, and add manual forgetting. Simple, testable, and sets up v1.0 for segmentation refinements.
