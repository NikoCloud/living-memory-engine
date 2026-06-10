# Living Memory Engine (LME)

> **Persistent, evolving character memory for SillyTavern.**

The Living Memory Engine is a purpose-built memory system that transforms AI companions from static characters into dynamic personalities that grow and change through repeated interactions. It's designed for users who treat their AI companions as long-term companions, not disposable chat sessions.

> **⚠️ Status (June 2026):** LME is **not usable yet**. The v0.2 backend is
> partially built (ingestion, summarization, trait deltas); the v0.3 rework
> and the SillyTavern extension are in progress. **[SPEC_V0.3.md](SPEC_V0.3.md)
> is the normative document** — it records the settled design, a code-vs-spec
> audit, and the build order. [SPEC_V0.2.md](SPEC_V0.2.md) is kept as the
> historical reference.

---

## 🧠 What is LME?

Every existing SillyTavern memory extension tries to decide whether something was important *at the moment it happened*. That's the wrong approach. Importance emerges through **repetition** — the things you talk about often, the emotions that recur, the themes that keep coming back.

LME flips the script:

1. **Write everything, judge later** — No upfront importance tagging. Every session is logged.
2. **Score by recurrence** — Salience rises when a topic genuinely comes up again; it decays when it doesn't.
3. **React now, consolidate slowly** — The character responds to events immediately, but only *earned* changes persist.
4. **Never silently shift** — Every change is logged with evidence. You can see *why* your companion became more trusting, more cautious, or more affectionate.

Think of it like human memory: you don't decide on day one that your best friend is "loyal." You notice it over time, through repeated actions. That's how LME works.

---

## 🎯 The Core Insights

### 1. Defer importance judgment to pattern emergence

Traditional systems ask the LLM: "How important is this?" That's noisy, subjective, and inconsistent. LME says: **write first, score later.** Importance *proves itself* through recurrence. Mention something five times across sessions and the system notices; mention it once and it fades — unless it hit hard (see the flashbulb path below).

### 2. Apply instantly, consolidate slowly

Personality must react in real time — if something shocking happens, the character feels it *now*. But whether that moment permanently changes who they are is decided later, by the memory system: unreinforced changes **decay back toward baseline**; changes that keep being reinforced — or that arrive with high emotional intensity ("flashbulb" events) — **consolidate** into lasting traits.

Each trait carries a **stability** value (consolidation resistance): core "bedrock" traits shed one-off changes within days and only move under sustained evidence; peripheral traits drift easily. Every shift is recorded in a **character development log** with the evidence that caused it.

### 3. The character card stays in charge

LME doesn't define your character — the SillyTavern card does. LME is the **dynamics layer** on top: it amplifies, suppresses, drifts, and consolidates the traits the card declares. Physics on someone else's model.

---

## 🏗️ How It Works — Four Layers

### Layer 1: Episodic Log — the substrate
One episode per session, summarized post-session by a configurable LLM endpoint (topics, emotional tone, key phrases, proposed trait deltas). Raw topic slugs and per-episode trait deltas are stored **immutably** — nothing is ever rewritten, so every future improvement to scoring or matching is retroactive. Low-salience items archive; nothing is deleted.

### Layer 2: Salience — the recurrence engine
Salience lives on **topic nodes** derived from the episode ledger, and is rebuildable from it at any time. Genuine re-mentions boost a topic (with diminishing returns, capped) and extend its decay half-life — spaced-repetition semantics. Decay is **computed at read time** as a pure function of elapsed time: no cron jobs, no missed nights.

**Echo-chamber rule:** memories the system itself injected into the prompt do *not* count as recurrence. Only user-initiated or unprompted re-mentions earn salience. Without this rule, every memory system of this shape eventually amplifies its own five favorite memories and forgets the rest.

### Layer 3: Fluid Core — identity evolution
Base traits from the character card, plus a ledger of per-episode deltas. Effective traits are **derived** — computed from the ledger with decay applied — never stored as a mutable blob. That makes forgetting lossless: `/lme-forget` subtracts exactly the deltas the forgotten episodes contributed. Session-scoped suppressants handle reactive mood without touching persistent state.

### Layer 4: Context Assembler — the ST extension *(in progress)*
A SillyTavern UI extension (prompt interceptor + lifecycle hooks) that closes episodes on idle gap or `/lme-end`, injects a budgeted context packet (≤ ~1,200 tokens, evidence-phrased prose — concrete moments, not adjusted adjectives), and reports which memories it injected so the echo-chamber rule can discount them. Includes a tuning panel for every constant in the system, backed by the engine's config API.

---

## 🔨 Implementation

| Component | Choice | Why |
|-----------|--------|-----|
| **Database** | SQLite + FTS5 + sqlite-vec | Single file, no external process, plenty for hundreds of summaries per character |
| **Embeddings** | bge-small-en class, CPU-only | Used for retrieval *ranking* in v0.3; identity *matching* stays string-based until tuned against the eval harness |
| **Summarizer** | Any OpenAI-compatible endpoint | One call per session end; you provide the endpoint |
| **Backend** | Python FastAPI | Async, lightweight, runs anywhere |
| **Added GPU load** | Zero | Embeddings on CPU; summarizer GPU is your choice |

---

## 📈 Roadmap

- **v0.2** *(partially built)* — ingestion, summarizer, additive trait deltas, CLI, forget endpoint
- **v0.3** *(current — see [SPEC_V0.3.md](SPEC_V0.3.md))*
  - **A:** consolidation mechanic (decay-on-read + reinforcement + flashbulb path), per-episode delta ledger (lossless forget), topic ledger + derived registry, single half-life-based config
  - **B:** relevance×salience retrieval, evidence-first injection with hard token caps, echo-chamber attribution rule
  - **C:** the SillyTavern extension — session boundaries, context injection, slash commands (`/lme-end`, `/lme-forget`, `/lme-amplify`), settings & tuning UI
- **v0.4** — semantic consolidation (recurring topics distilled into compact "beliefs" — the hippocampus→cortex step), embedding-based topic matching once the eval harness can tune it
- **v1.0** — intra-session scene segmentation, multi-threaded arcs, group chat memory

Constants ship as starting points and get tuned against a blind A/B harness plus scripted memory probes — not by vibes. Every ingest carries a `config_hash` so eval results are never polluted by mid-run tuning.

---

## 🚀 Getting Started (backend testing only)

```bash
git clone https://github.com/NikoCloud/living-memory-engine
cd living-memory-engine
python -m venv .venv
.venv\Scripts\activate    # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt

# Required: summarizer endpoint (OpenAI-compatible)
set LME_SUMMARIZER_ENDPOINT=http://localhost:5001/v1
set LME_SUMMARIZER_MODEL=your-model-name

uvicorn backend.main:app --host 127.0.0.1 --port 8767
```

Step-by-step instructions, character registration, and manual ingestion: **[SETUP_ST_V0.2.md](SETUP_ST_V0.2.md)**

---

## 🤝 Philosophy

1. **Transparency** — Every memory change is visible and explainable.
2. **Consent** — The user controls what gets forgotten and what gets amplified.
3. **Biological grounding** — Memory should work like human memory, not a database.
4. **Openness** — No vendor lock-in; your memory vault is a SQLite file you own.

---

## 📄 License

MIT. See [LICENSE](LICENSE).

---

**Remember: It's not about storing more. It's about remembering what matters.**
