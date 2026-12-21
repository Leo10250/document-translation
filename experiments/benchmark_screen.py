"""Compare screen implementations on an immutable, local corpus."""
import argparse
import json
import os
from pathlib import Path
import statistics
import sys
from time import perf_counter

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("checkout", type=Path)
parser.add_argument("maps", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--policy")
args = parser.parse_args()
args.output.mkdir(parents=True)
sys.path.insert(0, str(args.checkout.resolve() / "document-translation/scripts"))
if sys.platform == "win32":
    os.environ.setdefault("LOCALAPPDATA", str(Path.home() / "AppData/Local"))
from source_screen import screen

maps = sorted(args.maps.glob("p*.json"))
if not maps:
    parser.error("No source maps")
kwargs = {"policy": args.policy} if args.policy else {}

def run(cached):
    start = perf_counter()
    result = screen(maps, args.output / "cache", cached_only=cached, **kwargs)
    return result, perf_counter() - start

report, cold = run(False)
warm, cached = [], []
for _ in range(3):
    for mode, times in ((False, warm), (True, cached)):
        replay, duration = run(mode)
        for key in ("review", "attention", "deferred"):
            assert replay.get(key) == report.get(key), key
        assert replay["summary"]["cached_pages"] == len(maps)
        times.append(duration)
rows = report["review"] + report["attention"]
summary = dict(report["summary"], rows=len(rows), flagged_pages=len({r["page"] for r in rows}),
               cold=cold, warm=warm, warm_median=statistics.median(warm),
               cached=cached, cached_median=statistics.median(cached))
for name, value in (("summary", summary), ("report", report)):
    (args.output / f"{name}.json").write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(summary, indent=2))
