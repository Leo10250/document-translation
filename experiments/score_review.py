"""Score local findings after the proposed workflow has run."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("audit", type=Path)
p.add_argument("original", type=Path)
p.add_argument("report", type=Path)
p.add_argument("output", type=Path)
p.add_argument("--titles", type=Path)
p.add_argument("--expect-extra", action="store_true")
args = p.parse_args()

def table(name):
    with (args.audit / name).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))

def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

before, after = read(args.original), read(args.report)
ledger = table("findings.csv")
original = before["review"] + before["attention"]
assert len(ledger) == len(original)
rows = after["review"] + after["attention"]
def key(item):
    return (item["page"], item.get("id"), item["reason"], tuple(item.get("limits", ())), item.get("detail")
            if "id" not in item else None)

actual = Counter(map(key, rows))
title_members = read(args.titles)["members"].values() if args.titles else []
titles = {item["id"] for item in title_members}
deferred = {item["id"] for item in after.get("deferred", [])}
alerts = {item.get("id") for item in rows}
checks, states = [], Counter()
error_classes = {"text error", "punctuation", "omission", "header error", "spurious"}
for item, label in zip(original, ledger):
    assert item["page"] == f"p{int(label['page']):05}" and item["reason"] == label["signal"]
    saved = read(Path(item["source"]))
    assert saved["source"]["image_sha256"] == label["image_sha256"]
    if "id" in item:
        assert item["id"] == label["locator"] and item["text"] == label["raw_text"]
    if actual[key(item)]:
        actual[key(item)] -= 1
        action = "retained"
    elif label["verdict"] == "layout check" and args.titles:
        revised = [k for k,v in actual.items() if v and k[:3] == key(item)[:3]
                   and set(k[3]) == set(item["limits"]) - {"unsupported_body_layout"}]
        assert len(revised) == 1, ("lost layout check", key(item))
        actual[revised[0]] -= 1
        action = "retained with revised limits"
    elif item.get("id") in titles:
        action = "verified title"
        assert label["verdict"] in ("match", "header error")
    elif item.get("id") in deferred:
        action = "deferred"
        assert label["verdict"] == "match"
    elif label["verdict"] == "redundant fallback" and args.titles:
        action = "title-only fallback cleared"
    else:
        raise AssertionError(("unexplained disappearance", key(item)))
    states[(label["verdict"], action)] += 1
    checks.append({"locator": label["locator"], "page": label["page"], "signal": label["signal"],
                   "verdict": label["verdict"], "action": action, "known_error": label["verdict"] in error_classes})
extras = {r["locator"] for r in table("repetition-study.csv") if r["panel"] == "below threshold" and r["error"] == "True"}
if args.expect_extra:
    assert extras <= alerts, sorted(extras - alerts)
stats = {"rows": len(rows), "deferred": len(deferred), "known_original_errors": sum(r["known_error"] for r in checks),
         "extra_errors_present": len(extras & alerts), "extra_errors_total": len(extras),
         "decisions": {" / ".join(k): v for k,v in states.items()}}
with args.output.open("x", encoding="utf-8") as file:
    json.dump({"stats": stats, "ledger": checks}, file, indent=2)
print(json.dumps(stats, indent=2))
