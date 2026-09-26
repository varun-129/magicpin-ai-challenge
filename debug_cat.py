from composer.contexts import CategoryContext
payload_cat = {
    "slug": "dentists",
    "voice": {"tone": "peer_clinical", "vocab_taboo": ["guaranteed", "100% safe"]},
    "digest": [
      {"id": "d_2026W17_jida_fluoride", "kind": "research", "title": "3-month fluoride varnish recall outperforms 6-month for high-risk adult caries", "source": "JIDA Oct 2026, p.14", "trial_n": 2100, "patient_segment": "high_risk_adults", "summary": "38% lower caries recurrence.", "actionable": "Reassess recall interval."},
      {"id": "d_2026W17_dci_radiograph_NEW", "kind": "compliance", "title": "DCI revised radiograph dose limits effective 2026-12-15", "source": "DCI circular 2026-11-04", "summary": "Max dose drops 1.5→1.0 mSv per IOPA. E-speed film passes; D-speed does not.", "actionable": "Audit X-ray setup before Dec 15."}
    ],
    "offer_catalog": [{"id": "den_001", "title": "Dental Cleaning @ ₹299", "value": "299", "audience": "new_user", "type": "service_at_price"}],
    "peer_stats": {"avg_ctr": 0.030}
  }
try:
    print(CategoryContext.model_validate(payload_cat))
except Exception as e:
    print(e)
