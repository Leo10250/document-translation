"""Compare evidence preparation and verify explicit batch recovery on local pages."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import sys
from time import perf_counter
from unittest.mock import patch

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("report", type=Path)
p.add_argument("audit", type=Path, help="CSV of audited matches and optional verified corrected_text values")
p.add_argument("frames", type=Path)
p.add_argument("candidates", type=Path)
p.add_argument("output", type=Path)
p.add_argument("--pages", type=int, nargs="+", help="Logical page numbers to replay (default: two busiest audited pages)")
args = p.parse_args()
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "document-translation/scripts"))
from inspect_source import evidence, review_line
import review_tasks
from source_files import file_digest, read_json, save_json

args.output.mkdir(parents=True)
report = read_json(args.report)
frames = json.loads(args.frames.read_text(encoding="utf-8-sig"))
group = review_tasks.project(report, candidates=args.candidates, frames=frames)
tasks = group["tasks"]
for category in ("review", "attention"):
    flat = sorted((r["index"], r["finding"]) for task in tasks for r in task["findings"] if r["category"] == category)
    assert [row for _,row in flat] == report[category]
assert len({r["finding_id"] for task in tasks for r in task["findings"]}) == sum(map(len, (report["review"], report["attention"])))
assert len(group["frames"]) == len({Path(frame["image"]).resolve() for frame in frames if frame["suspect"]})
assert sum("short_column_candidate" in item for task in tasks for item in task["findings"]) == sum(
    row["reason"] == "short_column" for row in report["review"])
counts = Counter("column" if t["line"] else "page" for t in tasks)

def prepare(flat):
    start = perf_counter()
    written = 0
    for task in tasks:
        path = Path(task["source"])
        if flat:
            for item in task["findings"]:
                finding = item["finding"]
                ids = [finding["id"]] if item.get("bbox") else None
                evidence(path, ids=ids, full_page=not ids, output=args.output / "flat")
                written += 1
        else:
            ids = [task["line"]] if task["line"] else None
            evidence(path, ids=ids, full_page=not ids, output=args.output / "grouped")
            written += 1
    return {"views": written, "seconds": perf_counter() - start}

page_tasks = {task["page"]: task for task in tasks if not task["line"]}
by_page = defaultdict(list)
with args.audit.open(encoding="utf-8-sig", newline="") as file:
    for label in csv.DictReader(file):
        page = int(label["page"])
        if f"p{page:05}" not in page_tasks or not label["locator"].startswith("p"):
            continue
        text = label["raw_text"]
        after = text if label["verdict"] == "match" else label.get("corrected_text")
        if not after:
            continue
        by_page[page].append({"id": label["locator"], "expected_text": text, "after": after,
                              "reason": "Original verified during the image audit"})

pages = args.pages or sorted(by_page, key=lambda page: len(by_page[page]), reverse=True)[:2]
if not pages or any(page not in by_page for page in pages):
    p.error("Each selected page needs a full-page task and at least one audited line")
checks = {}
for page_n in pages:
    task = page_tasks[f"p{page_n:05}"]
    source = Path(task["source"])
    decisions = by_page[page_n]
    # Resolve existing evidence before copying the map into each benchmark directory.
    snapshot = read_json(source)
    snapshot["source"]["image"] = task["image"]
    for review in [*snapshot.get("reviews", {}).values(), snapshot.get("order_review"), snapshot.get("page_review")]:
        if review:
            for field in ("evidence", "supplement"):
                if review.get(field):
                    review[field] = str((source.parent / review[field]).resolve())
    outputs = {}
    for method in ("individual", "group"):
        dst = args.output / method / source.name
        dst.parent.mkdir(exist_ok=True)
        save_json(dst, snapshot)
        img = Path(evidence(dst, full_page=True)["image"])
        if method == "individual":
            for row in decisions:
                review_line(dst, row["id"], after=row["after"], expected_text=row["expected_text"],
                            reason=row["reason"], image=img)
        else:
            if len(decisions) > 32:
                original = review_tasks.review_lines
                def interrupted(path, lines, **kwargs):
                    if lines[0]["id"] != decisions[0]["id"]:
                        raise OSError("Simulated interruption")
                    return original(path, lines, **kwargs)
                with patch.object(review_tasks, "review_lines", interrupted):
                    result = review_tasks.apply_lines(dst, decisions, image=img, revision=file_digest(dst))
                assert len(result["completed"]) == 32 and result["pending"]
                selected = set(result["pending"])
            else:
                selected = {row["id"] for row in decisions}
            result = review_tasks.apply_lines(dst, [r for r in decisions if r["id"] in selected],
                                              image=img, revision=file_digest(dst))
            assert not result["pending"]
        outputs[method] = read_json(dst)
    assert outputs["group"] == outputs["individual"]
    checks[str(page_n)] = len(decisions)
    assert file_digest(source) == task["revision"]

stats = dict(groups=counts, flat=prepare(True), grouped=prepare(False), equivalent_decisions=checks)
save_json(args.output / "summary.json", stats)
save_json(args.output / "tasks.json", group)
print(stats)
