import json
from pydantic import ValidationError
from composer.contexts import MerchantContext

data = {
    "merchant_id": "m_001_drmeera_dentist_delhi",
    "category_slug": "dentists",
    "identity": {
      "name": "Dr. Meera's Dental Clinic",
      "city": "Delhi",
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

try:
    MerchantContext(**data)
    print("VALID!")
except ValidationError as e:
    print("INVALID!")
    print(e)
