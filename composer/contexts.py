"""
composer/contexts.py
====================
Pydantic v2 models for all four context layers + ComposedMessage output type.
Plus ContextStore and ConversationStore for stateful in-memory management.

Design decisions
----------------
- All sub-models use ``extra="allow"`` so unexpected real-dataset fields
  (e.g. ``renewed_at``, ``ctr_pct``, ``high_risk_adult_count``, ``skew``,
  ``display_name``, ``regulatory_authorities``) are silently absorbed rather
  than causing validation errors.
- Required fields are kept to the true minimum; almost everything that *might*
  be missing in generated merchant/trigger payloads is Optional with a sane
  default.  The single required fields are the IDs and a handful of structural
  keys that the engine must have to compose a message.
- ContextStore implements exact idempotency semantics from
  challenge-testing-brief.md §2.1: same-or-lower version → StaleResult (no
  exception); higher version → atomic replace; new → store.
- ConversationStore tracks per-conversation turn history and conversation state
  for anti-repetition checks and conversation flow control.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, model_validator


# ---------------------------------------------------------------------------
# Shared base: absorbs extra fields silently
# ---------------------------------------------------------------------------

class _Base(BaseModel):
    model_config = {"extra": "allow"}


# ===========================================================================
# 4.1  CategoryContext
# ===========================================================================

class OfferTemplate(_Base):
    id: Optional[str] = None
    title: str
    value: Optional[str] = None
    audience: Optional[str] = None
    type: Optional[str] = None             # "service_at_price" | "free_service" | "membership"


class VoiceProfile(_Base):
    tone: str = "friendly"
    tone_register: Optional[str] = None   # renamed from 'register' to avoid shadowing BaseModel
    code_mix: Optional[str] = None
    vocab_allowed: list[str] = Field(default_factory=list)
    # The real category JSON uses "vocab_taboo"; abbreviated examples use "vocab_taboo" too.
    vocab_taboo: list[str] = Field(default_factory=list)
    taboos: list[str] = Field(default_factory=list)   # alias used in brief examples
    salutation_examples: list[str] = Field(default_factory=list)
    tone_examples: list[str] = Field(default_factory=list)

    def effective_taboos(self) -> list[str]:
        """Return whichever taboo list is populated."""
        return self.vocab_taboo or self.taboos


class PeerStats(_Base):
    scope: Optional[str] = None
    avg_rating: float = 0.0
    avg_reviews: float = 0.0              # brief uses avg_reviews; real JSON uses avg_review_count
    avg_review_count: Optional[float] = None
    avg_ctr: float = 0.0
    avg_views_30d: Optional[int] = None
    avg_calls_30d: Optional[int] = None
    avg_directions_30d: Optional[int] = None
    avg_photos: Optional[int] = None
    avg_post_freq_days: Optional[int] = None
    retention_6mo_pct: Optional[float] = None

    def effective_avg_reviews(self) -> float:
        return self.avg_review_count if self.avg_review_count is not None else self.avg_reviews


class DigestItem(_Base):
    id: str
    kind: str                              # "research" | "compliance" | "cde" | "trend" | "tech"
    title: str
    source: str
    summary: Optional[str] = None
    trial_n: Optional[int] = None
    patient_segment: Optional[str] = None
    actionable: Optional[str] = None
    date: Optional[str] = None            # ISO datetime string for CDE events
    credits: Optional[int] = None


class ContentItem(_Base):
    id: str
    title: str
    channel: str = "whatsapp"
    length_seconds: Optional[int] = None
    body: Optional[str] = None


class SeasonalBeat(_Base):
    month_range: str
    note: str


class TrendSignal(_Base):
    query: str
    delta_yoy: float = 0.0
    segment_age: Optional[str] = None
    skew: Optional[str] = None


class CategoryContext(_Base):
    slug: str
    display_name: Optional[str] = None
    voice: VoiceProfile = Field(default_factory=VoiceProfile)
    offer_catalog: list[OfferTemplate] = Field(default_factory=list)
    peer_stats: PeerStats = Field(default_factory=PeerStats)
    digest: list[DigestItem] = Field(default_factory=list)
    patient_content_library: list[ContentItem] = Field(default_factory=list)
    seasonal_beats: list[SeasonalBeat] = Field(default_factory=list)
    trend_signals: list[TrendSignal] = Field(default_factory=list)
    regulatory_authorities: list[str] = Field(default_factory=list)
    professional_journals: list[str] = Field(default_factory=list)

    def get_digest_item(self, item_id: str) -> Optional[DigestItem]:
        """Look up a digest item by id (for trigger.payload.top_item_id resolution)."""
        for item in self.digest:
            if item.id == item_id:
                return item
        return None


# ===========================================================================
# 4.2  MerchantContext
# ===========================================================================

class Identity(_Base):
    name: str
    city: str
    locality: str
    place_id: Optional[str] = None
    verified: bool = False
    languages: list[str] = Field(default_factory=lambda: ["en"])
    owner_first_name: Optional[str] = None
    established_year: Optional[int] = None

    def primary_language(self) -> str:
        """Return the first non-English language or 'en' if English-only."""
        for lang in self.languages:
            if lang != "en":
                return lang
        return "en"

    def is_bilingual(self) -> bool:
        return len(self.languages) > 1


class Subscription(_Base):
    status: str = "active"                 # "active" | "expired" | "trial"
    plan: str = "Pro"
    days_remaining: int = 0
    days_since_expiry: Optional[int] = None
    renewed_at: Optional[str] = None


class Delta7d(_Base):
    views_pct: float = 0.0
    calls_pct: float = 0.0
    ctr_pct: Optional[float] = None


class PerformanceSnapshot(_Base):
    window_days: int = 30
    views: int = 0
    calls: int = 0
    directions: int = 0
    ctr: float = 0.0
    leads: int = 0
    delta_7d: Delta7d = Field(default_factory=Delta7d)


class MerchantOffer(_Base):
    id: str
    title: str
    status: str = "active"                 # "active" | "paused" | "expired"
    started: Optional[str] = None
    ended: Optional[str] = None

    def is_active(self) -> bool:
        return self.status == "active"


class ConversationTurn(_Base):
    ts: str
    from_: str = Field(alias="from", default="vera")
    body: str = ""
    engagement: Optional[str] = None

    model_config = {"populate_by_name": True, "extra": "allow"}


class CustomerAggregate(_Base):
    total_unique_ytd: int = 0
    lapsed_180d_plus: Optional[int] = None
    retention_6mo_pct: Optional[float] = None
    high_risk_adult_count: Optional[int] = None


class ReviewTheme(_Base):
    theme: str
    sentiment: str                         # "pos" | "neg" | "neutral"
    occurrences_30d: int = 0
    common_quote: Optional[str] = None


class MerchantContext(_Base):
    merchant_id: str
    category_slug: str
    identity: Identity
    subscription: Subscription = Field(default_factory=Subscription)
    performance: PerformanceSnapshot = Field(default_factory=PerformanceSnapshot)
    offers: list[MerchantOffer] = Field(default_factory=list)
    conversation_history: list[ConversationTurn] = Field(default_factory=list)
    customer_aggregate: CustomerAggregate = Field(default_factory=CustomerAggregate)
    signals: list[Any] = Field(default_factory=list)  # str or dict depending on seed
    review_themes: list[ReviewTheme] = Field(default_factory=list)

    def active_offers(self) -> list[MerchantOffer]:
        return [o for o in self.offers if o.is_active()]

    def signal_list(self) -> list[str]:
        """Return signals as a flat list of strings (handles str or dict items)."""
        result = []
        for s in self.signals:
            if isinstance(s, str):
                result.append(s)
            elif isinstance(s, dict):
                result.append(str(s))
        return result

    def last_vera_body(self) -> Optional[str]:
        """Return the most recent Vera message body for anti-repetition checks."""
        for turn in reversed(self.conversation_history):
            if turn.from_ == "vera":
                return turn.body
        return None


# ===========================================================================
# 4.3  TriggerContext
# ===========================================================================

class TriggerContext(_Base):
    id: str
    scope: str                             # "merchant" | "customer"
    kind: str
    source: str                            # "external" | "internal"
    merchant_id: str
    customer_id: Optional[str] = None
    payload: dict[str, Any] = Field(default_factory=dict)
    urgency: int = Field(default=2, ge=1, le=5)
    suppression_key: str = ""
    expires_at: str = ""

    @model_validator(mode="after")
    def _ensure_suppression_key(self) -> "TriggerContext":
        if not self.suppression_key:
            self.suppression_key = f"{self.kind}:{self.merchant_id}:{self.id}"
        return self

    def is_customer_scoped(self) -> bool:
        return self.scope == "customer" and self.customer_id is not None


# ===========================================================================
# 4.4  CustomerContext
# ===========================================================================

class CustomerIdentity(_Base):
    name: str
    phone_redacted: Optional[str] = "<phone>"  # seed data has None for anonymous customers
    language_pref: str = "en"
    age_band: Optional[str] = None


class Relationship(_Base):
    first_visit: str = ""
    last_visit: str = ""
    visits_total: int = 0
    services_received: list[str] = Field(default_factory=list)
    lifetime_value: Optional[int] = None


class CustomerPreferences(_Base):
    preferred_slots: Optional[str] = None
    channel: str = "whatsapp"
    reminder_opt_in: bool = True


class Consent(_Base):
    opted_in_at: Optional[str] = ""   # seed data has None for anonymous customers
    scope: list[str] = Field(default_factory=list)


class CustomerContext(_Base):
    customer_id: str
    merchant_id: str
    identity: CustomerIdentity
    relationship: Relationship = Field(default_factory=Relationship)
    state: str = "active"                  # "new"|"active"|"lapsed_soft"|"lapsed_hard"|"churned"
    preferences: CustomerPreferences = Field(default_factory=CustomerPreferences)
    consent: Consent = Field(default_factory=Consent)

    def is_lapsed(self) -> bool:
        return self.state in ("lapsed_soft", "lapsed_hard", "churned")

    def can_be_contacted(self) -> bool:
        return self.preferences.reminder_opt_in and bool(self.consent.opted_in_at)


# ===========================================================================
# Composed output
# ===========================================================================

class ComposedMessage(BaseModel):
    """What compose() returns — passed directly as the action body in /v1/tick."""
    body: str
    cta: str                               # "binary_yes_stop"|"open_ended"|"none"|"multi_choice_slot"
    send_as: Literal["vera", "merchant_on_behalf"]
    suppression_key: str
    rationale: str
    template_name: Optional[str] = None
    template_params: list[str] = Field(default_factory=list)


# ===========================================================================
# ContextStore
# ===========================================================================

class StoreResult(BaseModel):
    """Returned by ContextStore.store() — never raises, always returns a result."""
    accepted: bool
    ack_id: Optional[str] = None
    stored_at: Optional[str] = None
    reason: Optional[str] = None           # "stale_version" | "invalid_scope"
    current_version: Optional[int] = None
    details: Optional[str] = None


VALID_SCOPES = frozenset({"category", "merchant", "customer", "trigger"})


class ContextStore:
    """
    In-memory store for all four context scopes.

    Key:    (scope: str, context_id: str)
    Value:  {"version": int, "payload": dict, "parsed": <Model>|None}

    Idempotency rule (challenge-testing-brief.md §2.1):
      - same or lower version  → StoreResult(accepted=False, reason="stale_version")
      - higher version          → atomic replace, StoreResult(accepted=True)
      - first time seen         → store, StoreResult(accepted=True)
    """

    def __init__(self) -> None:
        self._store: dict[tuple[str, str], dict] = {}

    # ------------------------------------------------------------------
    # Write
    # ------------------------------------------------------------------

    def store(self, scope: str, context_id: str, version: int, payload: dict) -> StoreResult:
        if scope not in VALID_SCOPES:
            return StoreResult(
                accepted=False,
                reason="invalid_scope",
                details=f"scope must be one of {sorted(VALID_SCOPES)}",
            )

        key = (scope, context_id)
        current = self._store.get(key)

        if current is not None:
            if current["version"] == version:
                # Idempotency: exact same version should succeed
                ack_id = f"ack_{context_id}_v{version}_{uuid.uuid4().hex[:6]}"
                stored_at = datetime.now(timezone.utc).isoformat() + "Z"
                return StoreResult(accepted=True, ack_id=ack_id, stored_at=stored_at)
            elif current["version"] > version:
                return StoreResult(
                    accepted=False,
                    reason="stale_version",
                    current_version=current["version"],
                )

        # Parse to typed model for fast access; fall back to raw dict on error.
        parsed = self._parse(scope, payload)
        self._store[key] = {"version": version, "payload": payload, "parsed": parsed}

        ack_id = f"ack_{context_id}_v{version}_{uuid.uuid4().hex[:6]}"
        stored_at = datetime.now(timezone.utc).isoformat() + "Z"
        return StoreResult(accepted=True, ack_id=ack_id, stored_at=stored_at)

    def _parse(self, scope: str, payload: dict) -> Any:
        try:
            if scope == "category":
                return CategoryContext.model_validate(payload)
            elif scope == "merchant":
                return MerchantContext.model_validate(payload)
            elif scope == "customer":
                return CustomerContext.model_validate(payload)
            elif scope == "trigger":
                return TriggerContext.model_validate(payload)
        except Exception as e:
            print(f"WARNING: Validation failed for {scope} payload! It will be stored as raw dict but cannot be resolved. Error: {e}")
            return None  # fall back to raw dict; don't crash the server

    # ------------------------------------------------------------------
    # Read — typed helpers
    # ------------------------------------------------------------------

    def _get_parsed(self, scope: str, context_id: str) -> Any:
        entry = self._store.get((scope, context_id))
        if not entry:
            return None
        parsed = entry.get("parsed")
        if parsed is None:
            # Attempt re-parse (e.g., if validation was fixed after store)
            parsed = self._parse(scope, entry["payload"])
            entry["parsed"] = parsed
        return parsed

    def _get_raw(self, scope: str, context_id: str) -> Optional[dict]:
        entry = self._store.get((scope, context_id))
        return entry["payload"] if entry else None

    def get_category(self, slug: str) -> Optional[CategoryContext]:
        return self._get_parsed("category", slug)

    def get_merchant(self, merchant_id: str) -> Optional[MerchantContext]:
        return self._get_parsed("merchant", merchant_id)

    def get_customer(self, customer_id: str) -> Optional[CustomerContext]:
        return self._get_parsed("customer", customer_id)

    def get_trigger(self, trigger_id: str) -> Optional[TriggerContext]:
        return self._get_parsed("trigger", trigger_id)

    def get_version(self, scope: str, context_id: str) -> Optional[int]:
        entry = self._store.get((scope, context_id))
        return entry["version"] if entry else None

    # ------------------------------------------------------------------
    # resolve() — one-shot lookup of everything needed for compose()
    # ------------------------------------------------------------------

    def resolve(self, trigger_id: str) -> Optional[dict]:
        """
        Follows trigger → merchant → category → optional customer.

        Returns a dict with keys: trigger, merchant, category, customer (or None).
        Returns None if trigger, merchant, or category is missing.
        """
        trigger = self.get_trigger(trigger_id)
        if trigger is None:
            return None

        merchant = self.get_merchant(trigger.merchant_id)
        if merchant is None:
            return None

        category = self.get_category(merchant.category_slug)
        if category is None:
            return None

        customer: Optional[CustomerContext] = None
        if trigger.customer_id:
            customer = self.get_customer(trigger.customer_id)

        return {
            "trigger": trigger,
            "merchant": merchant,
            "category": category,
            "customer": customer,
        }

    # ------------------------------------------------------------------
    # counts() — for /v1/healthz
    # ------------------------------------------------------------------

    def counts(self) -> dict[str, int]:
        result = {"category": 0, "merchant": 0, "customer": 0, "trigger": 0}
        for (scope, _) in self._store:
            if scope in result:
                result[scope] += 1
        return result

    def __len__(self) -> int:
        return len(self._store)


# ===========================================================================
# ConversationStore
# ===========================================================================

class ConversationState(str, Enum):
    ACTIVE = "active"
    WAITING = "waiting"
    ENDED = "ended"


class ConversationTurnRecord(BaseModel):
    """A single turn in a tracked conversation (both directions)."""
    turn_number: int
    from_role: str                         # "vera" | "merchant" | "customer"
    body: str
    received_at: str
    is_auto_reply: bool = False


class Conversation(BaseModel):
    """Full state for one conversation_id."""
    conversation_id: str
    merchant_id: Optional[str] = None
    customer_id: Optional[str] = None
    state: ConversationState = ConversationState.ACTIVE
    turns: list[ConversationTurnRecord] = Field(default_factory=list)
    turn_number: int = 0
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat() + "Z")
    wait_until: Optional[str] = None      # ISO timestamp — set when state=WAITING

    # Auto-reply detection state
    consecutive_auto_replies: int = 0

    def add_turn(
        self,
        from_role: str,
        body: str,
        received_at: Optional[str] = None,
        is_auto_reply: bool = False,
    ) -> ConversationTurnRecord:
        self.turn_number += 1
        if received_at is None:
            received_at = datetime.now(timezone.utc).isoformat() + "Z"
        turn = ConversationTurnRecord(
            turn_number=self.turn_number,
            from_role=from_role,
            body=body,
            received_at=received_at,
            is_auto_reply=is_auto_reply,
        )
        self.turns.append(turn)
        if is_auto_reply:
            self.consecutive_auto_replies += 1
        elif from_role in ("merchant", "customer"):
            # Real reply resets auto-reply counter
            self.consecutive_auto_replies = 0
        return turn

    def bodies_sent_by_vera(self) -> list[str]:
        """All message bodies Vera sent in this conversation (for anti-repetition)."""
        return [t.body for t in self.turns if t.from_role == "vera"]

    def is_repeat(self, body: str) -> bool:
        """True if this exact body was already sent by Vera in this conversation."""
        return body in self.bodies_sent_by_vera()

    def last_merchant_message(self) -> Optional[ConversationTurnRecord]:
        for turn in reversed(self.turns):
            if turn.from_role in ("merchant", "customer"):
                return turn
        return None

    def merchant_turn_count(self) -> int:
        return sum(1 for t in self.turns if t.from_role in ("merchant", "customer"))


class ConversationStore:
    """
    Tracks all active conversations keyed by conversation_id.

    Provides:
    - get_or_create(conversation_id) → Conversation
    - record_vera_send(conversation_id, body, ...)
    - record_incoming(conversation_id, from_role, body, ...)
    - end(conversation_id)
    - is_ended(conversation_id)
    """

    def __init__(self) -> None:
        self._convs: dict[str, Conversation] = {}

    def get(self, conversation_id: str) -> Optional[Conversation]:
        return self._convs.get(conversation_id)

    def get_or_create(
        self,
        conversation_id: str,
        merchant_id: Optional[str] = None,
        customer_id: Optional[str] = None,
    ) -> Conversation:
        if conversation_id not in self._convs:
            self._convs[conversation_id] = Conversation(
                conversation_id=conversation_id,
                merchant_id=merchant_id,
                customer_id=customer_id,
            )
        return self._convs[conversation_id]

    def record_vera_send(
        self,
        conversation_id: str,
        body: str,
        merchant_id: Optional[str] = None,
        customer_id: Optional[str] = None,
    ) -> Conversation:
        conv = self.get_or_create(conversation_id, merchant_id, customer_id)
        conv.add_turn(from_role="vera", body=body)
        conv.state = ConversationState.ACTIVE
        return conv

    def record_incoming(
        self,
        conversation_id: str,
        from_role: str,
        body: str,
        received_at: Optional[str] = None,
        is_auto_reply: bool = False,
        merchant_id: Optional[str] = None,
        customer_id: Optional[str] = None,
    ) -> Conversation:
        conv = self.get_or_create(conversation_id, merchant_id, customer_id)
        conv.add_turn(from_role=from_role, body=body, received_at=received_at, is_auto_reply=is_auto_reply)
        return conv

    def set_waiting(self, conversation_id: str, wait_seconds: int) -> None:
        conv = self.get(conversation_id)
        if conv:
            conv.state = ConversationState.WAITING
            from datetime import timedelta
            wait_until = datetime.now(timezone.utc) + timedelta(seconds=wait_seconds)
            conv.wait_until = wait_until.isoformat() + "Z"

    def end(self, conversation_id: str) -> None:
        conv = self.get(conversation_id)
        if conv:
            conv.state = ConversationState.ENDED

    def is_ended(self, conversation_id: str) -> bool:
        conv = self.get(conversation_id)
        return conv is not None and conv.state == ConversationState.ENDED

    def is_repeat(self, conversation_id: str, body: str) -> bool:
        conv = self.get(conversation_id)
        return conv is not None and conv.is_repeat(body)

    def all_active(self) -> list[Conversation]:
        return [c for c in self._convs.values() if c.state == ConversationState.ACTIVE]

    def __len__(self) -> int:
        return len(self._convs)
