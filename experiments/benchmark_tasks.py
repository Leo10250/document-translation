"""Compare evidence preparation and verify explicit batch recovery on local pages."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import sys
from time import perf_counter
from unittest.mock import patch

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("report", type=Path)
p.add_argument("audit", type=Path)
p.add_argument("frames", type=Path)
p.add_argument("candidates", type=Path)
p.add_argument("output", type=Path)
args = p.parse_args()
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "document-translation/scripts"))
from inspect_source import evidence, review_line
import review_tasks
from source_files import file_digest, read_json, save_json

args.output.mkdir(parents=True)
report = read_json(args.report)
group = review_tasks.project(report, candidates=args.candidates,
                             frames=json.loads(args.frames.read_text(encoding="utf-8-sig")))
tasks = group["tasks"]
for category in ("review", "attention"):
    flat = sorted((r["index"], r["finding"]) for task in tasks for r in task["findings"] if r["category"] == category)
    assert [row for _,row in flat] == report[category]
assert len({r["finding_id"] for task in tasks for r in task["findings"]}) == sum(map(len, (report["review"], report["attention"])))
assert len(group["frames"]) == 1
assert sum("short_column_candidate" in item for task in tasks for item in task["findings"]) == 12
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

with args.audit.open(encoding="utf-8-sig", newline="") as file:
    ledger = list(csv.DictReader(file))
checks = {}
for page_n in (8, 77):
    task = next(t for t in tasks if t["page"] == f"p{page_n:05}" and not t["line"])
    source = Path(task["source"])
    decisions = []
    for label in ledger:
        if label["page"] != str(page_n) or not label["locator"].startswith("p"):
            continue
        text = label["raw_text"]
        if label["verdict"] == "match":
            after = text
        elif page_n == 77 and label["locator"] == "p00077-l0009":
            after = text.replace("いつの問にか", "いつの間にか")
            assert after != text
        else:
            continue
        decisions.append({"id": label["locator"], "expected_text": text, "after": after,
                          "reason": "Original verified during the image audit"})
    outputs = {}
    for method in ("individual", "group"):
        dst = args.output / method / source.name
        dst.parent.mkdir(exist_ok=True)
        save_json(dst, read_json(source))
        img = Path(evidence(dst, full_page=True)["image"])
        if method == "individual":
            for row in decisions:
                review_line(dst, row["id"], after=row["after"], expected_text=row["expected_text"],
                            reason=row["reason"], image=img)
        else:
            if page_n == 8:
                assert len(decisions) > 32
                original = review_tasks.review_lines
                def interrupted(path, lines, **kwargs):
                    if len(lines) < 32:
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
