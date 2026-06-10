# LME v0.3 Specification — Consolidation & Plugin Shape

**Living Memory Engine** — Persistent, evolving character memory for AI companions.

**Provenance:** Synthesis of the v0.2 spec (which survived three independent
adversarial review passes, 2026-03 → 2026-06, with its design intact) plus a
code-vs-spec audit of the working tree (2026-06-10). v0.2 remains the
historical reference; this document is normative for the build's resumption.

> **Canonical-copy notice (2026-06-10):** this file is the adjudicated spec.
> It was once overwritten by a from-memory paraphrase during a review session
> — that draft inverted B3's default and the stability semantics, and was
> rejected. Reviewers: propose changes as notes; never re-save this document
> from your own context.

---

## Core Principles (unchanged from v0.2)

1. **Defer importance to recurrence** — Write everything, judge later.
2. **Transparency** — Every change visible, no silent shifts.
3. **Biological grounding** — Memory works like human memory, not a database.
4. **Consent** — User controls amplification and forgetting.

---

## Settled Design Decisions (LOCKED — do not relitigate)

These were each challenged in review and survived. Re-proposing their
alternatives is a known dead end:

1. **Apply instantly, consolidate slowly.** Trait deltas fire immediately at
   ingestion (the *reaction* — embarrassment lands NOW). Whether a delta
   *persists* is decided later: unreinforced deltas decay back toward
   baseline; reinforced or high-intensity ones consolidate. Do NOT gate delta
   application on recurrence — retracted twice (Opus, Claude); it breaks
   real-time responsiveness.
2. **Stability = consolidation resistance.** Replaces the v0.1 four-tier
   model with a single per-trait scalar: how strongly a trait resists
   *acquiring* persistent change. Operationally a **divisor** on delta
   half-life (A1): high-stability ("bedrock") traits shed unreinforced deltas
   fast and need sustained recurrence to consolidate; low-stability
   ("ephemeral") traits drift easily. Not a timing gate, not a magnitude
   clamp, and NOT decay resistance — an earlier draft had the formula
   inverted (multiplier); caught in review (2026-06), fixed in A1.
3. **ST owns the trait matrix; LME is the dynamics layer.** LME never defines
   what a character is — it modulates traits the character card declares
   (amplify, suppress, drift, consolidate). "Physics on someone else's model."
4. **Session-level episodes.** One episode per conversation session
   (user-facing word: "visit"; schema term: `episodes` — 1:1 in v0.3).
   Intra-session segmentation stays deferred to v1.0 per the visit-granularity
   debate (2026-03, design notes).
5. **LME is a roleplay feature, not an agent feature.** Diverging personality
   is a bug in agent workflows. Cross-character *facts* belong to ST
   Lorebooks/World Info, not LME.
6. **Echo discount defaults to 0.0 — injected echoes earn NOTHING.** The
   feedback loop is the failure mode, never a feature (see B3). A reviewer
   draft once inverted this; it is locked precisely because the inversion
   reads plausibly.

---

## Code-vs-Spec Reconciliation (audited 2026-06-10)

Findings that define v0.3's work, verified against the working tree:

| # | Finding | Severity |
|---|---------|----------|
| R1 | **Trait-delta decay does not exist** in `fluid_core.py`; salience decay defaults OFF (`config.py: decay_enabled=false`). As built, every delta commits permanently — the exact failure mode the settled design exists to prevent. | Blocking |
| R2 | Three conflicting decay constants: spec 0.99/day (~69-day half-life), config default 0.999 (~693 days), stated goal 90 days (0.99233). | High |
| R3 | `salience.py` is orphaned — `main.py` never imports it and uses an inline scorer (`1.0 + 0.1 × recurrence_count`). Two scorers, one dead. | High |
| R4 | Recurrence = **exact topic-string match**; paraphrases never recur ("beach trip" ≠ "that day at the shore"). Boost is linear and uncapped. | High |
| R5 | `trait_log` stores cumulative deltas → forgetting is mathematically lossy. Needs per-episode delta storage for exact rollback. | High |
| R6 | RESOLVED 2026-06-10: local `main` and GitHub matched at the v0.2 push — the earlier "GitHub has `embeddings.py`" report was a misreading of the README's aspirational structure diagram. `embeddings.py` does not exist yet; it is net-new work for B1. | Resolved |
| R7 | Spec says `visits`, schema says `episodes`. | Hygiene |

**R8 (added 2026-06-10; RESOLVED same day):** the working tree was initially
believed untracked; it is in fact a git repo with the full v0.2 history, in
sync with `NikoCloud/living-memory-engine`. The 2026-06-10 scrub + v0.3 spec
are committed on `main`. The standing rule remains: never start a hot-path
rewrite without a committed baseline — a schema migration with no rollback
point is how working data dies.

---

## v0.3 Scope

### Phase A — Backend correctness (blocks everything)

#### A1. Consolidation mechanic (fixes R1) — THE item

Delta decay-toward-baseline, **on by default**, implemented as
**decay-on-read** (pure function of elapsed time — no cron daemon, no missed
nights, `/admin/decay` retained only as a manual trigger):

```
effective_delta(trait) = stored_delta × 0.5 ^ (days_since_reinforced / half_life(trait))

half_life(trait) = base_half_life_days / stability(trait)
```

- `base_half_life_days`: 30 (config; deltas, not salience).
- `stability(trait)`: per-trait scalar in `fluid_core.yaml`, default 1.0.
  Higher = more consolidation-resistant. Stability 4.0 ("bedrock") → 7.5-day
  delta half-life: one-off shifts to core traits evaporate within days unless
  recurrence keeps reinforcing them. Stability 0.5 ("ephemeral") → 60-day:
  peripheral traits drift easily. Reinforcement growth (below) is how a
  bedrock trait still consolidates under sustained evidence — that's the
  "overwhelming recurrence" path, by design the only one.
- **Reinforcement:** when a new episode's proposed delta moves the same trait
  in the same direction, fold it in (bounded ±0.05/visit as before) and reset
  that trait's `days_since_reinforced` clock. Recurrence extends persistence —
  spaced-repetition semantics: each reinforcement may also *grow* the
  effective half-life (`half_life ×= reinforce_growth`, default 1.5, capped).
- **One-shot consolidation (flashbulb path):** if the summarizer reports
  `emotional_intensity ≥ intensity_floor` (default 0.8), that episode's delta
  starts with `half_life × flashbulb_multiplier` (default 4.0). A single
  traumatic/euphoric event may consolidate from one instance; ten mundane
  warm exchanges consolidate through repetition. Same mechanism, two doors.
- Decay floor: |effective_delta| < 0.005 → drop to 0 (clean core).

This also resolves the sycophancy question structurally: one-off appeasement
decays before it consolidates; drift that genuinely recurs across sessions
earned its persistence — that's the thesis doing its job, not a bug.

#### A2. One decay constant, one home (fixes R2)

All decay expressed as **half-lives in days** in config; multiplicative
factors are derived, never hand-written:

```yaml
decay:
  salience_half_life_days: 90      # → daily factor 0.5^(1/90) ≈ 0.99233
  delta_half_life_days: 30
  reinforce_growth: 1.5
  flashbulb_multiplier: 4.0
  intensity_floor: 0.8
```

`decay_enabled` is removed — decay-on-read makes decay intrinsic. Freeze
switch: `freeze_time: false` is a **documented config option** (env override
`LME_FREEZE_TIME=1`), togglable at runtime via `PUT /config` — decay-on-read
computes against the frozen clock. The eval harness depends on this (probe
sessions must compare memories at controlled ages); it also surfaces in the
C3 tuning UI as an eval-only "Freeze decay" toggle.

#### A3. Salience unification (fixes R3, R4)

- Delete the inline scorer in `main.py`; `salience.py` becomes the single
  scoring module, actually imported.
- **Topic ledger (source of truth):** episodes store their summarizer-emitted
  topic slugs RAW and immutably — `episode_topics(episode_id, slug,
  created_at)`. Raw slugs are never rewritten. This is what makes every
  future matching improvement *retroactive*: re-resolve all history under a
  better matcher, nothing lost.
- **Topic registry (derived, rebuildable):** canonical topic nodes are a
  materialized view over the ledger — same doctrine as the A4 delta ledger:
  source immutable, views disposable. `lme topics rebuild` recomputes nodes AND their salience
  deterministically from the ledger (each link contributes its boost at its
  recorded timestamp; decay-on-read does the rest). A bad merge is never
  permanent corruption — change the matcher, rebuild.
- **Resolution function, v0.3:** normalized-string matching (casefold, trim,
  plural fold) + summarizer-emitted aliases + a manual `topic_aliases`
  override table for merge/split (overrides survive rebuilds). **Embedding
  similarity matching is deliberately deferred** (review consensus,
  2026-06): it slots in later as a drop-in resolution function — no schema
  change, fully retroactive — once the eval harness exists to tune its
  threshold. Don't make a fuzzy matcher authoritative, and don't tune a
  threshold by vibes.
- **Salience lives on the topic node** (derived). Boost with diminishing
  returns, capped: on genuine recurrence,
  `salience = min(cap, salience + k / (1 + mention_count))`, defaults
  `k = 0.5`, `cap = 3.0` — plus the spaced-repetition half-life extension
  from A1 applied to the topic's salience decay.

#### A4. Per-episode delta ledger (fixes R5)

New table `episode_deltas(episode_id, trait, delta, intensity, created_at)`.
`current_deltas` becomes a derived view (sum of ledger entries with decay
applied). `/lme-forget` with `rollback_deltas: true` subtracts *exactly* the
ledger rows of the forgotten episodes — lossless, no proportional guessing.

> **Implementation note (2026-06-10 audit):** the existing `trait_log` table
> already stores per-episode rows (`trait_name, delta, episode_id, evidence`)
> — it is a proto-ledger. A1/A4 may evolve it (add `intensity`, enforce
> `episode_id NOT NULL`) instead of creating a parallel table, and historical
> backfill is possible from it. The `/forget` endpoint MUST be rewritten in
> the same pass — the old cumulative-blob subtraction breaks the moment the
> blob becomes derived.

> **Scale flag (2026-06 review — do NOT fix in v0.3):** the derived view is
> O(N×T) per computation; at 500+ episodes × 15 traits this is the first
> scalability choke point. The eventual fix is known and cheap: incremental
> per-trait aggregates `(delta_sum, last_reinforced, effective_half_life)`
> updated on ingest/forget, making reads O(T). Don't build it until the
> harness shows it matters.

#### A5. Hygiene (fixes R6, R7, R8)

Version-control baseline FIRST (R8), then sync local ↔ GitHub before new
work lands. Standardize on `episodes` in all code and docs; "visit" survives
only as the user-facing word in UI/CLI text. Merge the two config classes
(`config.py` dataclass vs `models.py` LMEConfig) into one, shaped per A2 —
half-lives in days, derived factors, `freeze_time`.

### Phase B — Retrieval & context packet

#### B1. Relevance × salience retrieval

The context packet is NOT global top-salience. Score candidates (pre-filtered
to top-N by salience) as:

```
score = cosine(embed(recent_turns), topic_embedding) × topic_salience
```

> Clarification (so A3's deferral isn't misread): embeddings ARE in v0.3 —
> B1 uses them for soft relevance *ranking*, where an untuned model just
> reorders candidates. A3 defers their use for hard identity *matching*,
> where an untuned threshold corrupts the source of truth. Same model, two
> risk classes; only the hard use waits for the harness.

#### B2. Evidence-first injection

Floats are bookkeeping; **prose evidence is the payload**. The packet injects:

1. Fluid-core summary — regenerated only when effective traits cross a
   perceptibility threshold (Δ ≥ 0.1), phrased as *behavioral evidence from
   the development log* ("since the lighthouse conversation she initiates
   affection more readily"), never as adjusted adjectives.
2. Recent episodes (recency).
3. Top scored topics/episodes per B1.

Token budget (hard caps, trim lowest-score first): core ≤ 300, recent ≤ 400,
salient ≤ 500. Total ≤ 1,200. These caps are load-bearing — injection size
hits the fast-path model's prefill directly.

Hard-cap invariant (2026-06 review): if the packet exceeds budget after
assembly, DROP whole items (lowest score first) — never truncate mid-item,
never expand the budget. A smaller packet the model attends to beats a
bloated one it ignores.

#### B3. Echo-chamber attribution rule (HARD GATE for Phase C)

Injected context must not feed recurrence. Per session, record the set of
topic ids included in the context packet; topic matches in that session
against the injected set count at `echo_discount` (default **0.0**) toward
recurrence and reinforcement. Only user-initiated or unprompted character
re-mentions earn salience. Without this rule the system self-amplifies five
favorite memories and forgets the rest — and it will look like it's working
for the first two weeks.

### Phase C — Plugin shape (ST extension; the v0.3 headline)

Backend is unusable from ST today. Phase C ships a **UI extension** (no
server plugin needed — the backend is already a standalone HTTP service, and
server plugins are unsandboxed Node with no benefit here).

#### C1. Extension mechanics (verified against ST docs, 2026-06)

> Correction: ST has **no `onChatGeneration` hook and no `setExtensionPrompt`**
> (the v0.1 README assumed one). The actual surfaces are:

- `manifest.json` with `display_name`, `js`, `author`, and
  **`generate_interceptor`** — the declared interceptor function modifies
  chat history before generation; this is how the context packet is injected
  (B2), positioned after the system prompt / before recent history.
- Lifecycle via `SillyTavern.getContext()` → `eventSource.on(event_types.X)`:
  `MESSAGE_SENT` / `MESSAGE_RECEIVED` → append to the open episode buffer;
  `CHAT_CHANGED` → close the open episode (chat switch = session end);
  `APP_READY` → backend health check.
- Slash commands via `SlashCommandParser.addCommandObject()` +
  `SlashCommand.fromProps()`: `/lme-end` (close episode now), `/lme-forget`,
  `/lme-amplify` (manual promotion, consent principle).

#### C2. Session & attribution plumbing

- **Session boundary:** episode closes on idle gap > `idle_minutes` (default
  120), `CHAT_CHANGED`, or explicit `/lme-end`. On close → `POST /ingest`.
- The interceptor records which topic ids it injected; they're passed back
  with `/ingest` so B3 can discount — the extension is what makes the
  echo-chamber rule enforceable.

#### C3. Settings & tuning UI

Rendered via `renderExtensionTemplateAsync()` into the Extensions drawer
(`#extensions_settings2`). Two sections:

1. **Connection & behavior** (stored in `extensionSettings` +
   `saveSettingsDebounced()`): backend URL + health indicator, per-character
   enable/disable, `idle_minutes`, token budgets (B2 caps).
2. **Tuning** (NOT stored in `extensionSettings` — read/written live against
   the backend, which stays the single source of truth per A2): sliders with
   the spec defaults and sane ranges for every constant the eval loop tunes —
   `salience_half_life_days`, `delta_half_life_days`, `reinforce_growth`,
   `flashbulb_multiplier`, `intensity_floor`, `echo_discount`, salience boost
   `k` / `cap`, topic-match threshold, perceptibility threshold. Global
   values with optional per-character overrides. A "reset to spec defaults"
   button.

   **`echo_discount` gets top billing**, not an alphabetical slot, with the
   explainer inline: *"How much the character's own injected memories count
   toward what they remember (0 = ignore their own echoes, 1 = full feedback
   loop)."* Its effect is invisible by design — nobody tunes a knob they
   can't feel and don't understand, so the UI has to carry the explanation.
   Also here: the eval-only **"Freeze decay"** toggle (A2 `freeze_time`),
   visually separated from the tuning sliders so it can't be mistaken for
   one.

The deeper inspector (salience tables, decay curves, development-log
timeline) stays in the backend's dashboard (`static/dashboard.html` on the
GitHub tree — reconcile with local per R6), not the ST drawer: ST gets the
knobs, the dashboard gets the instruments.

#### C4. Backend config API (new, enables C3)

- `GET /config` / `PUT /config` — global tuning constants (half-lives, caps,
  thresholds, discounts), persisted to the backend's config store.
- `GET|PUT /characters/{id}/config` — per-character overrides (sparse;
  fallback to global).
- Every `/ingest` response and eval record carries a **`config_hash`** so
  A/B results are never polluted by mid-run tuning changes.

Phase C MUST NOT ship before A1 and B3 exist: an ST extension on top of
permanent-commit deltas with no attribution rule actively damages characters.
C also needs A3's *ledger* (raw slugs + normalized resolution) for the
attribution plumbing — but NOT embedding matching; the deferred fuzzy matcher
does not block the plugin.

### Phase D (stretch / v0.4) — Semantic consolidation pass

When a topic crosses `mention_count ≥ 5` and `salience ≥ 2.0`, a nightly
(or on-ingest) summarizer call distills it into a **semantic memory** ("they
have a running joke about lighthouses; it started the night of the storm"),
stored in `semantic_memories`, injected *in place of* its N episodic
snippets at a fraction of the tokens. Pre-digested inference is the single
biggest lever for small models — the model is handed the pattern instead of
deriving it. This is the hippocampus→cortex step the biological framing
implies; v0.2 never actually consolidated.

---

## Evaluation (before tuning ANY constant)

- **Blind A/B:** a blind side-by-side compare harness — same character, same
  scenes, LME on vs off, judged without knowing which is which.
- **Memory probes:** scripted sessions that reference past events at varying
  age/salience/intensity; score recall accuracy and naturalness.
- Constants in this spec (half-lives, caps, thresholds, discounts) are
  starting points. They get tuned against the harness, not by vibes.

---

## Open Questions (carried forward)

- Concurrent sessions per character: still one-writer-at-a-time (queue or
  reject) — revisit if group chat (v1.0) lands.
- Should suppressants ever persist ("mood lingers")? Still no in v0.3;
  signed suppressants (moods that *heighten*) considered for v0.4.
- `reinforce_growth` cap — how immortal can a topic get? Needs harness data.

---

**TL;DR:** v0.2's design survived review; the build didn't implement its
load-bearing half. v0.3 = consolidation mechanic (delta decay-on-read with
reinforcement + flashbulb path), one decay constant expressed as half-lives,
topic-node salience with capped boosts, per-episode delta ledger for lossless
forgetting, relevance×salience evidence-first retrieval, the echo-chamber
attribution rule, and finally the ST extension — gated on all of the above.
Semantic consolidation is the v0.4 prize.
