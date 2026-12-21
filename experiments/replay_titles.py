"""Replay adjudicated running-title decisions on copies of local source maps."""
import argparse
import os
from pathlib import Path
import shutil
import sys
from time import perf_counter

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("source", type=Path)
p.add_argument("cache", type=Path)
p.add_argument("output", type=Path)
p.add_argument("--exemplar", required=True)
p.add_argument("--decision-list", type=Path, required=True, help="JSON with visually verified line IDs and reason")
args = p.parse_args()
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "document-translation/scripts"))
from running_titles import apply, preview
from source_files import read_json, save_json, file_digest
from source_screen import screen

args.output.mkdir(parents=True)
copies = args.output / "maps"
originals = sorted(args.source.glob("p*.json"))
before_hashes = {path: file_digest(path) for path in originals}
# Store absolute source and review paths before moving maps to the experiment tree.
from source_text import source_document
paths = []
for path in originals:
    doc = source_document(path)
    # Preserve existing path references by copying evidence into the same relative location.
    dst = copies / path.name
    copied = read_json(path)
    copied["source"]["image"] = doc["source"]["image"]
    paths.append(dst)
    save_json(dst, copied)
for evidence_file in args.source.glob("evidence/*"):
    target = copies / "evidence" / evidence_file.name
    target.parent.mkdir(exist_ok=True)
    shutil.copyfile(evidence_file, target)
pre = screen(paths, args.cache, cached_only=True)
notes = read_json(args.decision_list)
start = perf_counter()
manifest = preview(paths, copies / (args.exemplar.split("-")[0] + ".json"), args.exemplar, args.output / "preview")
preview_seconds = perf_counter() - start
by_line = {row["id"]: key for key, row in manifest["members"].items()}
selected = [by_line[line] for line in notes["lines"]]
start = perf_counter()
result = apply(manifest, selected, notes["reason"])
apply_seconds = perf_counter() - start
assert not result["pending"], result
assert apply(manifest, selected, notes["reason"]) == result
post = screen(paths, args.cache, cached_only=True)
assert {path: file_digest(path) for path in originals} == before_hashes
for name, report in (("before", pre), ("after", post)):
    save_json(args.output / f"{name}.json", report)
    print(name, len(report["review"]), len(report["attention"]),
          len({r["page"] for r in report["review"] + report["attention"]}))
print("matching strips", len(by_line), "applied", len(selected), "preview_seconds", preview_seconds,
      "apply_seconds", apply_seconds)
