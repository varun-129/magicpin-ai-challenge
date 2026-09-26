from composer.engine import Composer
from composer.contexts import CategoryContext, MerchantContext, CustomerContext, TriggerContext

category = CategoryContext.model_validate({
    "slug": "dentists",
    "voice": {"tone": "peer_clinical", "vocab_taboo": []},
    "digest": [{"id": "d_2026W17_jida_fluoride", "kind": "research", "title": "Fluoride", "source": "JIDA"}],
    "offer_catalog": [],
    "peer_stats": {}
})

merchant = MerchantContext.model_validate({
    "merchant_id": "m_001_drmeera_dentist_delhi",
    "category_slug": "dentists",
    "identity": {"name": "Dr. Meera"},
    "subscription": {"status": "active"},
    "performance": {"window_days": 30},
    "offers": [],
    "conversation_history": [],
    "customer_aggregate": {},
    "signals": [],
    "review_themes": []
})

trigger = TriggerContext.model_validate({
    "id": "trg_001_research_digest_dentists",
    "scope": "merchant",
    "kind": "research_digest",
    "source": "external",
    "merchant_id": "m_001_drmeera_dentist_delhi",
    "customer_id": None,
    "payload": {"category": "dentists", "top_item_id": "d_2026W17_jida_fluoride"},
    "urgency": 2,
    "suppression_key": "research:dentists:2026-W17",
    "expires_at": "2026-12-03T00:00:00Z"
})

composer = Composer()
try:
    res = composer.compose(category, merchant, trigger, None)
    print(res)
except Exception as e:
    import traceback
    traceback.print_exc()

