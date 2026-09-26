#!/bin/bash
curl -s -X POST http://127.0.0.1:8080/v1/context -H 'Content-Type: application/json' -d '{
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

curl -s -X POST http://127.0.0.1:8080/v1/tick -H 'Content-Type: application/json' -d '{
  "now": "2026-09-26T11:17:00Z",
  "available_triggers": ["trg_test_perf_spike_meera"]
}' | jq
