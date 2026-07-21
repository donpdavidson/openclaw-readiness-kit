#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.readiness import detect_drift, evaluate_matrix, preflight


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


baseline = load(ROOT / "fixtures/config-baseline.json")
candidate = load(ROOT / "fixtures/config-match.json")
rows = load(ROOT / "examples/pass.json")["rows"]
output = {
    "drift": detect_drift(baseline, candidate).as_dict(),
    "external_effects": [],
    "matrix": evaluate_matrix(rows).as_dict(),
    "preflight": preflight(candidate).as_dict(),
}
output["status"] = (
    "PASS"
    if all(output[key]["status"] == "PASS" for key in ("drift", "matrix", "preflight"))
    else "BLOCKED"
)
(ROOT / "evidence").mkdir(exist_ok=True)
(ROOT / "evidence/example.json").write_text(
    json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8"
)
print(json.dumps(output, indent=2, sort_keys=True))
raise SystemExit(0 if output["status"] == "PASS" else 1)
