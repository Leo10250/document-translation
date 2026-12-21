"""Run short-column candidates and comparison arms on local labeled crops."""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
import sys
from time import perf_counter
import unicodedata

from PIL import Image, ImageOps

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("cases", type=Path)
p.add_argument("maps", type=Path)
p.add_argument("output", type=Path)
args = p.parse_args()
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "document-translation/scripts"))
from recognition_candidate import candidate, recognizer, SHORT_RECIPE, split_row
from source_files import file_digest, save_json
from source_screen import edit_distance
from source_text import source_document

args.output.mkdir(parents=True)
read, runtime = recognizer()
with args.cases.open(encoding="utf-8-sig", newline="") as file:
    rows = list(csv.DictReader(file))

def normalize(text):
    return "".join(unicodedata.normalize("NFKC", text).split())

def split(image):
    y = split_row(image)
    return read(image.crop((0, 0, image.width, y))) + read(image.crop((0, y, image.width, image.height)))

totals = defaultdict(lambda: defaultdict(lambda: {"lines": 0, "exact": 0, "edits": 0, "regressions": 0, "seconds": 0}))
results = []
for row in rows:
    key = row["key"]
    path = args.maps / (key.split("-")[0] + ".json")
    identity = file_digest(path)
    doc = source_document(path)
    line = next(line for line in doc["lines"] if line["id"] == key)
    assert line["raw_text"] == row["raw"]
    x, y, right, bottom = map(int, line["bbox"])
    with Image.open(doc["source"]["image"]) as src:
        frame = ImageOps.exif_transpose(src).convert("RGB")
    tight = frame.crop((x,y,right,bottom))
    padded = frame.crop((x-2,y-2,right+2,bottom+2))
    arms = {"raw": lambda: line["raw_text"], "whole2": lambda: read(padded),
            "split": lambda: split(tight), "split2": lambda: split(padded)}
    if row["group"] == "short_column":
        arms["production"] = lambda: candidate(path, key, args.output / "candidates", read, runtime,
                                                recipe=SHORT_RECIPE)["candidate"]
    result = {"key": key, "group": row["group"], "ref": row["ref"], "arms": {}}
    expected = normalize(row["ref"])
    raw_error = edit_distance(normalize(line["raw_text"]), expected)
    for name, arm in arms.items():
        start = perf_counter()
        reading = arm()
        seconds = perf_counter() - start
        edits = edit_distance(normalize(reading), expected)
        result["arms"][name] = dict(reading=reading, edits=edits, seconds=seconds)
        stat = totals[row["group"]][name]
        for field, value in (("lines",1), ("exact",edits == 0), ("edits",edits),
                             ("regressions",edits > raw_error), ("seconds",seconds)):
            stat[field] += value
    assert file_digest(path) == identity
    results.append(result)
save_json(args.output / "comparisons.json", results)
save_json(args.output / "summary.json", totals)
print(json.dumps(totals, indent=2))
