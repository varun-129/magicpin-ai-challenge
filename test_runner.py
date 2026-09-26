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
        print(f"Response: {resp.text}")
        
        if expected_status and resp.status_code not in expected_status:
            print(f"FAILED: Expected {expected_status}, got {resp.status_code}")
            return False, resp.json()
        return True, resp.json()
    except Exception as e:
        print(f"Error: {e}")
        return False, None

# 0.1
test("0.1 GET /v1/healthz", "GET", "/v1/healthz", expected_status=[200])

# 0.2
test("0.2 GET /v1/metadata", "GET", "/v1/metadata", expected_status=[200])

# 1.1
payload_1_1 = {
  "scope": "category",
  "context_id": "dentists",
  "version": 1,
  "delivered_at": "2026-09-26T09:45:00Z",
  "payload": {
    "slug": "dentists",
    "display_name": "Dentists",
    "voice": {
      "tone": "peer_clinical",
      "vocab_allowed": ["scaling"],
      "vocab_taboo": ["guaranteed"]
    }
  }
}
test("1.1 Push category v1", "POST", "/v1/context", data=payload_1_1, expected_status=[200])

# 1.2
test("1.2 Idempotency", "POST", "/v1/context", data=payload_1_1, expected_status=[200])

# 1.3
payload_1_3 = payload_1_1.copy()
payload_1_3["version"] = 2
test("1.3 Version bump", "POST", "/v1/context", data=payload_1_3, expected_status=[200])

# 1.4
test("1.4 Stale version", "POST", "/v1/context", data=payload_1_1, expected_status=[409])

# 1.5
payload_1_5 = {"scope": "banana", "context_id": "x", "version": 1, "payload": {}}
test("1.5 Invalid scope", "POST", "/v1/context", data=payload_1_5, expected_status=[400, 422])

# 1.6
payload_1_6 = {"scope": "category"}
test("1.6 Malformed", "POST", "/v1/context", data=payload_1_6, expected_status=[400, 422])

