"""Batch NDLOCR-Lite v2 over indexed Japanese pages; retain raw evidence and maps."""

from __future__ import annotations

import argparse
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

from source_files import digest, file_digest, indexed_pages, page_image, pixel_box, positive_int, read_json, save_atomic, save_json, verify_capture_hash
from frame_check import CONTACT, measure_edges, near_edge_lines, report_warnings
from source_text import parse_source, raw_outputs, refresh, relative_path, save_source


# Inspect the selected installation without importing models or downloading weights.
RUNTIME_PROBE = r'''
import hashlib, importlib.metadata as m, importlib.util, json
from pathlib import Path
d = m.distribution('ndlocr-lite')
base = Path(d.locate_file(''))
spec = importlib.util.spec_from_file_location('ndl_model_probe', base / 'model_download.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
sources = {name:sha(base/name) for name in ['ocr.py','deim.py','parseq.py','ndl_parser.py','tcy_wrapper.py','config/ndl.yaml','config/NDLmoji.yaml']}
sources.update({str(path.relative_to(base)):sha(path) for path in (base/'reading_order').rglob('*.py')})
models = {}
for option, (name, expected) in module.MODELS.items():
    candidates = [base/'model'/name, module.model_cache_dir()/name]
    found = next((p for p in candidates if p.is_file()), None)
    models[option] = {'name':name, 'sha256':sha(found) if found else expected}
print(json.dumps({'version':d.version,'sources':sources,'models':models}))
'''


def runtime_fingerprint(python):
    result = subprocess.run([python, "-B", "-c", RUNTIME_PROBE], capture_output=True, timeout=30, check=False)
    if result.returncode:
        raise ValueError("NDLOCR-Lite v2 is unavailable in --python environment: " + result.stderr.decode("utf-8", errors="replace")[-1500:])
    runtime = json.loads(result.stdout)
    if not runtime["version"].startswith("2."):
        raise ValueError("Use NDLOCR-Lite v2 (initial tested target: 2.0.0)")
    return runtime


def run_engine(python, inputs, output, *, timeout, enable_tcy):
    command = [python, "-B", "-c", "from cli import main; main()", "--sourcedir", str(inputs),
               "--output", str(output), "--device", "cpu"]
    if enable_tcy:
        command.append("--enable-tcy")
    try:
        result = subprocess.run(command, capture_output=True, timeout=timeout, check=False,
                                env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"})
        return {"returncode": result.returncode,
                "detail": (result.stderr + result.stdout).decode("utf-8", errors="replace")[-2000:]}
    except subprocess.TimeoutExpired:
        return {"returncode": -1, "detail": f"NDLOCR batch timed out after {timeout}s; complete outputs will be recovered"}
    except OSError as exc:
        return {"returncode": -1, "detail": str(exc)}


def cached_raw(output, page_id, key):
    for directory in sorted((output / "raw").glob(f"{page_id}-{key}*")):
        try:
            record = read_json(directory / "provenance.json")
            page, metadata, hashes = raw_outputs(directory / page_id)
            if record["cache_key"] == key and hashes == record["files"]:
                return directory, record, page, metadata
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return None


def retain_raw(output, page_id, key, stem, record):
    page, metadata, hashes = raw_outputs(stem)
    root = output / "raw"
    root.mkdir(parents=True, exist_ok=True)
    destination = root / f"{page_id}-{key}"
    if destination.exists():
        destination = root / f"{page_id}-{key}-{uuid4().hex[:8]}"
    with TemporaryDirectory(prefix=".raw-", dir=root) as temporary:
        staged = Path(temporary) / "result"
        staged.mkdir()
        for ext in hashes:
            save_atomic(staged / f"{page_id}{ext}", Path(f"{stem}{ext}").read_bytes())
        record = {**record, "cache_key": key, "files": hashes}
        save_json(staged / "provenance.json", record)
        # Windows can briefly deny a directory rename after its files close.
        # Retry only this atomic move, never inference or an existing destination.
        for delay in (0.05, 0.15, 0.4, None):
            try:
                staged.replace(destination)
                break
            except PermissionError as exc:
                if delay is None or getattr(exc, "winerror", None) not in (5, 32) or destination.exists():
                    raise
                time.sleep(delay)
    return destination, record, page, metadata


def import_stem(directory, page, identity, ambiguous_stems=()):
    """Exact page/image stems only. Ambiguous spread regions stay reviewable."""
    for stem in dict.fromkeys([directory / page.id, directory / page.image.stem]):
        if not any(Path(f"{stem}{ext}").exists() for ext in (".xml", ".json", ".txt")):
            continue
        if stem.name.casefold() in ambiguous_stems:
            raise ValueError(f"Ambiguous native OCR stem {stem.name!r}; use unique image stems and logical page IDs")
        xml_page, metadata, hashes = raw_outputs(stem)
        if identity.get("exif_orientation", 1) != 1:
            raise ValueError("Imported image orientation is ambiguous; run OCR on indexed EXIF-oriented inputs")
        size = [int(xml_page.get("WIDTH")), int(xml_page.get("HEIGHT"))]
        bounds = identity["crop_box"]
        if size == identity["image_size"]:
            input_box = [0, 0, *size]
        elif size == [bounds[2] - bounds[0], bounds[3] - bounds[1]] and stem.name == page.id:
            input_box = bounds
        else:
            raise ValueError(f"Imported OCR dimensions cannot be mapped safely: {stem}")
        names = {metadata["imginfo"].get("img_name"), xml_page.get("IMAGENAME")}
        if any(name and Path(name).stem not in (page.id, page.image.stem) for name in names):
            raise ValueError(f"Imported OCR image identity disagrees: {stem}")
        return stem, input_box, hashes
    raise ValueError(f"No complete imported OCR found for {page.id}")


def extract_figures(document, output, previous=None, *, reviewed_id=None):
    if not document["figures"]:
        return
    from PIL import Image, ImageOps
    from hashlib import sha256

    accepted = {figure["id"]: figure for figure in (previous or {}).get("figures", [])}
    with Image.open(document["source"]["image"]) as image:
        original = ImageOps.exif_transpose(image).convert("RGB")
    for figure in document["figures"]:
        if reviewed_id is not None and figure["id"] != reviewed_id:
            continue
        prior = accepted.get(figure["id"])
        if prior:
            for key in ("accepted_bbox", "status", "review_note", "review_pixels", "image", "image_sha256"):
                if key in prior:
                    figure[key] = prior[key]
        bounds = figure.get("accepted_bbox", figure["bbox"])
        region = tuple(int(round(value)) for value in bounds)
        if not (0 <= region[0] < region[2] <= original.width and 0 <= region[1] < region[3] <= original.height):
            if prior and prior.get("status") in ("accepted", "rejected", "review_required"):
                figure["status"] = "review_required"
                continue
            raise ValueError("Illustration crop is outside original image")
        pixels = original.crop(region)
        binding = digest({"bounds": region, "size": original.size, "rgb": sha256(pixels.tobytes()).hexdigest()})
        if figure["id"] == reviewed_id:
            figure["review_pixels"] = binding
        elif figure["status"] in ("accepted", "rejected"):
            unchanged = figure.get("review_pixels") == binding
            if "review_pixels" not in figure and previous is not None:
                unchanged = previous["source"]["image_sha256"] == document["source"]["image_sha256"]
            asset = output / "source" / figure["image"] if figure.get("image") else None
            if (not unchanged or (figure["status"] == "accepted"
                    and (not asset or not asset.is_file() or file_digest(asset) != figure.get("image_sha256")))):
                figure["status"] = "review_required"
                continue
            # The published path and bytes are immutable on normalization.
            continue
        elif figure["status"] == "review_required":
            continue
        buffer = BytesIO()
        pixels.save(buffer, format="PNG")
        data = buffer.getvalue()
        asset_hash = sha256(data).hexdigest()
        prefix = "reviewed-" if reviewed_id else ""
        file = output / "illustrations" / f"{prefix}{figure['id']}-{asset_hash[:20]}.png"
        if file.exists() and file.read_bytes() != data and figure["id"] == reviewed_id:
            # Explicit review can publish a replacement without touching damaged evidence.
            file = file.with_name(f"{file.stem}-{uuid4().hex[:8]}.png")
        if not file.exists() or file.read_bytes() != data:
            save_atomic(file, data)
        with Image.open(file) as decoded:
            decoded.load()
            if decoded.size != pixels.size:
                raise ValueError("Extracted illustration geometry differs")
        figure["image"] = relative_path(file, output / "source")
        figure["image_sha256"] = asset_hash


def batch(index_path, output, python=sys.executable, *, batch_size=16, timeout=600,
          only=None, import_dir=None, enable_tcy=False):
    index_path, output = index_path.resolve(), output.resolve()
    if index_path == output / "ocr-results.json":
        raise ValueError("OCR results would overwrite the source index")
    pages = indexed_pages(index_path, read_json(index_path))
    if not pages:
        raise ValueError("The capture index has no pages")
    if output in index_path.parents or any(output in page.image.parents for page in pages):
        raise ValueError("Keep original captures and the source index outside the managed OCR output directory")
    if only and set(only).difference(page.id for page in pages):
        raise ValueError("Unknown --only page ID")
    if import_dir:
        import_dir = import_dir.resolve()
        if import_dir == output or output in import_dir.parents:
            raise ValueError("Keep imported native results outside the managed output directory")
    runtime = runtime_fingerprint(python) if not import_dir else {"version": "unknown", "engine": "imported NDLOCR-Lite"}
    configuration = {"runtime": runtime, "device": "cpu", "enable_tcy": enable_tcy, "adapter": 1}
    output.mkdir(parents=True, exist_ok=True)
    rows = {}
    report = output / "ocr-results.json"
    if report.exists():
        rows = {row["id"]: row for row in read_json(report).get("pages", [])}

    def checkpoint():
        ordered = [rows.get(page.id, {"id": page.id, "status": "pending"}) for page in pages]
        save_json(report, {"schema_version": 2, "source_index": relative_path(index_path, output),
                           "pages": ordered, "coverage": {
                               "indexed": len(pages), "processed": sum(row.get("ocr_processed", False) for row in ordered),
                               "failed": sum(row["status"] == "failed" for row in ordered)}})
        return ordered

    def finish(task, raw, status):
        page, identity, key = task["page"], task["identity"], task["key"]
        if status == "recognized" and file_digest(page.image) != identity["image_sha256"]:
            raise ValueError("Source changed during OCR. Restore or explicitly re-index the source.")
        directory, record, xml_page, _ = raw
        source_path = output / "source" / f"{page.id}.json"
        previous = read_json(source_path) if source_path.exists() else {}
        doc = parse_source(page.id, identity, xml_page, raw_key=key, input_box=record["input_box"],
                           provenance=record["provenance"], kind=page.kind)
        doc["raw"] = relative_path(directory / page.id, source_path.parent)
        doc["reviews"] = previous.get("reviews", {})
        if "retired_reviews" in previous:
            doc["retired_reviews"] = previous["retired_reviews"]
        doc["block_reviews"] = previous.get("block_reviews", {})
        if 'order_review' in previous:
            doc['order_review'] = previous['order_review']
        current_ids = {f["id"] for f in doc["figures"]}
        for figure in previous.get("figures", []):
            if figure["id"] in current_ids or not (figure.get("manual") or figure["status"] in ("accepted", "review_required", "rejected")):
                continue
            matches = [f for f in doc["figures"] if f["bbox"] == figure["bbox"] and f["status"] == "candidate"]
            if matches and not figure.get("manual"):
                matches[0]["id"] = figure["id"]
            else:
                doc["figures"].append({**figure})
        if "page_review" in previous:
            doc["page_review"] = previous["page_review"]
        doc = refresh(doc)
        extract_figures(doc, output, previous)
        save_source(source_path, doc, previous=previous)
        rows[page.id] = {"id": page.id, "status": status, "ocr_processed": True,
                         "source": relative_path(source_path, output), "path": relative_path(source_path.with_suffix('.txt'), output),
                         "cache_key": key, "coverage": doc["coverage"], "visually_verified": False,
                         "issues": doc["issues"], "review_lines": [line["id"] for line in doc["lines"] if line["status"] == "review"],
                         "illustrations": len(doc["figures"]), "stale_reviews": doc["stale_reviews"]}
        near = near_edge_lines(doc["lines"], identity["image_size"][0])
        if len(near) >= 2:
            rows[page.id]["physical_edge_lines"] = near

    pending = []
    stem_images = {}
    frame_pages = {}
    frame_cache = {}
    seen_frames = set()
    for page in pages:
        frame_pages.setdefault(page.image, []).append(page.id)
        for stem in {page.image.stem.casefold(), page.id.casefold()}:
            stem_images.setdefault(stem, set()).add(page.image)
    ambiguous_stems = {stem for stem, images in stem_images.items() if len(images) > 1}
    for page in pages:
        prior = rows.get(page.id, {})
        if only and page.id not in only:
            if prior.get("source"):
                try:
                    source = read_json(output / prior["source"])["source"]
                    if (page.capture_blocker
                            or verify_capture_hash(page, file_digest(page.image)) != source["image_sha256"]
                            or list(pixel_box(tuple(source["image_size"]), page.region)) != source["crop_box"]):
                        rows[page.id] = {**prior, "status": "stale", "ocr_processed": False, "detail": "Source inventory/image changed; refresh this page"}
                except (OSError, ValueError, KeyError):
                    rows[page.id] = {**prior, "status": "stale", "ocr_processed": False, "detail": "Prior source evidence unavailable"}
            continue
        try:
            def inspect_frame(frame, sha):
                key = (page.image, sha)
                if key in seen_frames:
                    return
                seen_frames.add(key)
                edges = measure_edges(frame)
                report_warnings([{"image": page.image, "pages": frame_pages[page.image],
                                  "suspect": [side for side in ("left", "right") if edges[side] >= CONTACT]}])

            image, identity = page_image(page, inspect_frame=inspect_frame, frame_cache=frame_cache)
            image.close()
            imported = import_stem(import_dir, page, identity, ambiguous_stems) if import_dir else None
            key = digest({"pixels": identity["pixel_digest"], "configuration": configuration if not imported else {"import_files": imported[2]},
                          "input_box": imported[1] if imported else identity["crop_box"]})
            task = {"page": page, "identity": identity, "key": key}
            raw = cached_raw(output, page.id, key)
            if raw:
                finish(task, raw, "cached")
            elif imported:
                stem, input_box, _ = imported
                record = {"input_box": input_box, "provenance": {"kind": "imported", "configuration": "unknown",
                          "limitation": "Filename/dimensions matched; original inference input/configuration not independently proven"}}
                finish(task, retain_raw(output, page.id, key, stem, record), "imported")
            else:
                pending.append(task)
                rows[page.id] = {"id": page.id, "status": "pending", "cache_key": key}
        except (OSError, ValueError, KeyError, TypeError) as exc:
            rows[page.id] = {"id": page.id, "status": "failed", "detail": str(exc)}
        # Keep per-page checkpoints for all changes. A warm replay otherwise
        # rewrites the same volume-sized report once per cached page.
        if rows[page.id] != prior:
            checkpoint()
    for start in range(0, len(pending), batch_size):
        tasks = pending[start:start + batch_size]
        with TemporaryDirectory(prefix=".ndl-", dir=output) as temporary:
            work = Path(temporary)
            inputs, results = work / "inputs", work / "results"
            inputs.mkdir()
            staged = []
            for task in tasks:
                try:
                    image, identity = page_image(task["page"], frame_cache=frame_cache)
                    with image:
                        if identity != task["identity"]:
                            raise ValueError("Source changed before OCR staging")
                        image.save(inputs / f"{task['page'].id}.png")
                    staged.append(task)
                except (OSError, ValueError) as exc:
                    rows[task["page"].id] = {"id": task["page"].id, "status": "failed", "detail": str(exc)}
            frame_cache.clear()
            started = time.monotonic()
            execution = run_engine(python, inputs, results, timeout=timeout, enable_tcy=enable_tcy) if staged else {}
            for task in staged:
                page = task["page"]
                try:
                    xml_page, _, _ = raw_outputs(results / page.id)
                    bounds = task["identity"]["crop_box"]
                    if [int(xml_page.get("WIDTH")), int(xml_page.get("HEIGHT"))] != [bounds[2] - bounds[0], bounds[3] - bounds[1]]:
                        raise ValueError("OCR output dimensions differ from staged page")
                    record = {"input_box": bounds, "provenance": {"kind": "local", "configuration": configuration,
                              "formatting_predictions": "untrusted standalone CLI path"}}
                    finish(task, retain_raw(output, page.id, task["key"], results / page.id, record), "recognized")
                    rows[page.id]["batch_seconds"] = round(time.monotonic() - started, 3)
                except (OSError, ValueError, KeyError, TypeError) as exc:
                    rows[page.id] = {"id": page.id, "status": "failed", "detail": f"{exc}; {execution.get('detail', '')}"}
                checkpoint()
    return checkpoint()


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--python", default=sys.executable, help="Python environment containing ndlocr-lite v2")
    parser.add_argument("--batch-size", type=positive_int, default=16)
    parser.add_argument("--timeout", type=positive_int, default=600, help="Seconds per bounded batch")
    parser.add_argument("--only", nargs="+")
    parser.add_argument("--import-dir", type=Path, help="Native TXT/JSON/XML named by page ID or original image stem")
    parser.add_argument("--enable-tcy", action="store_true")
    args = parser.parse_args()
    try:
        rows = batch(args.index, args.output, args.python, batch_size=args.batch_size, timeout=args.timeout,
                     only=args.only, import_dir=args.import_dir, enable_tcy=args.enable_tcy)
        for row in rows:
            print(f"{row['id']}: {row['status']}; coverage={row.get('coverage', {})}; review={row.get('review_lines', [])}; figures={row.get('illustrations', 0)}")
            if row.get("detail"):
                print(row["detail"])
        return int(any(row["status"] in ("failed", "pending", "stale") for row in rows if not args.only or row["id"] in args.only))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"OCR failed: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
