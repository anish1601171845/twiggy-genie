"""Dataset mapping, validation and normalization for the official Twiggy CSV/JSON files.

Actual official columns (inspected, see datasets/README.md):
  restaurants: id,name,city,cuisine,description,lat,lng,rating,open_hours,is_open,price_band
  dishes:      id,restaurant_id,name,veg_type,jain_friendly,spice_level,allergens,price,prep_minutes,rating
"""
from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.guardrails import allergens as allergen_rules
from app.guardrails import diet as diet_rules
from app.guardrails.injection import detect
from app.services.pricing import delivery_fee_for_band
from app.utils.money import rupees_to_paise

RESTAURANT_MAP = {
    "id": "id", "restaurant_id": "id", "name": "name", "city": "city", "cuisine": "cuisine", "cuisines": "cuisine",
    "description": "description", "lat": "latitude", "latitude": "latitude", "lng": "longitude",
    "lon": "longitude", "longitude": "longitude", "rating": "rating", "open_hours": "open_hours",
    "opening_time": "opening_time", "closing_time": "closing_time", "is_open": "is_open",
    "price_band": "price_band", "delivery_fee": "delivery_fee",
}
DISH_MAP = {
    "id": "id", "dish_id": "id", "restaurant_id": "restaurant_id", "name": "name", "veg_type": "diet",
    "diet": "diet", "jain_friendly": "jain_friendly", "spice_level": "spice_level", "allergens": "allergens",
    "price": "price", "prep_minutes": "prep_time_minutes", "prep_time_minutes": "prep_time_minutes",
    "rating": "rating", "availability": "is_available", "is_available": "is_available",
}
SPICE_WORDS = {"none": 0, "mild": 1, "low": 1, "medium": 3, "hot": 4, "high": 4, "very hot": 5, "extra": 5}


@dataclass
class Report:
    source_files: dict[str, str] = field(default_factory=dict)
    restaurants: int = 0
    dishes: int = 0
    cities: list[str] = field(default_factory=list)
    duplicates: list[str] = field(default_factory=list)
    orphan_dishes: list[str] = field(default_factory=list)
    missing_values: dict[str, int] = field(default_factory=dict)
    type_errors: list[str] = field(default_factory=list)
    injection_flags: list[dict[str, Any]] = field(default_factory=list)
    closed_flag: list[str] = field(default_factory=list)
    overnight_hours: list[str] = field(default_factory=list)
    allergen_vocabulary: list[str] = field(default_factory=list)
    empty_allergen_cells: int = 0
    unmapped_columns: dict[str, list[str]] = field(default_factory=dict)


    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def _truthy(v: Any) -> bool:
    return str(v).strip().lower() in {"true", "1", "yes", "y", "t"}


def _read(path: Path) -> list[dict[str, Any]]:
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else data.get("items") or data.get("data") or []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _find(dir_: Path, stem: str) -> Path:
    for ext in (".csv", ".json"):
        p = dir_ / f"{stem}{ext}"
        if p.exists():
            return p
    raise FileNotFoundError(f"{stem}.csv/.json not found in {dir_}")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def load(raw_dir: Path) -> tuple[list[dict], list[dict], Report]:
    rep = Report()
    rp, dp = _find(raw_dir, "restaurants"), _find(raw_dir, "dishes")
    rep.source_files = {rp.name: _sha(rp), dp.name: _sha(dp)}
    rrows, drows = _read(rp), _read(dp)
    if rrows:
        rep.unmapped_columns["restaurants"] = [c for c in rrows[0] if c not in RESTAURANT_MAP]
    if drows:
        rep.unmapped_columns["dishes"] = [c for c in drows[0] if c not in DISH_MAP]

    restaurants: dict[str, dict] = {}
    for raw in rrows:
        r: dict[str, Any] = {RESTAURANT_MAP[k]: v for k, v in raw.items() if k in RESTAURANT_MAP}
        rid = str(r.get("id", "")).strip()
        if not rid:
            rep.missing_values["restaurant.id"] = rep.missing_values.get("restaurant.id", 0) + 1
            continue
        if rid in restaurants:
            rep.duplicates.append(rid)
            continue
        for f_ in ("name", "city", "cuisine"):
            if not str(r.get(f_, "")).strip():
                rep.missing_values[f"restaurant.{f_}"] = rep.missing_values.get(f"restaurant.{f_}", 0) + 1
        try:
            if "open_hours" in r:
                o, c = str(r["open_hours"]).split("-")
            else:
                o, c = str(r["opening_time"]), str(r["closing_time"])
            lat = float(r["latitude"]) if str(r.get("latitude", "")).strip() else None
            lng = float(r["longitude"]) if str(r.get("longitude", "")).strip() else None
            band = int(r.get("price_band") or 2)
            fee = rupees_to_paise(r["delivery_fee"]) if r.get("delivery_fee") else delivery_fee_for_band(band)
            desc = str(r.get("description", ""))
            flags = detect(desc)
            rec: dict[str, Any] = {
                "id": rid, "name": str(r["name"]).strip(), "city": str(r["city"]).strip(),
                "cuisine": str(r["cuisine"]).strip(), "description": desc, "description_flagged": bool(flags),
                "latitude": lat, "longitude": lng, "rating": float(r["rating"]) if r.get("rating") else None,
                "opening_time": o.strip(), "closing_time": c.strip(),
                "is_open": _truthy(r.get("is_open", "true")), "price_band": band, "delivery_fee_paise": fee,
                "timezone": "Asia/Kolkata", "source": f"official:{rp.name}",
            }
        except (ValueError, KeyError) as exc:
            rep.type_errors.append(f"restaurant {rid}: {exc}")
            continue
        if flags:
            rep.injection_flags.append({"restaurant_id": rid, "patterns": flags})
        if not rec["is_open"]:
            rep.closed_flag.append(rid)
        if rec["opening_time"] > rec["closing_time"]:
            rep.overnight_hours.append(rid)
        restaurants[rid] = rec

    dishes: dict[str, dict] = {}
    vocab: set[str] = set()
    policy = get_settings().allergen_empty_policy
    for raw in drows:
        d: dict[str, Any] = {DISH_MAP[k]: v for k, v in raw.items() if k in DISH_MAP}
        did = str(d.get("id", "")).strip()
        if not did:
            rep.missing_values["dish.id"] = rep.missing_values.get("dish.id", 0) + 1
            continue
        if did in dishes:
            rep.duplicates.append(did)
            continue
        rid = str(d.get("restaurant_id", "")).strip()
        if rid not in restaurants:
            rep.orphan_dishes.append(did)
            continue
        try:
            cell = str(d.get("allergens") or "").strip()
            allergens = allergen_rules.parse_dataset_cell(cell)
            vocab.update(allergens)
            if cell:
                status = "declared"
            else:
                rep.empty_allergen_cells += 1
                status = "none_declared" if policy == "none_declared" else "unknown"
            spice_raw = str(d.get("spice_level", "0")).strip().lower()
            spice = int(spice_raw) if spice_raw.isdigit() else SPICE_WORDS[spice_raw]
            rec2: dict[str, Any] = {
                "id": did, "restaurant_id": rid, "name": str(d["name"]).strip(),
                "diet": diet_rules.normalize_dish_diet(str(d["diet"])),
                "jain_friendly": _truthy(d.get("jain_friendly", "false")),
                "spice_level": max(0, min(5, spice)), "allergens": allergens,
                "allergen_information_status": status, "price_paise": rupees_to_paise(d["price"]),
                "prep_time_minutes": int(d["prep_time_minutes"]),
                "rating": float(d["rating"]) if d.get("rating") else None,
                "is_available": _truthy(d["is_available"]) if "is_available" in d else True,
                "source": f"official:{dp.name}",
            }
            if rec2["price_paise"] < 0:
                raise ValueError("negative price")
            if rec2["jain_friendly"] and rec2["diet"] != "veg":
                raise ValueError("jain_friendly dish is not veg")
        except (ValueError, KeyError) as exc:
            rep.type_errors.append(f"dish {did}: {exc}")
            continue
        dishes[did] = rec2

    rep.restaurants, rep.dishes = len(restaurants), len(dishes)
    rep.cities = sorted({r["city"] for r in restaurants.values()})
    rep.allergen_vocabulary = sorted(vocab)
    return list(restaurants.values()), list(dishes.values()), rep
