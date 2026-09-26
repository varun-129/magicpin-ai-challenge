#!/bin/bash
HOST="http://127.0.0.1:8080"

echo "Waiting 20 seconds for rate limit to clear..."
sleep 20

# Push fresh trigger
curl -s -X POST "$HOST/v1/context" -H 'Content-Type: application/json' -d '{
  "scope": "trigger",
  "context_id": "trg_test_perf_spike_meera",
  "version": 4,
  "payload": {
    "id": "trg_test_perf_spike_meera",
    "scope": "merchant",
    "kind": "perf_spike",
    "source": "internal",
    "merchant_id": "m_001_drmeera_dentist_delhi",
    "suppression_key": "perf_spike_final_test_999",
    "expires_at": "2026-10-26T23:59:59Z",
    "payload": {}
  }
}'

# Tick
curl -s -X POST "$HOST/v1/tick" -H 'Content-Type: application/json' -d '{
  "now": "2026-09-26T11:17:00Z",
  "available_triggers": ["trg_test_perf_spike_meera"]
}' | jq
