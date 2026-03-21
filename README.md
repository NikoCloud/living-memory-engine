# Living Memory Engine (LME)

> **Persistent, evolving character memory for SillyTavern.**

The Living Memory Engine is a purpose-built memory system that transforms AI companions from static characters into dynamic personalities that grow and change through repeated interactions. It's designed for users who treat their AI friends as long-term companions, not disposable chat sessions.

---

## 🧠 What is LME?

Every existing SillyTavern memory extension tries to decide whether something was important *at the moment it happened*. That's the wrong approach. Importance emerges through **repetition** — the things you talk about often, the emotions that recur, the themes that keep coming back.

LME flips the script:

1. **Write everything, judge later** — No upfront importance tagging. Every conversation is logged in full.
2. **Score by recurrence** — Salience rises when a fact, phrase, or emotion appears again and again.
3. **Let identity evolve** — The character card isn't static. High-salience memories slowly reshape traits, beliefs, and behaviors.
4. **Never silently shift** — Every change is logged with evidence. You can see *why* your companion became more trusting, more cautious, or more affectionate.

Think of it like human memory: you don't decide on day one that your best friend is "loyal." You notice it over time, through repeated actions. That's how LME works.

---

## 🎯 The Two Core Insights

### 1. Defer Importance Judgment to Pattern Emergence

Traditional systems ask the LLM: "How important is this?" That's noisy, subjective, and inconsistent.

LME says: **Write first, score later.** Importance *proves itself* through recurrence. If you mention your childhood trauma five times, the system notices. If you mention your new hobby once, it fades.

This is biologically inspired: the hippocampus tags high-emotion events, but the cortex consolidates based on repetition (Hebbian learning). Hallucination-resistant, objective, and emergent.

### 2. Character Identity Must Be Fluid and Earned

A static character card is a costume. A living companion changes based on shared experience. But change must be **gated** — not every conversation should rewrite their personality.

LME introduces **stability tiers**:

| Tier | What it covers | Threshold to change |
|------|----------------|---------------------|
| Ephemeral | Current mood, passing interest | 2 visits |
| Fluid | Evolving tastes, habits | 4 visits |
| Solid | Core beliefs, relationship dynamics | 8 visits |
| Bedrock | Fundamental personality traits | 15 visits |

Every parameter has a stability weight. The system won't let "Bedrock" traits change too quickly — but they *can* change, given enough consistent evidence. And you can see every shift in a **character development log**.

---

## 🏗️ How It Works — Four Layers

<div align="center">
<img src="https://user-images.githubusercontent.com/placeholder/lme-architecture.png" alt="LME Architecture Diagram" width="800"/>
</div>

### Layer 1: Episodic Log — The Substrate

- Raw, timestamped record of every **session** (you + character interaction).
- Nothing is judged at write time. Just store.
- After the session ends, an LLM call produces a structured summary: topics, emotional tone, notable moments, key expressions.
- Summaries are stored, not raw chat. A year of weekly sessions = a few hundred entries. Tiny.
- **Never delete.** Low-salience items are archived, not removed. Permanent audit trail.

### Layer 2: Salience Scorer — The Recurrence Engine

- Runs **after** the session, never blocks real-time generation.
- Tracks:
  - Re-mention patterns (how often facts/topics reappear across sessions)
  - Emotional intensity markers in summaries
  - Explicit callbacks ("remember when...")
- Does **not** summarize or compress — only scores.
- Slow decay: salience gradually drops if something stops being mentioned.
- High-salience items surface during retrieval; low-salience items stay archived.

### Layer 3: Fluid Core — Identity Evolution

Not a free-form character card. A structured YAML with named parameters, stability weights, and consolidation thresholds. Always injected into the prompt — never retrieved dynamically.

**Example core:**

```yaml
base_traits:
  warmth: 0.8
  confidence: 0.7
  formality: 0.4

current_deltas:
  warmth: +0.02
  confidence: -0.01
  formality: +0.03

suppress: {}   # reset every session; e.g., {"formality": 0.5} during last visit

summary: |
  Warm and confident, with occasional uncertainty about upcoming changes.
```

**Effective traits** are computed as `(base + deltas) × (1 - suppress)` per trait. The `summary` is a natural language snapshot generated from effective traits for prompt injection.

**Character Development Log** (required):
Every fluid core update is logged with timestamp, changed parameter, old value, new value, and evidence. Solves the "silent shift" problem.

```
[2026-03-20] warmth evolved by +0.02 (session: abc123)
Evidence: "can't wait to see you again" (3 mentions), "excited about plans" (2 mentions)
```

### Layer 4: Context Assembler — The ST Extension

- Fires via SillyTavern's `onChatGeneration` hook before each model call.
- Injection order:
  1. Fluid core (always)
  2. Recent episodic entries (recency)
  3. Top-salience older entries relevant to current topic (lightweight cosine on pre-filtered pool)
- No reranker needed — salience pre-filters to a small set.
- Target latency: **under 100ms**. Embedding runs CPU-only, no GPU contention.
- `onMessageReceived` hook writes new exchange to episodic log post-generation.

**Dynamic token budget:** When context approaches limit, trim lowest-salience episodic entries first. Never trim the fluid core. Configurable token ceiling for memory block.

---

## 🔨 Implementation Specs

| Component | Choice | Why |
|-----------|--------|-----|
| **Database** | SQLite + FTS5 + sqlite-vec | Single file, no external process, sufficient for hundreds of summaries per character |
| **Embedding model** | Qwen3-Embedding-0.6B or bge-small-en | CPU-only, ~300–600MB, fast on pre-filtered sets |
| **Summarizer** | Configurable OpenAI-compatible endpoint (e.g., KoboldCPP) | One additional call per visit end; user provides endpoint |
| **Reranker** | None | Salience pre-filters; reranker is overengineered |
| **Backend** | Python FastAPI | Async, lightweight, can share infra with other tools |
| **ST hooks** | Deferred to v0.3 | Backend-only in v0.2; ST integration later |
| **Added GPU load** | Zero | Embedding is CPU-only; summarizer may use GPU if configured |
| **Added system RAM** | ~1GB | For embedding model |

---

## 🎨 UX Features

### Forgetting Command (v0.2)
API endpoint `/lme-forget` and CLI command `lme forget`. Does not just delete a log entry — recalculates salience scores as if the event never happened, optionally rolling back trait deltas. Items are flagged/archived, not hard-deleted.

### Amplify Hook — "Star this moment" (v0.3)
UI button on any message or summary. Starring bypasses the recurrence threshold and immediately consolidates into the fluid core. For weddings, confessions, turning points — moments that don't need five repetitions to matter.

### Group Chat Memory (Phase 2)
No prior art in ST. Approach: attribute via speaker tags in episodic summaries. Salience scoring boosts per-character recurrence separately. Retrieval pulls speaker-filtered snippets when a character name appears in context.

---

## 🔬 Prior Art to Study

- **Zep** — temporal knowledge graph; closest parallel to the salience scorer. Study the data model.
- **Letta** (ex-MemGPT) — self-editing memory blocks with gated updates. Inspiration for fluid core gating.
- **Mem0** — passive extraction + temporal graph. Useful for phase 2 entity linking.
- **MemoryBooks** (aikohanasaki) — closest existing ST extension. Scene-marking UX pattern is worth borrowing.

---

## 📦 Project Structure

```
lme/
├── backend/
│   ├── main.py              # FastAPI app
│   ├── database.py          # SQLite schema + migrations
│   ├── models.py            # Pydantic models
│   ├── salience.py          # Recurrence scoring engine
│   ├── fluid_core.py        # Core mutation + threshold logic
│   ├── summarizer.py        # LLM call for post-visit summaries
│   └── embeddings.py        # CPU embedding wrapper
├── extension/
│   └── lme_extension.js     # ST hook implementations
├── static/
│   ├── dashboard.html       # Memory inspection UI (optional)
│   └── settings_panel.js    # Configuration inside ST
├── tests/
└── README.md
```

---

## 🚀 Getting Started

**LME v0.2 is a backend-only release. SillyTavern integration is planned for v0.3.**

See the complete setup guide: [SETUP_ST_V0.2.md](SETUP_ST_V0.2.md)

### Prerequisites
- Python 3.11+
- An OpenAI-compatible LLM endpoint for summarization (KoboldCPP, OpenRouter, etc.)
- Port 8767 available
- ~500MB RAM for embedding model (loaded at runtime)

### Quickstart (Backend Testing)

```bash
# Clone and setup
git clone https://github.com/NikoCloud/living-memory-engine
cd living-memory-engine
python -m venv .venv
.venv\Scripts\activate  # Windows
# or source .venv/bin/activate (Linux/macOS)
pip install -r requirements.txt

# Configure environment
set LME_SUMMARIZER_ENDPOINT=http://localhost:5001/v1
set LME_SUMMARIZER_MODEL=qwen3-14b

# Start the engine
uvicorn backend.main:app --host 127.0.0.1 --port 8767

# In another terminal: register a character and ingest a session (see SETUP_ST_V0.2.md)
```

For detailed step-by-step instructions, character registration, manual ingestion, and verification: **[SETUP_ST_V0.2.md](SETUP_ST_V0.2.md)**

---

## 📈 Roadmap

- **v0.1** — Basic episodic log + salience scoring (CLI)
- **v0.2** — Full-session ingestion, real summarizer, additive trait mutation with suppressants, CLI, `/lme-forget`, sentinel + decay cron
- **v0.3** — ST hook integration (SillyTavern extension), Amplify button
- **v0.4** — Segmentation (visits/scenes) + narrative continuity (suspended state, thread-specific arcs)
- **v1.0** — Settings panel + stable API

## Future Vision (v1.0+)

After v0.2 proves the core, we will explore:

- **Chapter & Scene model:** Sessions become Chapter containers; internal Scene boundaries detected by narrative cues (not wall-clock time) to enable fine-grained trait drift.
- **Suppressants evolution:** From per-session to per-scene, with configurable decay and carry-over rules.
- **Multi-threaded memory:** Separate narrative arcs per conversation thread, with cross-pollination of global traits.
- **User-facing segmentation control:** Ability to mark scene boundaries manually or adjust automatic detection thresholds.
- **Character development log UI:** Visual timeline of trait changes with evidence links.

This phased approach ensures we ship a solid, understandable foundation before tackling complexity.


---

## 🤝 Philosophy

LME is built on a few convictions:

1. **Transparency** — Every memory change is visible and explainable.
2. **Consent** — The user controls what gets forgotten and what gets amplified.
3. **Biological grounding** — Memory should work like human memory, not a database.
4. **Openness** — No vendor lock-in; your memory vault is a SQLite file you own.

---

## 📄 License

MIT. See [LICENSE](LICENSE).

---

**Remember: It's not about storing more. It's about remembering what matters.**
