import requests
import json
import time

base = "http://localhost:8080"

cat = {
  "scope": "category",
  "context_id": "dentists",
  "version": 1,
  "payload": {
    "slug": "dentists",
    "voice": {"tone": "peer_clinical", "vocab_taboo": ["guaranteed", "100% safe"]},
    "digest": [
      {"id": "d_2026W17_jida_fluoride", "kind": "research", "title": "3-month fluoride varnish recall outperforms 6-month for high-risk adult caries", "source": "JIDA Oct 2026, p.14", "trial_n": 2100, "patient_segment": "high_risk_adults", "summary": "38% lower caries recurrence.", "actionable": "Reassess recall interval."}
    ],
    "offer_catalog": [{"id": "den_001", "title": "Dental Cleaning @ ₹299", "value": "299", "audience": "new_user", "type": "service_at_price"}],
    "peer_stats": {"avg_ctr": 0.030}
  }
}
mer = {
  "scope": "merchant",
  "context_id": "m_001_drmeera_dentist_delhi",
  "version": 1,
  "payload": {
    "merchant_id": "m_001_drmeera_dentist_delhi",
    "category_slug": "dentists",
    "name": "Dr. Meera Dental Care",
    "city": "Delhi"
  }
}
trg = {
  "scope": "trigger",
  "context_id": "trg_001_research_digest_dentists",
  "version": 1,
  "payload": {
    "trigger_id": "trg_001_research_digest_dentists",
    "kind": "research_digest",
    "merchant_id": "m_001_drmeera_dentist_delhi",
    "expires_at": "2026-10-26T23:59:59Z",
    "suppression_key": "research:dentists:2026-W17",
    "payload": {"digest_id": "d_2026W17_jida_fluoride"}
  }
}
tick = {
  "now": "2026-09-26T10:35:00Z",
  "available_triggers": ["trg_001_research_digest_dentists"]
}

print("Category:", requests.post(f"{base}/v1/context", json=cat).json())
print("Merchant:", requests.post(f"{base}/v1/context", json=mer).json())
print("Trigger:", requests.post(f"{base}/v1/context", json=trg).json())
print("Tick:", requests.post(f"{base}/v1/tick", json=tick).json())

print("Debug dump:")
print(requests.get(f"{base}/v1/debug").json())
