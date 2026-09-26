#!/bin/bash
HOST="https://magicpin-ai-challenge-semj.onrender.com"

# Push Category
curl -s -X POST "$HOST/v1/context" -H 'Content-Type: application/json' -d '{
  "scope": "category",
  "context_id": "dentists",
  "version": 1,
  "payload": {
    "slug": "dentists",
    "display_name": "Dentists",
    "voice": {
      "tone": "peer_clinical",
      "register": "respectful_collegial",
      "code_mix": "hindi_english_natural",
      "vocab_allowed": ["fluoride varnish", "scaling"],
      "vocab_taboo": ["guaranteed"],
      "salutation_examples": ["Dr. {first_name}"],
      "tone_examples": ["Worth a look"]
    },
    "offer_catalog": []
  }
}'

# Push Merchant V4
curl -s -X POST "$HOST/v1/context" -H 'Content-Type: application/json' -d '{
  "scope": "merchant",
  "context_id": "m_001_drmeera_dentist_delhi",
  "version": 4,
  "payload": {
    "merchant_id": "m_001_drmeera_dentist_delhi",
    "category_slug": "dentists",
    "identity": {
      "name": "Dr. Meera'\''s Dental Clinic",
      "city": "Delhi",
      "locality": "South Ext",
      "place_id": "ChIJ_LAJPATNAGAR_DENTIST_001",
      "owner_first_name": "Meera",
      "languages": ["en"]
    },
    "performance": {
      "window_days": 30,
      "views": 3100,
      "calls": 25,
      "directions": 45,
      "ctr": 0.035,
      "delta_7d": {
        "views_pct": 0.28,
        "calls_pct": -0.05,
        "ctr_pct": 0.02
      }
    }
  }
}'

# Push Trigger
curl -s -X POST "$HOST/v1/context" -H 'Content-Type: application/json' -d '{
  "scope": "trigger",
  "context_id": "trg_test_perf_spike_meera",
  "version": 2,
  "payload": {
    "id": "trg_test_perf_spike_meera",
    "scope": "merchant",
    "kind": "perf_spike",
    "source": "internal",
    "merchant_id": "m_001_drmeera_dentist_delhi",
    "suppression_key": "perf_spike_test_53_render",
    "expires_at": "2026-10-26T23:59:59Z",
    "payload": {}
  }
}'

# Tick
curl -s -X POST "$HOST/v1/tick" -H 'Content-Type: application/json' -d '{
  "now": "2026-09-26T11:17:00Z",
  "available_triggers": ["trg_test_perf_spike_meera"]
}' | jq
