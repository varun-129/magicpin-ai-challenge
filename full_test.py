import requests
import json
import os
import sys

BASE_URL = "http://localhost:8080"
headers = {"Content-Type": "application/json"}

# Read test script from file
with open('vera-bot-manual-test-requests.md', 'r') as f:
    text = f.read()

# We can just manually call the endpoints and see why it fails.
payload_m1 = {
  "scope": "merchant",
  "context_id": "m_001_drmeera_dentist_delhi",
  "version": 1,
  "delivered_at": "2026-09-26T09:45:30Z",
  "payload": {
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
}
resp = requests.post(BASE_URL + "/v1/context", json=payload_m1, headers=headers)
print("Merchant", resp.status_code, resp.text)

# Let's write a script to find out why trigger 1 doesn't tick.
payload_t1 = {
  "scope": "trigger",
  "context_id": "trg_001_research_digest_dentists",
  "version": 1,
  "delivered_at": "2026-09-26T10:32:00Z",
  "payload": {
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
}
requests.post(BASE_URL + "/v1/context", json=payload_t1, headers=headers)

payload_3_1 = {
  "now": "2026-09-26T10:35:00Z",
  "available_triggers": ["trg_001_research_digest_dentists"]
}
r = requests.post(BASE_URL + "/v1/tick", json=payload_3_1)
print("Tick", r.status_code, r.text)
