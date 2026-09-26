from composer.engine import Composer
from composer.contexts import CategoryContext, MerchantContext, CustomerContext, TriggerContext

payload_cat = {
  "slug": "dentists",
  "display_name": "Dentists",
  "voice": {
    "tone": "peer_clinical",
    "register": "respectful_collegial",
    "code_mix": "hindi_english_natural",
    "vocab_allowed": ["scaling"],
    "vocab_taboo": ["guaranteed"],
    "salutation_examples": ["Dr. {first_name}", "Doc"],
    "tone_examples": ["Worth a look - JIDA Oct 2026 p.14"]
  },
  "offer_catalog": [
    {"id": "den_001", "title": "Dental Cleaning @ ₹299", "value": "299", "audience": "new_user", "type": "service_at_price"}
  ],
  "peer_stats": {"scope": "metro", "avg_rating": 4.4, "avg_review_count": 62, "avg_ctr": 0.030, "retention_6mo_pct": 0.42},
  "digest": [
    {
      "id": "d_2026W17_jida_fluoride",
      "kind": "research",
      "title": "3-month fluoride varnish recall outperforms 6-month for high-risk adult caries",
      "source": "JIDA Oct 2026, p.14",
      "trial_n": 2100,
      "patient_segment": "high_risk_adults",
      "summary": "Multi-center Indian trial shows 38% lower caries recurrence.",
      "actionable": "Reassess recall interval for adults flagged high-risk."
    }
  ],
  "patient_content_library": [],
  "seasonal_beats": [],
  "trend_signals": [],
  "regulatory_authorities": ["DCI"],
  "professional_journals": ["JIDA"]
}
category = CategoryContext.model_validate(payload_cat)

payload_mer = {
    "merchant_id": "m_001_drmeera_dentist_delhi",
    "category_slug": "dentists",
    "identity": {"name": "Dr. Meera's Dental Clinic", "city": "Delhi", "locality": "Lajpat Nagar", "place_id": "ChIJ_LAJPATNAGAR_DENTIST_001", "verified": True, "languages": ["en", "hi"], "owner_first_name": "Meera", "established_year": 2018},
    "subscription": {"status": "active", "plan": "Pro", "days_remaining": 82},
    "performance": {"window_days": 30, "views": 2410, "calls": 18, "directions": 45, "ctr": 0.021, "leads": 9, "delta_7d": {"views_pct": 0.18, "calls_pct": -0.05}},
    "offers": [{"id": "o_meera_001", "title": "Dental Cleaning @ ₹299", "status": "active"}],
    "conversation_history": [],
    "customer_aggregate": {"total_unique_ytd": 540, "lapsed_180d_plus": 78, "retention_6mo_pct": 0.38, "high_risk_adult_count": 124},
    "signals": ["stale_posts:22d", "ctr_below_peer_median", "high_risk_adult_cohort", "engaged_in_last_48h"],
    "review_themes": []
}
merchant = MerchantContext.model_validate(payload_mer)

payload_trg = {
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
}
trigger = TriggerContext.model_validate(payload_trg)

composer = Composer()
try:
    res = composer.compose(category, merchant, trigger, None)
    print(res)
except Exception as e:
    import traceback
    traceback.print_exc()

