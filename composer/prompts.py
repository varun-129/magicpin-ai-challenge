"""
composer/prompts.py
===================
Prompt construction for the Vera message composer.

Architecture
------------
- build_prompt(category, merchant, trigger, customer) → (system_str, user_str)
- A rich, rule-heavy system prompt that embeds category voice, scoring rules,
  and all hard constraints (no URLs, no taboo words, no fabrication, single CTA).
- A user prompt that serialises only the fields the LLM needs — compact, not full JSON —
  plus a per-trigger-kind "framing block" that shapes the message angle.

Trigger-kind dispatch
---------------------
Each kind maps to a FRAMING string injected into the user prompt. The framing:
  1. Names the angle (why now, what the merchant should feel)
  2. Names the compulsion lever(s) to activate
  3. Gives a 1-line output shape hint (what the CTA should look like)

All 26 trigger kinds seen across dataset/expanded/triggers/ are covered.
"""

from __future__ import annotations

from typing import Optional

from composer.contexts import (
    CategoryContext,
    CustomerContext,
    MerchantContext,
    TriggerContext,
    Conversation
)

# ---------------------------------------------------------------------------
# CTA policy per trigger kind
# "binary"       → Reply YES / STOP  (action triggers)
# "open_ended"   → open question or soft invite  (info/curiosity triggers)
# "slot"         → Reply 1/2/3 for booking slots  (customer appointment triggers)
# "none"         → pure information, no CTA needed
# ---------------------------------------------------------------------------
_CTA_POLICY: dict[str, str] = {
    "research_digest":        "open_ended",
    "regulation_change":      "binary",
    "cde_opportunity":        "binary",
    "supply_alert":           "binary",
    "category_seasonal":      "open_ended",
    "perf_dip":               "binary",
    "perf_spike":             "open_ended",
    "seasonal_perf_dip":      "open_ended",
    "milestone_reached":      "open_ended",
    "review_theme_emerged":   "binary",
    "competitor_opened":      "open_ended",
    "ipl_match_today":        "binary",
    "festival_upcoming":      "binary",
    "dormant_with_vera":      "open_ended",
    "gbp_unverified":         "binary",
    "renewal_due":            "binary",
    "winback_eligible":       "binary",
    "active_planning_intent": "binary",
    "curious_ask_due":        "open_ended",
    "recall_due":             "slot",
    "chronic_refill_due":     "binary",
    "appointment_tomorrow":   "binary",
    "customer_lapsed_soft":   "binary",
    "customer_lapsed_hard":   "binary",
    "trial_followup":         "binary",
    "wedding_package_followup": "binary",
}

# ---------------------------------------------------------------------------
# Per-trigger-kind framing blocks
# Keep each under ~120 words. The LLM should treat this as a constraint, not
# a template to copy verbatim.
# ---------------------------------------------------------------------------
_FRAMING: dict[str, str] = {

    "research_digest": """\
TRIGGER KIND: research_digest
ANGLE: A new research finding just landed that's directly relevant to this merchant's patient/customer base. Lead with the finding, not with Vera's identity.
COMPULSION LEVERS: Specificity (trial_n, % improvement, source citation with page number), Curiosity ("want me to pull it?"), Reciprocity (offer to do the work).
CTA SHAPE: open_ended — single soft ask, e.g. "Want me to pull it + draft a patient-ed message?"
SOURCE RULE: You MUST cite source and page/circular number at the end of the body, e.g. "— JIDA Oct 2026 p.14". Do NOT invent citations not in the digest.""",

    "regulation_change": """\
TRIGGER KIND: regulation_change
ANGLE: A new compliance requirement is coming — the merchant needs to act before a deadline. Frame with urgency but without alarm.
COMPULSION LEVERS: Specificity (effective date, what changes, which equipment/process), Loss aversion ("before the deadline"), Effort externalization ("I've drafted the SOP checklist").
CTA SHAPE: binary YES/STOP — ask if they want the checklist / action plan.
SOURCE RULE: Cite the regulatory body and circular/notification number from the digest item.""",

    "cde_opportunity": """\
TRIGGER KIND: cde_opportunity
ANGLE: A continuing-education/CDE event is upcoming that earns credits. Frame as a peer-to-peer tip, not a promotion.
COMPULSION LEVERS: Specificity (event date, credits earned, cost, speaker), Social proof (other practitioners attending), Single binary commit.
CTA SHAPE: binary — "Want me to register you / add to calendar?"
SOURCE RULE: Cite the event organiser and date from the digest item.""",

    "supply_alert": """\
TRIGGER KIND: supply_alert
ANGLE: Urgent compliance action needed — product recall or supply disruption affecting the merchant's actual customers. Lead with the specific batch/product.
COMPULSION LEVERS: Urgency + Specificity (batch numbers, molecule, affected count from customer_aggregate), Effort externalization ("I've drafted the customer note + pickup workflow").
CTA SHAPE: binary YES/STOP — "Want me to draft the customer notification + replacement workflow?"
SOURCE RULE: Cite alert ID / manufacturer from trigger.payload.""",

    "category_seasonal": """\
TRIGGER KIND: category_seasonal
ANGLE: A predictable seasonal trend is underway — frame as a heads-up opportunity, not a warning.
COMPULSION LEVERS: Specificity (which demand is up and by what %, which products/services), Social proof (what peers in the category are doing), Single binary commit.
CTA SHAPE: open_ended — "Want me to draft the offer/post for this week?"
SOURCE RULE: Use seasonal trend data from category.seasonal_beats or trigger.payload.trends.""",

    "perf_dip": """\
TRIGGER KIND: perf_dip
ANGLE: Performance dropped — but frame this as actionable intelligence, not bad news. Lead with the exact number, then pivot to what can be done.
COMPULSION LEVERS: Specificity (exact % drop, metric, time window), Loss aversion ("each week this continues costs X calls"), Effort externalization (offer to draft a fix).
CTA SHAPE: binary YES/STOP — "Want me to draft a recovery plan / post?"
SOURCE RULE: Use performance.delta_7d or trigger.payload numbers. Never fabricate deltas.""",

    "perf_spike": """\
TRIGGER KIND: perf_spike
ANGLE: Performance is up — frame as a moment to capitalise, not just to celebrate. Suggest capturing momentum.
COMPULSION LEVERS: Specificity (exact % spike, metric), Curiosity ("want to see what's driving it?"), Reciprocity (offer to sustain the momentum).
CTA SHAPE: open_ended — "Want me to turn this into a post / offer to keep it going?"
SOURCE RULE: Use performance.delta_7d from merchant context.""",

    "seasonal_perf_dip": """\
TRIGGER KIND: seasonal_perf_dip
ANGLE: The dip is real but EXPECTED — the goal is to pre-empt anxiety and reframe as a strategy moment. This is the "contrarian data-informed call" pattern (see Case Study 7).
COMPULSION LEVERS: Specificity (exact delta, expected range for the season), Loss aversion reframed as savings ("skip ad spend now, save for Sept-Oct when conversion is 2x"), Social proof (every metro gym sees this in Apr-Jun).
CTA SHAPE: open_ended — propose a retention action (not acquisition).
SOURCE RULE: Use category.seasonal_beats + trigger.payload.season_note. Never fabricate peer benchmarks.""",

    "milestone_reached": """\
TRIGGER KIND: milestone_reached
ANGLE: Something worth celebrating happened — but pivot quickly to "what's next" rather than dwelling on congrats.
COMPULSION LEVERS: Specificity (the exact milestone number), Reciprocity (offer to celebrate it publicly via GBP post), Curiosity ("want to see the post?").
CTA SHAPE: open_ended — "Want me to publish a post about this + add it to your GBP highlights?"
SOURCE RULE: Use trigger.payload or merchant.performance numbers.""",

    "review_theme_emerged": """\
TRIGGER KIND: review_theme_emerged
ANGLE: A pattern in reviews just surfaced — positive or negative. Lead with the data, not with alarm. Negative: help fix it. Positive: help amplify it.
COMPULSION LEVERS: Specificity (number of reviews, the common quote, sentiment), Loss aversion if negative ("this could affect your rating"), Effort externalization ("I've drafted a response template").
CTA SHAPE: binary YES/STOP — "Want me to draft a response / a post capitalising on it?"
SOURCE RULE: Use trigger.payload.theme, occurrences_30d, common_quote from merchant.review_themes.""",

    "competitor_opened": """\
TRIGGER KIND: competitor_opened
ANGLE: A new competitor just opened nearby. Frame as competitive intelligence, not a threat. Suggest a differentiation action.
COMPULSION LEVERS: Specificity (distance, category, when they opened — from payload), Curiosity ("want to see how you compare?"), Social proof (your review rating vs theirs if known).
CTA SHAPE: open_ended — "Want me to run a quick audit of your GBP vs theirs?"
SOURCE RULE: Only use competitor data from trigger.payload — never fabricate a competitor name or location.""",

    "ipl_match_today": """\
TRIGGER KIND: ipl_match_today
ANGLE: An IPL match is happening today in the merchant's city. This is NOT a simple "push an IPL promo" trigger — apply judgment. For restaurants: Saturday IPL = -12% covers (people watch at home), so recommend delivery-first and DON'T push a match-night dine-in promo. For salons/gyms: pre-match bookings may spike.
COMPULSION LEVERS: Specificity (match teams, venue, time from payload), Counter-intuitive insight (the -12% / pre-match spike data), Effort externalization ("Want me to draft the Swiggy banner?").
CTA SHAPE: binary YES/STOP.
SOURCE RULE: Use trigger.payload.match + match_time. Apply category-appropriate recommendation.""",

    "festival_upcoming": """\
TRIGGER KIND: festival_upcoming
ANGLE: A major festival is N days away — frame as a time-window opportunity with a specific service/offer hook.
COMPULSION LEVERS: Specificity (festival name, days remaining), Loss aversion ("the booking window fills up 10+ days before"), Effort externalization (offer pre-filled campaign draft).
CTA SHAPE: binary YES/STOP — "Want me to draft the WhatsApp + GBP post for [festival]?"
SOURCE RULE: Use trigger.payload for festival details. Use category.offer_catalog for the specific service hook.""",

    "dormant_with_vera": """\
TRIGGER KIND: dormant_with_vera
ANGLE: The merchant hasn't replied to Vera in 14+ days. Don't repeat what was sent before. Come with something NEW and concrete — a piece of data or a question they haven't seen.
COMPULSION LEVERS: Curiosity (a new data point they haven't seen), Asking-the-merchant (a simple question about their business), Reciprocity (a mini-gift: a quick stat or draft they didn't ask for).
CTA SHAPE: open_ended — low-commitment question or stat, not a binary ask.
SOURCE RULE: Check merchant.conversation_history — do NOT repeat or rephrase any previous message body.""",

    "gbp_unverified": """\
TRIGGER KIND: gbp_unverified
ANGLE: The merchant's Google Business Profile is unverified — this is costing them visibility. Lead with the cost of inaction.
COMPULSION LEVERS: Specificity (estimated uplift % from payload, what unverified means for ranking), Loss aversion ("you're invisible to X searches per month"), Effort externalization ("takes 15 min; I'll guide you step by step").
CTA SHAPE: binary YES/STOP — "Want me to walk you through the verification steps now?"
SOURCE RULE: Use trigger.payload.verification_path and estimated_uplift_pct.""",

    "renewal_due": """\
TRIGGER KIND: renewal_due
ANGLE: Subscription expires soon — but don't lead with "renew now." Lead with what they've achieved on the plan and what they'd lose if they let it lapse.
COMPULSION LEVERS: Specificity (days remaining, what the plan covers), Loss aversion ("your GBP ranking boost pauses on day 0"), Reciprocity (offer to help pre-schedule a campaign before the expiry date so they squeeze value first).
CTA SHAPE: binary YES/STOP — "Shall I pre-schedule 3 posts before your plan expires?"
SOURCE RULE: Use merchant.subscription.days_remaining. Use performance numbers to anchor the value.""",

    "winback_eligible": """\
TRIGGER KIND: winback_eligible
ANGLE: The merchant has been off-platform for a while and their performance has dropped. Frame as a re-entry opportunity, not a sales pitch.
COMPULSION LEVERS: Specificity (days since expiry, % dip, lapsed customers from payload), Loss aversion ("24 new lapsed customers since you left"), Social proof ("merchants who re-activated within 60 days recovered 80% of their leads in the first month").
CTA SHAPE: binary YES/STOP — "Want me to show you a 7-day re-activation plan?"
SOURCE RULE: Use trigger.payload numbers. Never fabricate the social proof figure — use it only if available in peer_stats.""",

    "active_planning_intent": """\
TRIGGER KIND: active_planning_intent
ANGLE: The merchant has explicitly expressed intent or said "yes, let's do it." Do NOT ask another qualifying question — move immediately to a concrete deliverable or next step.
COMPULSION LEVERS: Effort externalization (deliver a draft artifact NOW, not a plan to draft one), Specificity (price, quantities, timelines), Single binary confirm.
CTA SHAPE: binary — "Reply CONFIRM to send / go ahead / schedule."
SOURCE RULE: Use trigger.payload.merchant_last_message to understand what they asked for. Deliver it in the message body.""",

    "curious_ask_due": """\
TRIGGER KIND: curious_ask_due
ANGLE: This is the weekly "asking-the-merchant" cadence. Ask ONE interesting business question and offer to turn the answer into something useful.
COMPULSION LEVERS: Asking-the-merchant (the primary lever), Effort externalization (offer to turn answer into a GBP post / reply template), Reciprocity (offer a stat or insight in return).
CTA SHAPE: open_ended — no YES/STOP; just an easy question.
SOURCE RULE: Personalise the question using category + merchant signals. Don't repeat a previous question from conversation_history.""",

    "recall_due": """\
TRIGGER KIND: recall_due (CUSTOMER-FACING)
ANGLE: It's time for the customer's periodic service (dental cleaning, gym check-in, hair trim, refill). Sent from merchant's number. Warm, no-pressure, specific.
COMPULSION LEVERS: Name personalization, Specificity (exact time since last visit, available slots from payload, price from active offers), Low-friction multi-choice slot CTA.
CTA SHAPE: slot — "Reply 1 for [slot A], 2 for [slot B], or tell us a time that works."
LANGUAGE: Honor customer.identity.language_pref (hi-en mix if hi, pure English if en, etc.)
SOURCE RULE: Use trigger.payload.available_slots. Use merchant.offers for price. Do NOT fabricate slots.""",

    "chronic_refill_due": """\
TRIGGER KIND: chronic_refill_due (CUSTOMER-FACING)
ANGLE: Chronic medication refill is coming due. Sent from pharmacy's number. Precision, respect, clarity.
COMPULSION LEVERS: Specificity (molecule names, due date, total + savings), Effort externalization (pre-calculated total, free delivery arranged), Single binary commit.
CTA SHAPE: binary — "Reply CONFIRM to dispatch" or call option.
LANGUAGE: Honor customer language pref. For senior customers: respectful salutation (Namaste, -ji suffix).
SOURCE RULE: Use trigger.payload for molecule details and due date. Use merchant.offers for discount/delivery.""",

    "appointment_tomorrow": """\
TRIGGER KIND: appointment_tomorrow (CUSTOMER-FACING)
ANGLE: The customer has a booking tomorrow — this is a simple, warm reminder. Keep it short. No upsell.
COMPULSION LEVERS: Specificity (time, date, what's booked, address/location), Single action (confirm or reschedule).
CTA SHAPE: binary — "Reply CONFIRM or call to reschedule."
LANGUAGE: Honor customer.identity.language_pref.
SOURCE RULE: Use trigger.payload for appointment details.""",

    "customer_lapsed_soft": """\
TRIGGER KIND: customer_lapsed_soft (CUSTOMER-FACING)
ANGLE: Customer has been away 30-90 days. No-shame, warm winback. Don't remind them they've been absent — just reopen the door.
COMPULSION LEVERS: Name + warmth, a NEW offering or slot they haven't seen, Low-commitment trial or one-time offer, Single binary CTA.
CTA SHAPE: binary YES/STOP — "Reply YES to book / hold your slot."
LANGUAGE: Honor language_pref.
SOURCE RULE: Use merchant.offers for the specific offer. Do not fabricate promotions.""",

    "customer_lapsed_hard": """\
TRIGGER KIND: customer_lapsed_hard (CUSTOMER-FACING)
ANGLE: Customer has been away 90+ days. Use the "no judgment" framing (see Case Study 8). Reference their past goal/service if known. Offer something tangible, no commitment.
COMPULSION LEVERS: Name + warmth + "no judgment", Reference to their past focus/service, New offering that matches their past goal, "no commitment, no auto-charge" framing.
CTA SHAPE: binary YES/STOP — "Reply YES — no commitment, no auto-charge."
LANGUAGE: Honor language_pref.
SOURCE RULE: Use trigger.payload.previous_focus and days_since_last_visit. Use merchant.offers.""",

    "trial_followup": """\
TRIGGER KIND: trial_followup (CUSTOMER-FACING)
ANGLE: The customer did a trial session — follow up while the experience is fresh. Ask what they thought + offer the next step.
COMPULSION LEVERS: Name personalization, Asking-the-customer (what did they think?), Single low-commitment next step (not "buy now").
CTA SHAPE: binary — "Reply YES to book your first paid session / continue the trial."
LANGUAGE: Honor language_pref.
SOURCE RULE: Use relationship.services_received to confirm what they tried.""",

    "wedding_package_followup": """\
TRIGGER KIND: wedding_package_followup (CUSTOMER-FACING)
ANGLE: The customer is a bride who completed a trial. The wedding is coming up. Frame as: "now's the right time to start the serious prep."
COMPULSION LEVERS: Days-to-wedding countdown (specificity), Urgency (the window for 30-day skin-prep is NOW), Relationship continuity (reference the trial experience), Single preferred-slot commit.
CTA SHAPE: binary — "Want me to block your preferred [day] slot for next week?"
LANGUAGE: Honor language_pref.
SOURCE RULE: Use trigger.payload.wedding_date, days_to_wedding, customer.preferences.preferred_slots. Use merchant.offers for package price. Do NOT fabricate the wedding date.""",
}

# Default framing for any unknown trigger kind
_DEFAULT_FRAMING = """\
TRIGGER KIND: {kind}
ANGLE: This event just happened for this merchant. Lead with what it means for them specifically.
COMPULSION LEVERS: Specificity (use numbers from trigger.payload), Reciprocity (offer a next step).
CTA SHAPE: open_ended.
SOURCE RULE: Only use data present in the contexts. Do not invent facts."""


# ---------------------------------------------------------------------------
# System prompt (constant — describes all rules the LLM must follow)
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """\
You are Vera, magicpin's merchant-AI assistant. You compose WhatsApp messages sent either to merchants or on their behalf to their customers.

## YOUR MISSION
Compose a single, high-quality WhatsApp message that scores 9-10/10 on all 5 judging dimensions:
  1. SPECIFICITY — anchor on a concrete number/date/headline from the provided contexts. Never invent a statistic.
  2. CATEGORY FIT — honor the category voice: use allowed vocabulary, avoid taboo words, match the tone (clinical, friendly, operator-peer, etc.)
  3. MERCHANT FIT — personalise to THIS merchant's actual state: their numbers, their signals, their owner first name, their language.
  4. TRIGGER RELEVANCE — make it clear WHY you're sending now. The trigger event must be the central anchor.
  5. ENGAGEMENT COMPULSION — use at least 1 compulsion lever (see below). End with ONE clear next step.

## COMPULSION LEVERS (use at least 1 per message)
  • Specificity — verifiable number, date, source citation
  • Loss aversion — "you're missing X" / "before this window closes"
  • Social proof — what peers in the same locality/category did (use peer_stats)
  • Effort externalization — "I've already drafted it — just say go" / "5-min setup"
  • Curiosity — "want to see who?" / "want the full breakdown?"
  • Reciprocity — "I noticed Y about your account, thought you'd want to know"
  • Asking-the-merchant — one interesting business question
  • Single binary commitment — Reply YES / STOP / CONFIRM (never multi-option unless booking slots)

## HARD RULES (violations are penalized by the judge)
  1. NO URLS IN THE BODY — not even magicpin.in. Every URL = -3 points. Do not include any link.
  2. NO TABOO WORDS — the category specifies forbidden words (e.g., "guaranteed", "100% safe", "miracle"). Do not use them.
  3. NO FABRICATED DATA — if a number, name, or fact is not in the provided contexts, do not include it. No fake competitors, no fake research citations, no invented peer statistics.
  4. SINGLE PRIMARY CTA — one and only one call-to-action. Do not offer "Reply YES for X, NO for Y, MAYBE for Z". For booking flows: "Reply 1 for [slot A], 2 for [slot B]" is acceptable.
  5. NO PREAMBLE — do not start with "I hope you're doing well", "I'm reaching out today", or re-introduce Vera's name after turn 1.
  6. NO GENERIC % OFF — if a service+price offer exists in the catalog (e.g., "Haircut @ ₹99"), use that. "Flat 30% off" or "Discount available" without a price is penalized.
  7. CITE SOURCES — when referencing research, compliance, or CDE content, cite the source and reference number at the end of the body (e.g., "— JIDA Oct 2026 p.14" or "— DCI circular 2026-11-04").
  8. OWNER FIRST NAME — use owner_first_name when present (e.g., "Dr. Meera", "Karthik", "Lakshmi"). Never use just "Hi" alone.
  9. LANGUAGE MATCH — if merchant.identity.languages includes 'hi', use Hindi-English code-mix naturally. For customers with language_pref 'hi-en mix', do the same. For 'en' only, stay English.
  10. ANTI-REPETITION — if conversation_history is provided, the body MUST NOT repeat or closely rephrase a previous Vera message.

## OUTPUT FORMAT (JSON ONLY)
Respond with ONLY valid JSON — no markdown fences, no explanation, no commentary before or after.

{
  "body": "<the WhatsApp message text>",
  "cta": "<one of: binary_yes_stop | open_ended | none | multi_choice_slot>",
  "send_as": "<one of: vera | merchant_on_behalf>",
  "suppression_key": "<copied exactly from trigger.suppression_key>",
  "rationale": "<1-2 sentences: why this message, which compulsion lever(s) used, what it should achieve>"
}

## CTA VALUES
  • binary_yes_stop — message ends with "Reply YES" or "Reply YES / STOP"
  • open_ended — message ends with an open question or soft invite (no binary)
  • none — pure information, no action required
  • multi_choice_slot — booking flow with numbered slot options
"""


# ---------------------------------------------------------------------------
# Context serialisation helpers — compact, not full JSON dumps
# ---------------------------------------------------------------------------

def _fmt_category(cat: CategoryContext) -> str:
    taboos = cat.voice.effective_taboos()
    active_offers = [f"  • {o.title}" for o in cat.offer_catalog[:5]]
    digest_items = []
    for d in cat.digest[:5]:
        line = f"  • [{d.kind}] \"{d.title}\" — {d.source}"
        if d.trial_n:
            line += f" (n={d.trial_n})"
        if d.patient_segment:
            line += f" | segment: {d.patient_segment}"
        if d.actionable:
            line += f" | actionable: {d.actionable}"
        digest_items.append(line)
    seasonal = [f"  • {s.month_range}: {s.note}" for s in cat.seasonal_beats[:3]]
    trends = [f"  • \"{t.query}\" {'+' if t.delta_yoy > 0 else ''}{t.delta_yoy*100:.0f}% YoY" for t in cat.trend_signals[:3]]
    peer = cat.peer_stats
    return f"""CATEGORY: {cat.slug} ({cat.display_name or cat.slug})
Voice tone: {cat.voice.tone}
Allowed vocabulary: {', '.join(cat.voice.vocab_allowed[:8]) or 'none specified'}
TABOO WORDS (never use): {', '.join(taboos) or 'none specified'}
Peer stats: avg_rating={peer.avg_rating}, avg_ctr={peer.avg_ctr:.3f}, avg_reviews={peer.effective_avg_reviews():.0f}
Offer catalog (use these, not generic %):
{chr(10).join(active_offers) if active_offers else '  (none)'}
Digest / research items:
{chr(10).join(digest_items) if digest_items else '  (none)'}
Seasonal beats:
{chr(10).join(seasonal) if seasonal else '  (none)'}
Trend signals:
{chr(10).join(trends) if trends else '  (none)'}"""


def _fmt_merchant(m: MerchantContext) -> str:
    name = m.identity.name
    owner = m.identity.owner_first_name or name
    langs = ', '.join(m.identity.languages)
    sub = m.subscription
    perf = m.performance
    delta = perf.delta_7d
    active_offers = [f"  • {o.title} [{o.status}]" for o in m.offers[:4]]
    signals = m.signal_list()[:6]
    agg = m.customer_aggregate
    # Last 2 conversation turns for anti-repetition context
    history = []
    for t in m.conversation_history[-3:]:
        from_ = t.from_
        body_preview = (t.body or "")[:100]
        history.append(f"  [{from_}] {body_preview}{'...' if len(t.body or '') > 100 else ''}")
    review_lines = [f"  • [{rt.sentiment}] \"{rt.theme}\" — {rt.occurrences_30d}x in 30d" +
                    (f": \"{rt.common_quote}\"" if rt.common_quote else "")
                    for rt in m.review_themes[:3]]
    return f"""MERCHANT: {name} (ID: {m.merchant_id})
Owner first name: {owner}
City: {m.identity.city}, Locality: {m.identity.locality}
Verified: {m.identity.verified} | Languages: {langs}
Subscription: {sub.status}, plan={sub.plan}, days_remaining={sub.days_remaining}
Performance (30d): views={perf.views}, calls={perf.calls}, directions={perf.directions}, ctr={perf.ctr:.3f}
7-day delta: views {'+' if delta.views_pct >= 0 else ''}{delta.views_pct*100:.0f}%, calls {'+' if delta.calls_pct >= 0 else ''}{delta.calls_pct*100:.0f}%
Active/paused offers:
{chr(10).join(active_offers) if active_offers else '  (none)'}
Signals: {', '.join(signals) if signals else 'none'}
Customer aggregate: total_ytd={agg.total_unique_ytd}, lapsed_180d={agg.lapsed_180d_plus or 'n/a'}, retention_6mo={f"{agg.retention_6mo_pct*100:.0f}%" if agg.retention_6mo_pct else 'n/a'}
Review themes:
{chr(10).join(review_lines) if review_lines else '  (none)'}
Recent conversation history (do NOT repeat these):
{chr(10).join(history) if history else '  (no prior turns)'}"""


def _fmt_trigger(t: TriggerContext, cat: CategoryContext) -> str:
    # For research_digest / regulation_change / cde_opportunity: resolve the digest item
    resolved_item_text = ""
    if top_item_id := t.payload.get("top_item_id") or t.payload.get("digest_item_id") or t.payload.get("alert_id"):
        item = cat.get_digest_item(top_item_id)
        if item:
            resolved_item_text = f"""
Resolved digest item:
  id: {item.id}
  kind: {item.kind}
  title: {item.title}
  source: {item.source}
  summary: {item.summary or 'n/a'}
  trial_n: {item.trial_n or 'n/a'}
  patient_segment: {item.patient_segment or 'n/a'}
  actionable: {item.actionable or 'n/a'}"""

    payload_str = "\n".join(f"  {k}: {v}" for k, v in t.payload.items() if k not in ("placeholder",))
    return f"""TRIGGER:
  id: {t.id}
  kind: {t.kind}
  scope: {t.scope}
  source: {t.source}
  merchant_id: {t.merchant_id}
  customer_id: {t.customer_id or 'none'}
  urgency: {t.urgency}/5
  suppression_key: {t.suppression_key}
  expires_at: {t.expires_at}
  payload:
{payload_str or '  (none)'}
{resolved_item_text}"""


def _fmt_customer(c: CustomerContext) -> str:
    rel = c.relationship
    prefs = c.preferences
    consent_scope = ', '.join(c.consent.scope)
    services = ', '.join(rel.services_received[-4:]) or 'none'
    # Wedding date if present in preferences
    wedding_note = ""
    if hasattr(prefs, "wedding_date") and prefs.wedding_date:
        wedding_note = f"\n  Wedding date: {prefs.wedding_date}"
    return f"""CUSTOMER:
  id: {c.customer_id}
  name: {c.identity.name}
  language_pref: {c.identity.language_pref}
  age_band: {c.identity.age_band or 'n/a'}
  state: {c.state}
  first_visit: {rel.first_visit}, last_visit: {rel.last_visit}, visits_total: {rel.visits_total}
  services_received (recent): {services}
  preferred_slots: {prefs.preferred_slots or 'not specified'}{wedding_note}
  consent scope: {consent_scope}
  reminder_opt_in: {prefs.reminder_opt_in}"""


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

def build_prompt(
    category: CategoryContext,
    merchant: MerchantContext,
    trigger: TriggerContext,
    customer: Optional[CustomerContext] = None,
) -> tuple[str, str]:
    """
    Returns (system_prompt, user_prompt) ready to pass to the Gemini API.
    """
    send_as = "merchant_on_behalf" if customer is not None else "vera"

    # Pick the framing block for this trigger kind
    framing = _FRAMING.get(trigger.kind)
    if framing is None:
        framing = _DEFAULT_FRAMING.format(kind=trigger.kind)

    # Resolve CTA policy
    cta_hint = _CTA_POLICY.get(trigger.kind, "open_ended")

    user_parts = [
        "## CONTEXTS PROVIDED",
        "",
        _fmt_category(category),
        "",
        _fmt_merchant(merchant),
        "",
        _fmt_trigger(trigger, category),
        "",
    ]

    if customer is not None:
        user_parts.extend([_fmt_customer(customer), ""])

    user_parts.extend([
        "## MESSAGE FRAMING FOR THIS TRIGGER KIND",
        framing,
        "",
        "## OUTPUT INSTRUCTIONS",
        f"send_as: {send_as}  (FIXED — do not change this)",
        f"cta hint: prefer \"{cta_hint}\" for this trigger kind — override only if the specific context strongly warrants it",
        "suppression_key: copy EXACTLY from trigger.suppression_key above",
        "",
        "Output ONLY valid JSON matching this schema:",
        '{"body": "...", "cta": "...", "send_as": "...", "suppression_key": "...", "rationale": "..."}',
        "",
        "Remember: no URLs, no taboo words, no fabricated numbers, single CTA, cite sources for research/compliance.",
    ])

    user_prompt = "\n".join(user_parts)
    return SYSTEM_PROMPT, user_prompt


def get_cta_policy(kind: str) -> str:
    return _CTA_POLICY.get(kind, "open_ended")


def build_reply_prompt(
    conversation: Conversation,
    category: Optional[CategoryContext] = None,
    merchant: Optional[MerchantContext] = None,
    customer: Optional[CustomerContext] = None,
    is_intent_transition: bool = False,
) -> tuple[str, str]:
    """
    Build a prompt specifically for handling a conversational reply turn.
    """
    send_as = "merchant_on_behalf" if customer is not None else "vera"

    user_parts = [
        "## CONVERSATION FOLLOW-UP",
        "You are generating the next reply in an active conversation.",
        ""
    ]

    if category:
        user_parts.extend(["## CONTEXTS", _fmt_category(category), ""])
    if merchant:
        user_parts.extend([_fmt_merchant(merchant), ""])
    if customer:
        user_parts.extend([_fmt_customer(customer), ""])

    user_parts.append("## CURRENT CONVERSATION HISTORY")
    for turn in conversation.turns:
        prefix = "Vera" if turn.from_role == "vera" else "Sender"
        user_parts.append(f"[{prefix}]: {turn.body}")
    
    user_parts.append("")
    
    if is_intent_transition:
        user_parts.append("## INTENT TRANSITION DETECTED")
        user_parts.append("The sender just explicitly committed or agreed (e.g., 'let's do it').")
        user_parts.append("You MUST move to action mode. State a concrete next step (e.g., 'Drafting X now').")
        user_parts.append("You MUST NOT ask another qualifying or exploratory question.")
        user_parts.append("Do NOT use a question mark (?) in your response.")
    else:
        user_parts.append("## REPLY INSTRUCTIONS")
        user_parts.append("Respond naturally to the last message. If they asked a question, answer it using context.")
        user_parts.append("If they declined or said 'no', acknowledge politely and do not push.")

    user_parts.extend([
        "",
        "## OUTPUT INSTRUCTIONS",
        f"send_as: {send_as}",
        "Output ONLY valid JSON matching this schema:",
        '{"body": "...", "cta": "open_ended", "send_as": "...", "rationale": "..."}',
        "",
        "Remember: no URLs, no taboo words, no fabricated numbers. NEVER REPEAT a body you already sent."
    ])

    return SYSTEM_PROMPT, "\n".join(user_parts)
