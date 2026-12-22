"""Inspect the official dataset and print a validation report (no DB writes).

    python -m scripts.inspect_dataset [--raw ../datasets/raw]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.ingest import load


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default=str(Path(__file__).resolve().parents[2] / "datasets" / "raw"))
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / "datasets" / "processed" / "import_report.json"))
    a = ap.parse_args()
    _, _, rep = load(Path(a.raw))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(rep.as_dict(), indent=2))
    print(json.dumps(rep.as_dict(), indent=2))


if __name__ == "__main__":
    main()
