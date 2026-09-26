"""
scripts/generate_submission.py
==============================
Generates the submission.jsonl file for the 30 canonical test pairs.
"""

import json
import os
import sys
from pathlib import Path

# Ensure we can import from the composer package
sys.path.insert(0, str(Path(__file__).parent.parent))

from composer.contexts import ContextStore
from composer.engine import Composer

EXPANDED_DIR = Path(__file__).parent.parent / "dataset" / "expanded"

def load_json(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def load_all_contexts(store: ContextStore):
    # Load categories
    for f in (EXPANDED_DIR / "categories").glob("*.json"):
        store.store("category", f.stem, 1, load_json(f))
    # Load merchants
    for f in (EXPANDED_DIR / "merchants").glob("*.json"):
        p = load_json(f)
        store.store("merchant", p["merchant_id"], 1, p)
    # Load customers
    for f in (EXPANDED_DIR / "customers").glob("*.json"):
        p = load_json(f)
        store.store("customer", p["customer_id"], 1, p)
    # Load triggers
    for f in (EXPANDED_DIR / "triggers").glob("*.json"):
        p = load_json(f)
        store.store("trigger", p["id"], 1, p)

def main():
    if not os.environ.get("GEMINI_API_KEY"):
        print("WARNING: GEMINI_API_KEY is missing. Outputs will be fallback responses!")
        
    store = ContextStore()
    load_all_contexts(store)
    composer = Composer()
    
    test_pairs_path = EXPANDED_DIR / "test_pairs.json"
    if not test_pairs_path.exists():
        print(f"Error: {test_pairs_path} not found.")
        return
        
    test_pairs = load_json(test_pairs_path)["pairs"]
    
    out_file = EXPANDED_DIR / "submission.jsonl"
    
    results = []
    messages = []
    
    print(f"Generating {len(test_pairs)} submissions...")
    
    with open(out_file, "w", encoding="utf-8") as out:
        for idx, pair in enumerate(test_pairs):
            merchant_id = pair["merchant_id"]
            trigger_id = pair["trigger_id"]
            test_id = pair.get("test_id", f"test_{idx+1}")
            
            resolved = store.resolve(trigger_id)
            if not resolved:
                print(f"Failed to resolve {trigger_id}")
                continue
                
            try:
                msg = composer.compose(
                    category=resolved["category"],
                    merchant=resolved["merchant"],
                    trigger=resolved["trigger"],
                    customer=resolved["customer"]
                )
                
                # Check for URLs
                has_url = "http" in msg.body or "www." in msg.body
                
                # Check for taboo words
                taboos = resolved["category"].voice.effective_taboos()
                body_lower = msg.body.lower()
                has_taboo = any(t.lower() in body_lower for t in taboos)
                
                submission = {
                    "test_id": test_id,
                    "body": msg.body,
                    "cta": msg.cta,
                    "send_as": msg.send_as,
                    "suppression_key": msg.suppression_key,
                    "rationale": msg.rationale
                }
                
                out.write(json.dumps(submission) + "\n")
                
                results.append({
                    "test_id": test_id,
                    "category": resolved["category"].slug,
                    "kind": resolved["trigger"].kind,
                    "length": len(msg.body),
                    "taboo": has_taboo,
                    "url": has_url
                })
                messages.append((test_id, msg.body))
                
            except Exception as e:
                print(f"Error composing {test_id}: {e}")
                
    print("\n" + "="*90)
    print(f"{'TEST ID':<15} | {'CATEGORY':<12} | {'TRIGGER KIND':<35} | {'LEN':<5} | {'TABOO':<5} | {'URL':<5}")
    print("-" * 90)
    for r in results:
        print(f"{r['test_id']:<15} | {r['category']:<12} | {r['kind']:<35} | {r['length']:<5} | {str(r['taboo']):<5} | {str(r['url']):<5}")
    print("="*90)
    
    print(f"\nWritten {len(results)} outputs to {out_file}")
    
    print("\n--- GENERATED MESSAGES ---")
    for test_id, body in messages:
        print(f"[{test_id}]: {body}")

if __name__ == "__main__":
    main()
