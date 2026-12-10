#!/usr/bin/env python3
"""Step 28 - Export the knowledge base for the app.

Writes app/src/data/kb.json: 12 systems with their overview, sources, parts and
per-system marker anchors. Anchors are fractions of the car (fx across width,
fy up from the ground, fz along the length) so a different GLB keeps them on the body.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import KB  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANCHOR = {
    "engine": [0.50, 0.62, 0.80], "cooling": [0.50, 0.42, 0.97], "fuel-system": [0.90, 0.50, 0.20],
    "ignition": [0.50, 0.64, 0.66], "exhaust": [0.50, 0.20, 0.02], "transmission": [0.92, 0.30, 0.48],
    "drivetrain": [0.74, 0.22, 0.16], "suspension": [0.95, 0.46, 0.70], "brakes": [0.05, 0.26, 0.74],
    "electrical": [0.18, 0.62, 0.70], "body-safety": [0.50, 1.00, 0.45], "wheels-tires": [0.05, 0.24, 0.24],
}


SHORT = {
    "fuel-system": "Fuel & Air", "cooling": "Cooling", "transmission": "Transmission",
    "drivetrain": "Drivetrain", "suspension": "Suspension", "body-safety": "Body & Safety",
    "wheels-tires": "Wheels & Tyres", "electrical": "Electrical", "exhaust": "Exhaust",
    "ignition": "Ignition", "engine": "Engine", "brakes": "Brakes",
}


def main():
    tax = json.load(open(os.path.join(ROOT, "pipeline", "taxonomy.json"), encoding="utf-8"))
    panels = {p["component_id"]: p for p in
              json.load(open(os.path.join(KB, "authored", "panels.json"), encoding="utf-8"))}
    ovs = {o["system"]: o for o in
           json.load(open(os.path.join(KB, "authored", "system_overviews.json"), encoding="utf-8"))}

    systems = []
    for s in tax["systems"]:
        o = ovs.get(s["id"], {})
        systems.append({
            "id": s["id"], "name": s["name"], "group": s.get("group", ""),
            "anchor": ANCHOR.get(s["id"], [0.5, 0.5, 0.5]),
            "cluster": "engine-bay" if s["id"] in ("engine", "ignition", "electrical", "cooling") else None,
            "short": SHORT.get(s["id"], s["name"]),
            "overview": o.get("text", ""),
            "sources": o.get("sources", []),
            "parts": [{
                "id": c["id"], "name": c["name"],
                "text": panels.get(c["id"], {}).get("text", ""),
                "sources": panels.get(c["id"], {}).get("sources", []),
            } for c in s["components"]],
        })

    out = {"vehicle": {"name": "2010 BMW M5", "chassis": "E60",
                       "engine": "S85 5.0L V10 · 500 hp"},
           "systems": systems}
    path = os.path.join(ROOT, "app", "src", "data", "kb.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(out, open(path, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    written = sum(1 for s in systems for p in s["parts"] if p["text"])
    print(f"wrote {path}: {len(systems)} systems, {written} part panels")


if __name__ == "__main__":
    main()
