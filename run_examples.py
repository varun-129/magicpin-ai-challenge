"""
run_examples.py
===============
Runs the Vera Composer against 3 real dataset examples to verify output.
Uses the Gemini API via google-genai.
"""

import json
import os
import sys
from pathlib import Path

# Ensure we can import from the composer package
sys.path.insert(0, str(Path(__file__).parent))

from composer.contexts import ContextStore
from composer.engine import Composer

EXPANDED = Path(__file__).parent / "dataset" / "expanded"

def load_json(path: Path) -> dict:
    with open(path) as f:
        return json.load(f)

def run_example(name: str, trigger_id: str, store: ContextStore, composer: Composer):
    print(f"\n{'='*60}")
    print(f"EXAMPLE: {name} (Trigger: {trigger_id})")
    print(f"{'='*60}")
    
    resolved = store.resolve(trigger_id)
    if not resolved:
        print(f"Failed to resolve {trigger_id} in store. Are the files loaded?")
        return
        
    try:
        result = composer.compose(
            category=resolved["category"],
            merchant=resolved["merchant"],
            trigger=resolved["trigger"],
            customer=resolved["customer"],
        )
        print("\n--- JSON OUTPUT ---")
        print(json.dumps(result.model_dump(), indent=2))
        print("-------------------\n")
    except Exception as e:
        print(f"Composition failed: {e}")

def main():
    if not os.environ.get("GEMINI_API_KEY"):
        print("WARNING: GEMINI_API_KEY is not set in the environment.")
        print("The Composer will return fallback messages unless you provide the key.")
        
    # Load up the store with our specific examples
    store = ContextStore()
    
    # Categories
    for c in ["dentists.json", "salons.json", "gyms.json"]:
        p = load_json(EXPANDED / "categories" / c)
        store.store("category", p["slug"], 1, p)
        
    # Merchants
    for m in ["m_001_drmeera_dentist_delhi.json", "m_003_studio11_salon_hyderabad.json", "m_007_powerhouse_gym_bangalore.json"]:
        p = load_json(EXPANDED / "merchants" / m)
        store.store("merchant", p["merchant_id"], 1, p)
        
    # Customers
    # c_005_kavya_for_m003 (Salon / Bridal Followup)
    p = load_json(EXPANDED / "customers" / "c_005_kavya_for_m003.json")
    store.store("customer", p["customer_id"], 1, p)
    
    # Triggers
    # 1. Dr. Meera (research_digest)
    p = load_json(EXPANDED / "triggers" / "trg_001_research_digest_dentists.json")
    store.store("trigger", p["id"], 1, p)
    
    # 2. Salon (bridal_followup) - Using trg_011_wedding_package_followup_m003
    try:
        p = load_json(EXPANDED / "triggers" / "trg_011_wedding_package_followup_m003.json")
        store.store("trigger", p["id"], 1, p)
    except FileNotFoundError:
        # Fallback to creating a synthetic one for Kavya if the specific file isn't found
        store.store("trigger", "trg_011_wedding_package_followup_m003", 1, {
            "id": "trg_011_wedding_package_followup_m003",
            "scope": "customer",
            "kind": "wedding_package_followup",
            "source": "internal",
            "merchant_id": "m_003_studio11_salon_hyderabad",
            "customer_id": "c_005_kavya_for_m003",
            "payload": {
                "wedding_date": "2026-11-08",
                "days_to_wedding": 196,
                "trial_completed": "2026-03-22"
            },
            "urgency": 2,
            "suppression_key": "wedding:c_005_kavya:m003",
            "expires_at": "2026-06-30T00:00:00Z"
        })
    
    # 3. Gym (seasonal_perf_dip)
    p = load_json(EXPANDED / "triggers" / "trg_014_seasonal_acquisition_dip_powerhouse.json")
    store.store("trigger", p["id"], 1, p)

    composer = Composer()
    
    run_example("Dr. Meera / Research Digest (Merchant)", "trg_001_research_digest_dentists", store, composer)
    run_example("Studio11 Salon / Wedding Package Followup (Customer)", "trg_011_wedding_package_followup_m003", store, composer)
    run_example("PowerHouse Gym / Seasonal Dip (Merchant)", "trg_014_seasonal_acquisition_dip_powerhouse", store, composer)

if __name__ == "__main__":
    main()
