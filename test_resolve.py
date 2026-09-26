import requests

payload = {
  "now": "2026-09-26T10:35:00Z",
  "available_triggers": ["trg_001_research_digest_dentists"]
}
r = requests.post("http://localhost:8080/v1/tick", json=payload)
print(r.json())
