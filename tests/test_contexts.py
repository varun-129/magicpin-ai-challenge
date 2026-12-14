"""
tests/test_contexts.py
======================
Unit tests for composer/contexts.py.

Covers:
  - Loading real dataset files (categories, merchants, customers, triggers)
  - ContextStore: store, idempotency (stale version), version bump, counts, resolve
  - ConversationStore: turn tracking, anti-repetition, auto-reply counter, state transitions
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

# Ensure project root is on the path regardless of where pytest is invoked
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from composer.contexts import (
    CategoryContext,
    ConversationState,
    ConversationStore,
    ContextStore,
    CustomerContext,
    MerchantContext,
    StoreResult,
    TriggerContext,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

EXPANDED = ROOT / "dataset" / "expanded"


def load_json(path: Path) -> dict:
    with open(path) as f:
        return json.load(f)


def _store_with_base(store: ContextStore | None = None) -> ContextStore:
    """Push the 5 categories + first 3 merchants into a fresh (or given) store."""
    s = store or ContextStore()
    for cat_file in (EXPANDED / "categories").glob("*.json"):
        payload = load_json(cat_file)
        s.store("category", payload["slug"], 1, payload)
    for merchant_file in sorted((EXPANDED / "merchants").glob("*.json"))[:3]:
        payload = load_json(merchant_file)
        s.store("merchant", payload["merchant_id"], 1, payload)
    return s


# ===========================================================================
# CategoryContext parsing
# ===========================================================================

class TestCategoryParsing:
    def test_dentists_loads(self):
        payload = load_json(EXPANDED / "categories" / "dentists.json")
        cat = CategoryContext.model_validate(payload)
        assert cat.slug == "dentists"
        assert len(cat.offer_catalog) >= 5
        assert len(cat.digest) >= 4
        assert cat.voice.tone == "peer_clinical"
        assert len(cat.voice.vocab_taboo) >= 3
        assert cat.peer_stats.avg_ctr == pytest.approx(0.03)

    def test_all_five_categories_load(self):
        slugs = set()
        for cat_file in (EXPANDED / "categories").glob("*.json"):
            payload = load_json(cat_file)
            cat = CategoryContext.model_validate(payload)
            slugs.add(cat.slug)
            # Must have at minimum a voice and peer_stats
            assert cat.voice is not None
            assert cat.peer_stats is not None
        assert slugs == {"dentists", "salons", "restaurants", "gyms", "pharmacies"}

    def test_extra_fields_dont_crash(self):
        """Real dataset has extra fields like display_name, regulatory_authorities."""
        payload = load_json(EXPANDED / "categories" / "dentists.json")
        assert "display_name" in payload          # confirm it's in the file
        assert "regulatory_authorities" in payload
        cat = CategoryContext.model_validate(payload)  # must not raise
        assert cat.display_name == "Dentists"
        assert len(cat.regulatory_authorities) >= 1

    def test_get_digest_item(self):
        payload = load_json(EXPANDED / "categories" / "dentists.json")
        cat = CategoryContext.model_validate(payload)
        item = cat.get_digest_item("d_2026W17_jida_fluoride")
        assert item is not None
        assert "fluoride" in item.title.lower()
        assert item.trial_n == 2100

    def test_get_digest_item_missing_returns_none(self):
        payload = load_json(EXPANDED / "categories" / "dentists.json")
        cat = CategoryContext.model_validate(payload)
        assert cat.get_digest_item("nonexistent_id") is None


# ===========================================================================
# MerchantContext parsing
# ===========================================================================

class TestMerchantParsing:
    def test_drmeera_loads(self):
        payload = load_json(EXPANDED / "merchants" / "m_001_drmeera_dentist_delhi.json")
        m = MerchantContext.model_validate(payload)
        assert m.merchant_id == "m_001_drmeera_dentist_delhi"
        assert m.identity.name == "Dr. Meera's Dental Clinic"
        assert m.identity.city == "Delhi"
        assert m.identity.verified is True
        assert "hi" in m.identity.languages
        assert m.performance.views == 2410
        assert m.performance.ctr == pytest.approx(0.021)
        assert len(m.offers) == 2
        assert m.offers[0].status == "active"
        assert len(m.signals) == 4
        assert "stale_posts:22d" in m.signal_list()

    def test_conversation_history_alias(self):
        """The 'from' field in conversation_history needs the alias to parse."""
        payload = load_json(EXPANDED / "merchants" / "m_001_drmeera_dentist_delhi.json")
        m = MerchantContext.model_validate(payload)
        assert len(m.conversation_history) == 2
        assert m.conversation_history[0].from_ == "vera"
        assert m.last_vera_body() is not None

    def test_active_offers(self):
        payload = load_json(EXPANDED / "merchants" / "m_001_drmeera_dentist_delhi.json")
        m = MerchantContext.model_validate(payload)
        active = m.active_offers()
        assert len(active) == 1
        assert "Dental Cleaning" in active[0].title

    def test_generated_merchant_loads(self):
        """Generated merchants have minimal fields — must not crash."""
        payload = load_json(EXPANDED / "merchants" / "m_011_dr_sameer_dentist_bangalore.json")
        m = MerchantContext.model_validate(payload)
        assert m.merchant_id.startswith("m_")
        assert m.category_slug == "dentists"
        assert m.performance.views >= 0

    def test_all_50_merchants_load(self):
        errors = []
        for merchant_file in (EXPANDED / "merchants").glob("*.json"):
            try:
                payload = load_json(merchant_file)
                m = MerchantContext.model_validate(payload)
                assert m.merchant_id
            except Exception as e:
                errors.append(f"{merchant_file.name}: {e}")
        assert not errors, f"Failed to parse merchants:\n" + "\n".join(errors)


# ===========================================================================
# TriggerContext parsing
# ===========================================================================

class TestTriggerParsing:
    def test_research_digest_trigger_loads(self):
        payload = load_json(EXPANDED / "triggers" / "trg_001_research_digest_dentists.json")
        t = TriggerContext.model_validate(payload)
        assert t.id == "trg_001_research_digest_dentists"
        assert t.kind == "research_digest"
        assert t.scope == "merchant"
        assert t.source == "external"
        assert t.merchant_id == "m_001_drmeera_dentist_delhi"
        assert t.customer_id is None
        assert t.urgency == 2
        assert t.suppression_key == "research:dentists:2026-W17"
        assert not t.is_customer_scoped()

    def test_customer_scoped_trigger_loads(self):
        payload = load_json(EXPANDED / "triggers" / "trg_003_recall_due_priya.json")
        t = TriggerContext.model_validate(payload)
        assert t.is_customer_scoped()
        assert t.customer_id == "c_001_priya_for_m001"
        assert t.scope == "customer"

    def test_generated_trigger_suppression_key_fallback(self):
        """Generated triggers with blank suppression_key get auto-filled."""
        payload = {
            "id": "trg_999_test",
            "scope": "merchant",
            "kind": "perf_dip",
            "source": "internal",
            "merchant_id": "m_001_drmeera_dentist_delhi",
            "customer_id": None,
            "payload": {},
            "urgency": 3,
            "suppression_key": "",        # blank — should be filled by validator
            "expires_at": "2026-06-30T00:00:00Z",
        }
        t = TriggerContext.model_validate(payload)
        assert t.suppression_key  # must not be empty
        assert "m_001_drmeera_dentist_delhi" in t.suppression_key

    def test_all_100_triggers_load(self):
        errors = []
        for trigger_file in (EXPANDED / "triggers").glob("*.json"):
            try:
                payload = load_json(trigger_file)
                t = TriggerContext.model_validate(payload)
                assert t.id
            except Exception as e:
                errors.append(f"{trigger_file.name}: {e}")
        assert not errors, "Failed to parse triggers:\n" + "\n".join(errors)


# ===========================================================================
# CustomerContext parsing
# ===========================================================================

class TestCustomerParsing:
    def test_priya_loads(self):
        payload = load_json(EXPANDED / "customers" / "c_001_priya_for_m001.json")
        c = CustomerContext.model_validate(payload)
        assert c.customer_id == "c_001_priya_for_m001"
        assert c.merchant_id == "m_001_drmeera_dentist_delhi"
        assert c.identity.name == "Priya"
        assert c.identity.language_pref == "hi-en mix"
        assert c.state == "lapsed_soft"
        assert c.is_lapsed()
        assert c.can_be_contacted()
        assert c.preferences.preferred_slots == "weekday_evening"
        assert "recall_reminders" in c.consent.scope

    def test_all_200_customers_load(self):
        errors = []
        customer_files = list((EXPANDED / "customers").glob("*.json"))
        assert len(customer_files) == 200, f"Expected 200 customer files, got {len(customer_files)}"
        for cust_file in customer_files:
            try:
                payload = load_json(cust_file)
                c = CustomerContext.model_validate(payload)
                assert c.customer_id
            except Exception as e:
                errors.append(f"{cust_file.name}: {e}")
        assert not errors, "Failed to parse customers:\n" + "\n".join(errors)


# ===========================================================================
# ContextStore — versioning and idempotency
# ===========================================================================

class TestContextStoreVersioning:

    def test_first_store_accepted(self):
        store = ContextStore()
        payload = load_json(EXPANDED / "categories" / "dentists.json")
        result = store.store("category", "dentists", 1, payload)
        assert result.accepted is True
        assert result.ack_id is not None
        assert result.stored_at is not None
        assert result.reason is None

    def test_same_version_idempotent(self):
        """Re-posting the same version is an idempotent no-op (accepted=True without overwriting)."""
        store = ContextStore()
        payload = load_json(EXPANDED / "categories" / "dentists.json")
        store.store("category", "dentists", 1, payload)
        modified = dict(payload, display_name="Should Not Overwrite")
        result = store.store("category", "dentists", 1, modified)
        assert result.accepted is True
        assert result.ack_id is not None
        assert result.stored_at is not None
        assert result.reason is None
        assert store.get_category("dentists").display_name == payload["display_name"]

    def test_lower_version_rejected(self):
        store = ContextStore()
        payload = load_json(EXPANDED / "categories" / "dentists.json")
        store.store("category", "dentists", 5, payload)
        result = store.store("category", "dentists", 3, payload)
        assert result.accepted is False
        assert result.reason == "stale_version"
        assert result.current_version == 5

    def test_higher_version_replaces(self):
        """A higher version replaces the old payload atomically."""
        store = ContextStore()
        payload_v1 = load_json(EXPANDED / "merchants" / "m_001_drmeera_dentist_delhi.json")

        store.store("merchant", "m_001_drmeera_dentist_delhi", 1, payload_v1)

        # Simulate Phase 3 adaptive injection: update performance views
        payload_v2 = dict(payload_v1)
        payload_v2 = json.loads(json.dumps(payload_v1))  # deep copy
        payload_v2["performance"]["views"] = 2580

        result = store.store("merchant", "m_001_drmeera_dentist_delhi", 2, payload_v2)
        assert result.accepted is True

        # get_merchant must now return the v2 data
        merchant = store.get_merchant("m_001_drmeera_dentist_delhi")
        assert merchant is not None
        assert merchant.performance.views == 2580

    def test_version_is_tracked(self):
        store = ContextStore()
        payload = load_json(EXPANDED / "categories" / "dentists.json")
        store.store("category", "dentists", 3, payload)
        assert store.get_version("category", "dentists") == 3

    def test_invalid_scope_rejected(self):
        store = ContextStore()
        result = store.store("badscope", "some_id", 1, {})
        assert result.accepted is False
        assert result.reason == "invalid_scope"

    def test_store_never_raises_on_bad_payload(self):
        """Even a completely broken payload must not raise — falls back to None parsed."""
        store = ContextStore()
        result = store.store("category", "broken", 1, {"not_a_slug": True})
        # Should store without crashing (parsed will be None, raw payload preserved)
        assert result.accepted is True
        # get_category returns None because validation failed
        assert store.get_category("broken") is None


# ===========================================================================
# ContextStore — helpers: counts, get_*, resolve
# ===========================================================================

class TestContextStoreHelpers:

    def test_counts_after_warmup(self):
        store = ContextStore()

        # Push all 5 categories
        for cat_file in (EXPANDED / "categories").glob("*.json"):
            payload = load_json(cat_file)
            store.store("category", payload["slug"], 1, payload)

        counts = store.counts()
        assert counts["category"] == 5
        assert counts["merchant"] == 0
        assert counts["customer"] == 0
        assert counts["trigger"] == 0

    def test_counts_grow_incrementally(self):
        store = ContextStore()
        for cat_file in (EXPANDED / "categories").glob("*.json"):
            payload = load_json(cat_file)
            store.store("category", payload["slug"], 1, payload)
        for mf in sorted((EXPANDED / "merchants").glob("*.json"))[:10]:
            payload = load_json(mf)
            store.store("merchant", payload["merchant_id"], 1, payload)

        counts = store.counts()
        assert counts["category"] == 5
        assert counts["merchant"] == 10

    def test_get_category_returns_typed_model(self):
        store = _store_with_base()
        cat = store.get_category("dentists")
        assert isinstance(cat, CategoryContext)
        assert cat.slug == "dentists"

    def test_get_merchant_returns_typed_model(self):
        store = _store_with_base()
        m = store.get_merchant("m_001_drmeera_dentist_delhi")
        assert isinstance(m, MerchantContext)

    def test_get_missing_returns_none(self):
        store = ContextStore()
        assert store.get_category("nonexistent") is None
        assert store.get_merchant("nonexistent") is None
        assert store.get_customer("nonexistent") is None
        assert store.get_trigger("nonexistent") is None

    def test_resolve_full_chain(self):
        """resolve() should chain trigger→merchant→category correctly."""
        store = ContextStore()

        # Push dentists category
        cat_payload = load_json(EXPANDED / "categories" / "dentists.json")
        store.store("category", "dentists", 1, cat_payload)

        # Push Dr. Meera
        m_payload = load_json(EXPANDED / "merchants" / "m_001_drmeera_dentist_delhi.json")
        store.store("merchant", "m_001_drmeera_dentist_delhi", 1, m_payload)

        # Push research_digest trigger
        t_payload = load_json(EXPANDED / "triggers" / "trg_001_research_digest_dentists.json")
        store.store("trigger", "trg_001_research_digest_dentists", 1, t_payload)

        resolved = store.resolve("trg_001_research_digest_dentists")
        assert resolved is not None
        assert isinstance(resolved["trigger"], TriggerContext)
        assert isinstance(resolved["merchant"], MerchantContext)
        assert isinstance(resolved["category"], CategoryContext)
        assert resolved["customer"] is None  # no customer for this trigger

    def test_resolve_with_customer(self):
        """resolve() populates customer when trigger.customer_id is set."""
        store = ContextStore()

        cat_payload = load_json(EXPANDED / "categories" / "dentists.json")
        store.store("category", "dentists", 1, cat_payload)

        m_payload = load_json(EXPANDED / "merchants" / "m_001_drmeera_dentist_delhi.json")
        store.store("merchant", "m_001_drmeera_dentist_delhi", 1, m_payload)

        c_payload = load_json(EXPANDED / "customers" / "c_001_priya_for_m001.json")
        store.store("customer", "c_001_priya_for_m001", 1, c_payload)

        t_payload = load_json(EXPANDED / "triggers" / "trg_003_recall_due_priya.json")
        store.store("trigger", "trg_003_recall_due_priya", 1, t_payload)

        resolved = store.resolve("trg_003_recall_due_priya")
        assert resolved is not None
        assert isinstance(resolved["customer"], CustomerContext)
        assert resolved["customer"].identity.name == "Priya"

    def test_resolve_returns_none_if_trigger_missing(self):
        store = ContextStore()
        assert store.resolve("nonexistent_trigger") is None

    def test_resolve_returns_none_if_merchant_missing(self):
        store = ContextStore()
        t_payload = load_json(EXPANDED / "triggers" / "trg_001_research_digest_dentists.json")
        store.store("trigger", "trg_001_research_digest_dentists", 1, t_payload)
        # merchant not pushed → should return None
        assert store.resolve("trg_001_research_digest_dentists") is None

    def test_resolve_uses_updated_version(self):
        """After version bump, resolve() must return the new data."""
        store = ContextStore()

        cat_payload = load_json(EXPANDED / "categories" / "dentists.json")
        store.store("category", "dentists", 1, cat_payload)

        m_payload = load_json(EXPANDED / "merchants" / "m_001_drmeera_dentist_delhi.json")
        store.store("merchant", "m_001_drmeera_dentist_delhi", 1, m_payload)

        t_payload = load_json(EXPANDED / "triggers" / "trg_001_research_digest_dentists.json")
        store.store("trigger", "trg_001_research_digest_dentists", 1, t_payload)

        # Update category with a new digest item (simulate Phase 3 injection)
        updated_cat = json.loads(json.dumps(cat_payload))
        updated_cat["digest"].append({
            "id": "d_NEW_dci_radiograph",
            "kind": "compliance",
            "title": "DCI revised radiograph dose limits",
            "source": "DCI circular 2026-11-04",
        })
        store.store("category", "dentists", 2, updated_cat)

        resolved = store.resolve("trg_001_research_digest_dentists")
        assert resolved is not None
        digest_ids = [d.id for d in resolved["category"].digest]
        assert "d_NEW_dci_radiograph" in digest_ids


# ===========================================================================
# ConversationStore
# ===========================================================================

class TestConversationStore:

    def test_create_and_retrieve(self):
        cs = ConversationStore()
        conv = cs.get_or_create("conv_001", merchant_id="m_001")
        assert conv.conversation_id == "conv_001"
        assert conv.merchant_id == "m_001"
        assert conv.state == ConversationState.ACTIVE
        assert len(conv.turns) == 0

    def test_get_or_create_idempotent(self):
        cs = ConversationStore()
        c1 = cs.get_or_create("conv_001", merchant_id="m_001")
        c2 = cs.get_or_create("conv_001", merchant_id="m_001")
        assert c1 is c2

    def test_record_vera_send(self):
        cs = ConversationStore()
        cs.record_vera_send("conv_001", "Hi Dr. Meera!", merchant_id="m_001")
        conv = cs.get("conv_001")
        assert conv is not None
        assert len(conv.turns) == 1
        assert conv.turns[0].from_role == "vera"
        assert conv.turns[0].body == "Hi Dr. Meera!"
        assert conv.turn_number == 1

    def test_record_incoming(self):
        cs = ConversationStore()
        cs.record_vera_send("conv_001", "Hi!", merchant_id="m_001")
        cs.record_incoming("conv_001", "merchant", "Yes please!")
        conv = cs.get("conv_001")
        assert len(conv.turns) == 2
        assert conv.turns[1].from_role == "merchant"
        assert conv.merchant_turn_count() == 1

    def test_anti_repetition_detection(self):
        cs = ConversationStore()
        body = "Dr. Meera, JIDA's Oct issue landed..."
        cs.record_vera_send("conv_001", body, merchant_id="m_001")
        assert cs.is_repeat("conv_001", body) is True
        assert cs.is_repeat("conv_001", "A different message") is False

    def test_anti_repetition_new_conv_is_false(self):
        cs = ConversationStore()
        assert cs.is_repeat("conv_nonexistent", "any body") is False

    def test_auto_reply_counter(self):
        cs = ConversationStore()
        cs.record_vera_send("conv_001", "Nudge 1", merchant_id="m_001")
        cs.record_incoming("conv_001", "merchant", "Thank you for contacting!", is_auto_reply=True)
        cs.record_incoming("conv_001", "merchant", "Thank you for contacting!", is_auto_reply=True)
        conv = cs.get("conv_001")
        assert conv.consecutive_auto_replies == 2

    def test_real_reply_resets_auto_reply_counter(self):
        cs = ConversationStore()
        cs.record_vera_send("conv_001", "Nudge 1", merchant_id="m_001")
        cs.record_incoming("conv_001", "merchant", "Thank you for contacting!", is_auto_reply=True)
        cs.record_incoming("conv_001", "merchant", "Thank you for contacting!", is_auto_reply=True)
        cs.record_incoming("conv_001", "merchant", "Yes, please send the details.")  # real reply
        conv = cs.get("conv_001")
        assert conv.consecutive_auto_replies == 0

    def test_end_conversation(self):
        cs = ConversationStore()
        cs.record_vera_send("conv_001", "Nudge!", merchant_id="m_001")
        cs.end("conv_001")
        assert cs.is_ended("conv_001") is True
        assert cs.get("conv_001").state == ConversationState.ENDED

    def test_set_waiting(self):
        cs = ConversationStore()
        cs.record_vera_send("conv_001", "Auto-reply detected!", merchant_id="m_001")
        cs.set_waiting("conv_001", wait_seconds=14400)
        conv = cs.get("conv_001")
        assert conv.state == ConversationState.WAITING
        assert conv.wait_until is not None

    def test_bodies_sent_by_vera(self):
        cs = ConversationStore()
        cs.record_vera_send("conv_001", "Message 1", merchant_id="m_001")
        cs.record_incoming("conv_001", "merchant", "Ok")
        cs.record_vera_send("conv_001", "Message 2")
        conv = cs.get("conv_001")
        bodies = conv.bodies_sent_by_vera()
        assert bodies == ["Message 1", "Message 2"]

    def test_all_active_filter(self):
        cs = ConversationStore()
        cs.record_vera_send("conv_001", "msg", merchant_id="m_001")
        cs.record_vera_send("conv_002", "msg", merchant_id="m_002")
        cs.record_vera_send("conv_003", "msg", merchant_id="m_003")
        cs.end("conv_002")
        active = cs.all_active()
        active_ids = {c.conversation_id for c in active}
        assert "conv_001" in active_ids
        assert "conv_003" in active_ids
        assert "conv_002" not in active_ids

    def test_len(self):
        cs = ConversationStore()
        assert len(cs) == 0
        cs.record_vera_send("conv_001", "msg")
        cs.record_vera_send("conv_002", "msg")
        assert len(cs) == 2
