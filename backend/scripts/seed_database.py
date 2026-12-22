"""Idempotent seeding of the official catalogue.

  * Inserts missing restaurants/dishes, preserving official ids and values.
  * Existing rows that differ are NOT overwritten unless --update is given (reported as conflicts).
  * Writes datasets/processed/import_report.json.

    python -m scripts.seed_database [--raw PATH] [--update] [--create-schema]
"""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from sqlalchemy import select

from app.database.base import Base
from app.database.connection import get_engine, get_sessionmaker
from app.ingest import load
from app.models import Dish, Restaurant

ROOT = Path(__file__).resolve().parents[2]


async def seed(raw: Path, update: bool = False, create_schema: bool = False) -> dict:
    rests, dishes, rep = load(raw)
    if rep.type_errors or rep.orphan_dishes:
        print("WARNING: rows skipped:", rep.type_errors[:10], rep.orphan_dishes[:10])
    if create_schema:
        async with get_engine().begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    stats = {"inserted_restaurants": 0, "inserted_dishes": 0, "conflicts": [], "updated": 0}
    async with get_sessionmaker()() as db:
        existing_r = {r.id: r for r in (await db.execute(select(Restaurant))).scalars()}
        existing_d = {d.id: d for d in (await db.execute(select(Dish))).scalars()}
        for model, rows, existing, key in ((Restaurant, rests, existing_r, "inserted_restaurants"),
                                           (Dish, dishes, existing_d, "inserted_dishes")):
            for row in rows:
                cur = existing.get(row["id"])
                if cur is None:
                    db.add(model(**row))
                    stats[key] += 1
                    continue
                diff = {k: v for k, v in row.items() if getattr(cur, k) != v}
                if diff:
                    if update:
                        for k, v in diff.items():
                            setattr(cur, k, v)
                        stats["updated"] += 1
                    else:
                        stats["conflicts"].append({"id": row["id"], "fields": sorted(diff)})
            await db.flush()
        await db.commit()
    out = {**rep.as_dict(), "seed": stats}
    p = ROOT / "datasets" / "processed" / "import_report.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=2))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default=str(ROOT / "datasets" / "raw"))
    ap.add_argument("--update", action="store_true")
    ap.add_argument("--create-schema", action="store_true")
    a = ap.parse_args()
    out = asyncio.run(seed(Path(a.raw), a.update, a.create_schema))
    print(json.dumps({k: out[k] for k in ("restaurants", "dishes", "cities", "seed")}, indent=2)[:3000])


if __name__ == "__main__":
    main()
