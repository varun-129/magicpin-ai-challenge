import requests

BASE_URL = "http://localhost:8080"
headers = {"Content-Type": "application/json"}

# 1. Reset
requests.get(BASE_URL + "/v1/metadata")

# 2. Push Category
payload_cat = {
  "scope": "category",
  "context_id": "dentists",
  "version": 1,
  "payload": {
    "slug": "dentists",
    "voice": {"tone": "peer_clinical", "vocab_taboo": []},
    "digest": [{"id": "d_2026W17_jida_fluoride", "kind": "research", "title": "Fluoride", "source": "JIDA"}],
    "offer_catalog": [],
    "peer_stats": {}
  }
}
requests.post(BASE_URL + "/v1/context", json=payload_cat)

# 3. Push Merchant
payload_mer = {
  "scope": "merchant",
  "context_id": "m_001_drmeera_dentist_delhi",
  "version": 1,
  "payload": {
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
  }
}
requests.post(BASE_URL + "/v1/context", json=payload_mer)

# 4. Push Customer
payload_cus = {
  "scope": "customer",
  "context_id": "c_001_priya_for_m001",
  "version": 1,
  "payload": {
    "customer_id": "c_001_priya_for_m001",
    "merchant_id": "m_001_drmeera_dentist_delhi",
    "identity": {"name": "Priya"},
    "relationship": {},
    "state": "lapsed_soft",
    "preferences": {},
    "consent": {}
  }
}
requests.post(BASE_URL + "/v1/context", json=payload_cus)

# 5. Push Trigger
payload_trg = {
  "scope": "trigger",
  "context_id": "trg_001_research_digest_dentists",
  "version": 1,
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
requests.post(BASE_URL + "/v1/context", json=payload_trg)

# 6. Tick
payload_tick = {
  "now": "2026-09-26T10:35:00Z",
  "available_triggers": ["trg_001_research_digest_dentists"]
}
r = requests.post(BASE_URL + "/v1/tick", json=payload_tick)
print(r.json())
