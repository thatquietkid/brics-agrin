"""Crop/disease taxonomy derived from the PlantVillage class list.

Used for soft-matching externally submitted disease alerts: reports outside
the known taxonomy are still accepted (DPG interoperability), just flagged.
"""

import json
from functools import lru_cache
from pathlib import Path

_LABELS_PATH = Path(__file__).parent.parent / "ml_models" / "class_names.json"


@lru_cache(maxsize=1)
def _load() -> tuple[set[str], set[tuple[str, str]]]:
    labels = json.loads(_LABELS_PATH.read_text(encoding="utf-8"))
    crops: set[str] = set()
    pairs: set[tuple[str, str]] = set()
    for label in labels:
        crop, _, disease = label.partition("___")
        crop_norm = crop.replace("_", " ").strip().lower()
        disease_norm = disease.replace("_", " ").strip().lower()
        crops.add(crop_norm)
        pairs.add((crop_norm, disease_norm))
    return crops, pairs


def known_crops() -> set[str]:
    return _load()[0]


def matches_known_taxonomy(crop: str, disease: str) -> bool:
    _, pairs = _load()
    return (crop.strip().lower(), disease.strip().lower()) in pairs
