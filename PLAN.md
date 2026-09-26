# PLAN.md — Vera Bot Architecture Plan

> **Review gate**: Confirm this plan before any composer or conversation-handler logic is written.

---

## 1. The 4-Context Composition Contract

Every `compose()` call receives four context objects and must return one `ComposedMessage`. Here is the exact data contract:

```
compose(
  category: CategoryContext,     # what kind of business this is
  merchant: MerchantContext,     # this specific merchant's current state
  trigger:  TriggerContext,      # why we're messaging RIGHT NOW
  customer: CustomerContext | None  # populated only for customer-facing sends
) -> ComposedMessage
```

### What each context contributes to the message

| Context | Key fields the composer must use |
|---|---|
| **Category** | `voice` (tone, taboos, allowed vocab), `offer_catalog` (specific service+price), `peer_stats` (comparison anchor), `digest` (research items to cite), `seasonal_beats` / `trend_signals` (timely hooks) |
| **Merchant** | `identity.name` (personalization), `identity.languages` (language match), `signals` (stale_posts, ctr_below_peer — pain points to address), `performance` (concrete numbers), `offers` (active catalog to reference), `conversation_history` (anti-repetition — don't send what was just sent), `customer_aggregate` (lapsed count, retention %) |
| **Trigger** | `kind` (drives which prompt template to use), `urgency` (how time-sensitive to frame it), `payload` (the specific data for this trigger — e.g. digest item ID, perf delta), `scope` (merchant vs. customer facing), `suppression_key` (pass through to output) |
| **Customer** | `identity.name`, `identity.language_pref`, `relationship` (last visit, services received), `state` (lapsed_soft → recall framing), `preferences.preferred_slots` (slot options), `consent.scope` (what we're allowed to send) |

### Output contract (`ComposedMessage`)

```python
body             # the WhatsApp message text
cta              # "binary_yes_stop" | "open_ended" | "none"
send_as          # "vera" (merchant-facing) | "merchant_on_behalf" (customer-facing)
suppression_key  # taken from trigger.suppression_key
rationale        # 1-2 sentences: why this message, what lever it pulls
template_name    # only for first outbound to a new conversation
template_params  # list of {{1}}/{{2}} values for template
```

### CTA selection logic

| Trigger kind | CTA |
|---|---|
| `perf_spike`, `perf_dip`, `milestone_reached` | `binary_yes_stop` (action triggers — ask if they want to act) |
| `research_digest`, `competitor_opened`, `trend_movement` | `open_ended` (curiosity/info triggers — invite engagement) |
| `festival_upcoming`, `dormant_with_vera`, `renewal_due` | `binary_yes_stop` |
| `recall_due`, `customer_lapsed_soft`, `appointment_tomorrow` | Customer-facing → multi-option slot (treated as `open_ended`) |
| Pure informational with urgency=1 | `none` |

### `send_as` selection logic

- `trigger.scope == "customer"` AND `customer` context present → `"merchant_on_behalf"`
- All other cases → `"vera"`

---

## 2. The 5 HTTP Endpoints

### 2.1 `POST /v1/context` — Receive context push

| | |
|---|---|
| **Purpose** | Judge pushes base dataset (warmup) and incremental updates (Phase 3) |
| **Idempotency** | `(scope, context_id, version)` — same version = no-op; higher version = atomic replace |
| **Request** | `{scope, context_id, version, payload, delivered_at}` |
| **Response 200** | `{accepted: true, ack_id, stored_at}` |
| **Response 409** | `{accepted: false, reason: "stale_version", current_version}` |
| **Response 400** | `{accepted: false, reason: "invalid_scope", details}` |
| **Storage** | In-memory dict: `(scope, context_id) → {version, payload}` |

**Critical**: After Phase 3 injects new digest items as `version: N+1`, the bot must use the new version in all subsequent composes. The Pydantic models in `contexts.py` handle parsing.

---

### 2.2 `POST /v1/tick` — Proactive wake-up

| | |
|---|---|
| **Purpose** | Judge advances simulated time every 5 min; bot decides what to send |
| **Request** | `{now, available_triggers: [trg_id, ...]}` |
| **Response** | `{actions: [...]}` — zero or more action objects |
| **Timeout** | Must respond in < 30s. If LLM is slow, return `{actions: []}` immediately |
| **Constraint** | One action per `(merchant_id, conversation_id)` per tick |

**Action object** (from `available_triggers` loop):
```json
{
  "conversation_id": "conv_<unique>",
  "merchant_id": "m_001_drmeera",
  "customer_id": null,
  "send_as": "vera",
  "trigger_id": "trg_...",
  "template_name": "vera_research_digest_v1",
  "template_params": ["Dr. Meera", "JIDA Oct issue", "..."],
  "body": "...",
  "cta": "open_ended",
  "suppression_key": "research:dentists:2026-W17",
  "rationale": "..."
}
```

**Deduplication**: track `suppression_key` values already sent — don't re-send same key in same session.

---

### 2.3 `POST /v1/reply` — Receive merchant/customer reply

| | |
|---|---|
| **Purpose** | Judge plays the merchant/customer; bot must respond synchronously |
| **Request** | `{conversation_id, merchant_id, customer_id, from_role, message, received_at, turn_number}` |
| **Timeout** | Must respond in < 30s |

**Three valid response shapes**:

```json
{"action": "send", "body": "...", "cta": "open_ended", "rationale": "..."}
{"action": "wait", "wait_seconds": 1800, "rationale": "..."}
{"action": "end", "rationale": "..."}
```

**Routing logic** (to implement in `conversation/handler.py`):

```
1. Is this an auto-reply?
   → Heuristic: same verbatim text ≥ 2 times, OR contains "automated" / "Thank you for contacting"
   → First auto-reply: try once more with a direct question ("kya aap khud dekhna chahingi?")
   → Second auto-reply: action = "end" gracefully

2. Does the message signal intent/accept?
   → "yes", "ok let's do it", "go ahead", "haan", "chalega", "theek hai"
   → action = "send" with the next concrete step (don't re-qualify)

3. Does the message signal refusal?
   → "not interested", "no", "stop", "band karo", "nahi chahiye"
   → action = "end" with polite exit

4. Is it a question or off-topic?
   → action = "send" with a brief, on-mission answer, then pivot back

5. Otherwise (engaged, curious):
   → action = "send" with next-best message using composer
```

---

### 2.4 `GET /v1/healthz` — Liveness probe

```json
{
  "status": "ok",
  "uptime_seconds": 3600,
  "contexts_loaded": {"category": 5, "merchant": 50, "customer": 200, "trigger": 100}
}
```

Three consecutive failures = disqualified. Keep this endpoint O(1) — just count dict keys.

---

### 2.5 `GET /v1/metadata` — Bot identity

```json
{
  "team_name": "...", "team_members": [...], "model": "claude-sonnet-4-5",
  "approach": "...", "contact_email": "...", "version": "...", "submitted_at": "..."
}
```

Static; sourced from `.env`.

---

## 3. The 5-Dimension Scoring Rubric

Each composed message is scored 0–10 on five dimensions (total = 50):

### 3.1 Specificity (0–10)
**What**: Does the message anchor on a concrete, verifiable fact?

**Win condition**: cite actual numbers from context — `"CTR 2.1% vs peer median 3.0%"`, `"78 lapsed patients"`, `"2,100-patient trial"`, `"JIDA Oct 2026 p.14"`.

**Lose condition**: `"increase your sales"`, `"flat 30% off"`, generic motivational framing.

**Our strategy**: Always pull at least one specific number/date/headline from the context. Prefer: performance deltas > digest trial numbers > peer stats > seasonal date ranges.

---

### 3.2 Category Fit (0–10)
**What**: Does the voice, vocabulary, and offer format match the category vertical?

**Win condition**:
- Dentists → clinical/peer tone, cite JIDA, use "fluoride recall / caries / bruxism", avoid "guaranteed"
- Salons → friendly/lifestyle tone, use service+price ("Haircut @ ₹99"), festival tie-in
- Restaurants → appetite-driven, footfall language, festival / weather hooks
- Gyms → motivational but not hype, membership/trial framing
- Pharmacies → trust/accuracy, refill reminders, compliance language

**Lose condition**: dentist getting a "AMAZING DEAL!" salon-style message.

**Our strategy**: `CategoryContext.voice` drives the system prompt; `CategoryContext.offer_catalog` drives the offer format; `CategoryContext.digest` provides category-appropriate citations.

---

### 3.3 Merchant Fit (0–10)
**What**: Is the message personalized to *this specific* merchant's state?

**Win condition**:
- Uses `identity.name` (not just "Hi there")
- Honors `identity.languages` (hi-en mix if languages include "hi")
- References the merchant's actual `signals` (e.g., "stale_posts:22d" → "aapka last post 22 din pehle tha")
- References their actual `performance` numbers (not made-up)
- Doesn't repeat a message from `conversation_history`

**Lose condition**: generic message that could be sent to any dentist.

**Our strategy**: inject merchant name, language, top signal, and one concrete performance number into every compose call.

---

### 3.4 Trigger Relevance (0–10)
**What**: Does the message communicate *why now* — the specific trigger?

**Win condition**:
- `research_digest` → explicitly references the digest item title and source
- `perf_spike` → "aapke views kal +28% gaye"
- `competitor_opened` → references the competitor location/distance
- `recall_due` → "6-month recall is due for Priya"
- `festival_upcoming` → names the festival and # of days

**Lose condition**: generic "you should improve your profile" with no event anchor.

**Our strategy**: the `trigger.kind` selects a prompt template; the `trigger.payload` is injected as the "why now" anchor.

---

### 3.5 Engagement Compulsion (0–10)
**What**: Would a real merchant actually reply?

**Compulsion levers to use** (from challenge-brief.md §10):
1. **Specificity** — verifiable number (already covered above)
2. **Loss aversion** — "you're missing X" / "before this window closes"
3. **Social proof** — "3 dentists in your locality did Y this month" (use `peer_stats`)
4. **Effort externalization** — "I've already drafted it — just say go"
5. **Curiosity** — "want to see who?" / "want the full list?"
6. **Reciprocity** — "I noticed Y about your account"
7. **Asking the merchant** — open-ended question about their practice
8. **Single binary CTA** — Reply YES / STOP (not multi-choice)

**Production Vera's gap**: barely uses social proof (#3) and asking (#7) — these are our differentiation levers.

**Our strategy**: every message must use ≥ 2 levers. The prompt will explicitly instruct the LLM to pick compulsion levers from this list and embed them naturally.

---

## 4. Implementation Plan (post-confirmation)

### Phase A — `composer/prompts.py`
- Master system prompt embedding `CategoryContext.voice` rules
- Per-trigger-kind user prompt templates (15 trigger kinds → 15 templates)
- Post-LLM validation: CTA format, language, length, anti-repetition

### Phase B — `composer/engine.py`
- `compose(category, merchant, trigger, customer?) → ComposedMessage`
- Temperature=0, max_tokens=512
- Retry once if validation fails

### Phase C — `conversation/handler.py`
- Auto-reply detection (verbatim match + keyword heuristic)
- Intent transition routing (accept / reject / question / off-topic)
- Conversation state: track turns, last body sent (anti-repetition)
- Graceful exit conditions

### Phase D — `scripts/generate_submission.py`
- Load 30 test pairs from `dataset/expanded/test_pairs.json`
- For each pair: load category + merchant + trigger + optional customer from `dataset/expanded/`
- Call `compose()`, write to `submission.jsonl`

### Phase E — Wire `bot.py`
- Replace `/v1/tick` stub with `engine.compose()` loop
- Replace `/v1/reply` stub with `handler.respond()` call

---

> **Stop here — confirm this PLAN.md before Phase A begins.**
