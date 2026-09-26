from composer.contexts import MerchantContext
payload_m1 = {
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
try:
    print(MerchantContext.model_validate(payload_m1))
except Exception as e:
    print(e)
