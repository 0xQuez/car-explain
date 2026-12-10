#!/usr/bin/env python3
"""Step 1b — Relevance gate.

Wikipedia search returns homonyms (Detroit Pistons, Felix the Cat), model
catalogues (Porsche 911 (996)) and company pages. A candidate survives only if:

  1. its title names a part, fluid, or system concept; and
  2. its visible category graph is automotive; and
  3. it is not a list, a model, a company, a biography, or a legal page.

Hidden maintenance categories ("All articles needing additional references")
are excluded server-side with clshow=!hidden. Without that, a 50-title batch
truncates on maintenance noise and real automotive categories are lost.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import KB, read_jsonl, wiki, write_jsonl  # noqa: E402

PART_TERM = re.compile(
    r"engine|motor\b|piston|cylinder|valve|camshaft|crankshaft|crankcase|crank|"
    r"gasket|block\b|cylinder head|oil|pump|radiator|coolant|thermostat|injector|"
    r"carburetor|throttle|manifold|turbo|supercharg|intercooler|air filter|"
    r"fuel|tank|spark|ignition|coil|distributor|battery|alternator|starter|fuse|"
    r"wiring|wire harness|can bus|transmission|gearbox|gear\b|gear train|gearing|"
    r"clutch|torque|differential|driveshaft|drive shaft|axle|joint\b|"
    r"brake|caliper|brake pad|brake fluid|brake fade|booster|anti-lock|abs\b|"
    r"suspension|strut|spring|damper|shock absorber|control arm|bushing|"
    r"anti-roll|sway bar|steering|rack and pinion|camber|caster|"
    r"tire|tread|wheel\b|rim\b|tpms|inflation pressure|rolling resistance|"
    r"chassis|frame|unibody|monocoque|crumple|bumper|seat belt|airbag|"
    r"windshield|hvac|air conditioning|exhaust|catalytic|muffler|silencer|"
    r"oxygen sensor|lambda|emission|egr\b|particulate|evaporative|"
    r"lubricat|viscosity|friction|octane|diesel|gasoline|petrol|hybrid|"
    r"drivetrain|four-wheel drive|all-wheel drive|transaxle|powertrain|"
    r"vehicle|automobile|automotive|lighting",
    re.I,
)
KEEP_CAT = re.compile(
    r"automotive|automobile|motor vehicle|land vehicle|road vehicle|vehicles?\b|"
    r"internal combustion|engines?\b|pistons?|crankshaft|camshaft|valvetrain|poppet valve|"
    r"transmissions?|gears?\b|clutch|torque converter|differentials?|drivetrain|driveshaft|"
    r"brakes?\b|braking|suspension|steering|tires?\b|wheels?\b|axles?\b|four-wheel|all-wheel|"
    r"fuel injection|carburetor|turbocharg|supercharg|intercooler|"
    r"exhaust|catalytic|emission control|lubricants?|motor oil|coolant|radiator|"
    r"ignition|spark plug|automotive battery|alternator|starter motor|"
    r"airbags?|seat belts?|chassis|vehicle safety|automotive lighting|"
    r"octane|diesel|gasoline|petrol|fuel",
    re.I,
)
DROP_HARD = re.compile(
    r"^list of|\(band\)|\(album\)|\(film\)|\(novel\)|\(song\)|disambiguation",
    re.I,
)
DROP_CAT_HARD = re.compile(
    r"cars introduced|vehicle models|car models|automobile manufacturers|"
    r"car manufacturers|auto parts retailers|vehicle manufacturing companies|"
    r"legislation|births|deaths|inventors|businesspeople",
    re.I,
)


def fetch_categories(titles, batch=20):
    cats = {}
    for i in range(0, len(titles), batch):
        chunk = titles[i:i + batch]
        data = wiki({"action": "query", "prop": "categories", "cllimit": "max",
                     "clshow": "!hidden", "titles": "|".join(chunk)})
        for p in data.get("query", {}).get("pages", []):
            cats[p["title"]] = [c["title"].replace("Category:", "") for c in p.get("categories", [])]
        print(f"  categories {min(i + batch, len(titles))}/{len(titles)}")
    return cats


def main():
    cands = read_jsonl(os.path.join(KB, "candidates.jsonl"))
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "drop_list.json"), encoding="utf-8") as f:
        explicit_drop = {t.lower() for t in json.load(f)["drop"]}
    cats = fetch_categories([c["title"] for c in cands])
    kept, dropped = [], []
    for c in cands:
        cl = cats.get(c["title"], [])
        cat_text = " | ".join(cl)
        reason = None
        if c["title"].lower() in explicit_drop:
            reason = "explicit drop list"
        elif DROP_HARD.search(c["title"]) or DROP_CAT_HARD.search(cat_text):
            reason = "list/model/company page"
        elif not PART_TERM.search(c["title"]):
            reason = "title names no automotive part"
        elif not KEEP_CAT.search(cat_text):
            reason = "no automotive category"
        (dropped if reason else kept).append({**c, "drop_reason": reason, "categories": cl[:8]})

    write_jsonl(os.path.join(KB, "candidates_filtered.jsonl"), kept)
    write_jsonl(os.path.join(KB, "candidates_dropped.jsonl"), dropped)
    print(f"\nKEPT {len(kept)} / {len(cands)}  (dropped {len(dropped)})")
    for c in sorted(kept, key=lambda x: x["systems"][0]):
        print(f"  {c['wordcount']:6d}  {','.join(c['systems'])[:26]:26s} {c['title']}")


if __name__ == "__main__":
    main()
