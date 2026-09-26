from composer.contexts import CategoryContext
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
try:
    print(CategoryContext.model_validate(payload_cat))
except Exception as e:
    print(e)
