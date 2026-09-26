import requests
import json
import time

BASE_URL = "http://localhost:8080"
headers = {"Content-Type": "application/json"}

def test(name, method, path, data=None, expected_status=None):
    url = f"{BASE_URL}{path}"
    print(f"\n--- {name} ---")
    try:
        if method == "GET":
            resp = requests.get(url, headers=headers)
        else:
            resp = requests.post(url, headers=headers, json=data)
        
        print(f"Status: {resp.status_code}")
        try:
            js = resp.json()
            print(f"Response: {json.dumps(js, indent=2)}")
        except:
            print(f"Response: {resp.text}")
        
        if expected_status and resp.status_code not in expected_status:
            print(f"FAILED: Expected {expected_status}, got {resp.status_code}")
            return False, resp.json()
        return True, resp.json()
    except Exception as e:
        print(f"Error: {e}")
        return False, None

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
test("2.1 Push merchant v1", "POST", "/v1/context", data=payload_m1, expected_status=[200])

payload_c1 = {
  "scope": "customer",
  "context_id": "c_001_priya_for_m001",
  "version": 1,
  "delivered_at": "2026-09-26T09:46:00Z",
  "payload": {
    "customer_id": "c_001_priya_for_m001",
    "merchant_id": "m_001_drmeera_dentist_delhi",
    "identity": {"name": "Priya", "phone_redacted": "<phone>", "language_pref": "hi-en mix", "age_band": "25-35"},
    "relationship": {"first_visit": "2025-11-04", "last_visit": "2026-05-12", "visits_total": 4, "services_received": ["cleaning", "cleaning", "whitening", "cleaning"], "lifetime_value": 1696},
    "state": "lapsed_soft",
    "preferences": {"preferred_slots": "weekday_evening", "channel": "whatsapp", "reminder_opt_in": True},
    "consent": {"opted_in_at": "2025-11-04", "scope": ["recall_reminders", "appointment_reminders"]}
  }
}
test("2.2 Push customer v1", "POST", "/v1/context", data=payload_c1, expected_status=[200])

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
test("2.3 Push trigger 1", "POST", "/v1/context", data=payload_t1, expected_status=[200])

payload_t2 = {
  "scope": "trigger",
  "context_id": "trg_003_recall_due_priya",
  "version": 1,
  "delivered_at": "2026-09-26T11:00:00Z",
  "payload": {
    "id": "trg_003_recall_due_priya",
    "scope": "customer",
    "kind": "recall_due",
    "source": "internal",
    "merchant_id": "m_001_drmeera_dentist_delhi",
    "customer_id": "c_001_priya_for_m001",
    "payload": {
      "service_due": "6_month_cleaning",
      "last_service_date": "2026-05-12",
      "due_date": "2026-11-12",
      "available_slots": [
        {"iso": "2026-11-05T18:00:00+05:30", "label": "Wed 5 Nov, 6pm"},
        {"iso": "2026-11-06T17:00:00+05:30", "label": "Thu 6 Nov, 5pm"}
      ]
    },
    "urgency": 3,
    "suppression_key": "recall:c_001_priya_for_m001:6mo",
    "expires_at": "2026-11-30T00:00:00Z"
  }
}
test("2.4 Push trigger 2", "POST", "/v1/context", data=payload_t2, expected_status=[200])

payload_t3 = {
  "scope": "trigger",
  "context_id": "trg_022_cde_webinar_dentists",
  "version": 1,
  "delivered_at": "2026-09-26T11:05:00Z",
  "payload": {
    "id": "trg_022_cde_webinar_dentists",
    "scope": "merchant",
    "kind": "cde_opportunity",
    "source": "external",
    "merchant_id": "m_001_drmeera_dentist_delhi",
    "customer_id": None,
    "payload": {"digest_item_id": "d_2026W17_ida_webinar", "credits": 2, "fee": "free_for_members"},
    "urgency": 1,
    "suppression_key": "cde:dentists:2026-11-02",
    "expires_at": "2026-11-02T19:00:00+05:30"
  }
}
test("2.5 Push trigger 3", "POST", "/v1/context", data=payload_t3, expected_status=[200])

test("2.6 GET /v1/healthz", "GET", "/v1/healthz", expected_status=[200])

payload_3_1 = {
  "now": "2026-09-26T10:35:00Z",
  "available_triggers": ["trg_001_research_digest_dentists"]
}
test("3.1 Tick research", "POST", "/v1/tick", data=payload_3_1, expected_status=[200])

payload_3_2 = {
  "now": "2026-09-26T11:05:00Z",
  "available_triggers": ["trg_003_recall_due_priya"]
}
test("3.2 Tick recall", "POST", "/v1/tick", data=payload_3_2, expected_status=[200])

payload_3_3 = {
  "now": "2026-09-26T11:10:00Z",
  "available_triggers": ["trg_does_not_exist"]
}
test("3.3 Tick unknown", "POST", "/v1/tick", data=payload_3_3, expected_status=[200])

payload_3_4 = {
  "now": "2026-09-26T11:11:00Z",
  "available_triggers": []
}
test("3.4 Tick empty", "POST", "/v1/tick", data=payload_3_4, expected_status=[200])

test("3.5 Tick repeat", "POST", "/v1/tick", data=payload_3_1, expected_status=[200])

