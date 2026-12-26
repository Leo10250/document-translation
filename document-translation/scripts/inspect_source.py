"""Retrieve original-resolution evidence and persist visually reviewed source decisions."""

from __future__ import annotations

import argparse
from collections import Counter
from io import BytesIO
import json
import math
from pathlib import Path
from statistics import median
import sys

from PIL import Image, ImageChops, ImageOps

from source_files import digest, file_digest, indexed_pages, pixel_digest, positive_int, read_json, save_atomic, save_json
from source_text import check_evidence, contains, paragraphs, order_identity, reference_issue, refresh, relative_path, save_source, source_document


def checked_source(path):
    document = source_document(path)
    if file_digest(document["source"]["image"]) != document["source"]["image_sha256"]:
        raise ValueError("Source capture changed; rerun source processing before reviewing")
    return document


def matching_lines(document, ids=None, text=None):
    lines = document["lines"]
    selected = set(ids or [])
    for passage in document["passages"]:
        if passage["id"] in selected:
            selected.update(passage["lines"])
    if text:
        # Find all occurrences, including phrases crossing physical OCR line wraps.
        joined, spans = "", []
        for line in lines:
            if line["status"] == "excluded":
                continue
            start = len(joined)
            joined += line["text"]
            spans.append((start, len(joined), line["id"]))
        offset = joined.find(text)
        while offset >= 0:
            selected.update(key for start, end, key in spans if start < offset + len(text) and end > offset)
            offset = joined.find(text, offset + 1)
    unknown = selected.difference(line["id"] for line in lines)
    if unknown:
        raise ValueError(f"Unknown source IDs: {sorted(unknown)}")
    matches = [line for line in lines if line["id"] in selected]
    if not matches:
        raise ValueError("No matching source lines; use a page view or exact recognized substring")
    return matches


def evidence(path, *, ids=None, text=None, output=None, context=0, full_page=False, full_image=False):
    return _crop_evidence(path, checked_source(path), ids=ids, text=text, output=output,
                          context=context, full_page=full_page, full_image=full_image)


def _crop_evidence(path, document, *, ids=None, text=None, output=None, context=0, full_page=False, full_image=False):
    source = document["source"]
    lines = [] if full_page or full_image else matching_lines(document, ids, text)
    if context and lines:
        all_lines = [line for line in document["lines"] if line["status"] != "excluded"]
        positions = [i for i, line in enumerate(all_lines) if line in lines]
        lines = all_lines[max(0, min(positions) - context):max(positions) + context + 1]
    boxes = [line["bbox"] for line in lines if line["bbox"]]
    boxes.extend(ruby["bbox"] for ruby in document["ruby"] if any(line["id"] in ruby["related_lines"] for line in lines))
    if full_image:
        bounds = [0, 0, *source["image_size"]]
    elif full_page:
        bounds = source["crop_box"]
    elif boxes:
        bounds = [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]
        bounds = [max(0, math.floor(bounds[0]) - 12), max(0, math.floor(bounds[1]) - 12),
                  min(source["image_size"][0], math.ceil(bounds[2]) + 12), min(source["image_size"][1], math.ceil(bounds[3]) + 12)]
    else:
        raise ValueError("No usable line coordinates; request --full-page")
    covered = [line["id"] for line in document["lines"] if line["bbox"] and contains(bounds, line["bbox"])]
    directory = output or path.parent / "evidence"
    filename = f"{document['page_id']}-{digest({'source': source['image_sha256'], 'bounds': bounds})[:16]}.png"
    destination = directory / filename
    if destination.resolve() == Path(source["image"]).resolve():
        raise ValueError("Evidence output would overwrite the original capture")
    if full_page and not full_image and destination.is_file():
        # Reuse a logical page only with the current pixels, exact crop and line list.
        # Targeted evidence also carries mutable text and must be regenerated.
        try:
            record = check_evidence(document, destination)
            if (record["bbox"] == bounds and record["lines"] == covered and record["text"] == []
                    and record["image"] == str(destination.resolve())):
                with Image.open(destination) as cached:
                    if cached.mode == "RGB" and pixel_digest(cached) == source["pixel_digest"]:
                        return record
        except (OSError, KeyError, ValueError, TypeError):
            pass
    with Image.open(source["image"]) as image:
        original = ImageOps.exif_transpose(image).convert("RGB")
    buffer = BytesIO()
    original.crop(tuple(bounds)).save(buffer, format="PNG")
    save_atomic(destination, buffer.getvalue())
    record = {"page_id": document["page_id"], "image": str(destination.resolve()),
              "source_sha256": source["image_sha256"], "pixel_digest": source["pixel_digest"],
              "bbox": bounds, "lines": covered, "evidence_sha256": file_digest(destination),
              "text": [{"id": line["id"], "text": line["text"]} for line in lines]}
    save_json(destination.with_suffix(".json"), record)
    return record


# Leave reader chrome at both edges intact, even when it is a solid line.
MARGIN_EDGE = 4


def margin_columns(image):
    """Find exact repeats in white side margins. Keep frame lines and interior gaps."""
    width, height = image.size
    edge, pad = MARGIN_EDGE, 32
    if width <= 2 * (pad + edge) or height <= 2 * edge:
        return 0, 0
    # Compare whole columns, including the toolbar/frame pixels above and below them.
    differences = ImageChops.difference(image.crop((edge, 0, width - edge - 1, height)),
                                        image.crop((edge + 1, 0, width - edge, height)))
    bounds = differences.getbbox()
    if not bounds:
        return 0, 0

    def repeated(x, count):
        if count <= pad or image.crop((x, edge, x + 1, height - edge)).getextrema() != ((255, 255),) * 3:
            return 0
        return count - pad

    left = repeated(edge, bounds[0] + 1)
    right = repeated(width - edge - 1, width - 2 * edge - bounds[2])
    return (left, right) if left + right >= width / 10 else (0, 0)


def save_display(path, image, suffix):
    """Keep viewing aids out of the evidence directory and its sidecar namespace."""
    display = path.parent / "display" / path.with_suffix(suffix).name
    buffer = BytesIO()
    image.save(buffer, format="PNG", compress_level=1)
    data = buffer.getvalue()
    if not display.is_file() or display.read_bytes() != data:
        save_atomic(display, data)
    return str(display)


def zoom_view(record, factor):
    """Magnify a targeted crop without inferring new strokes or altering its coordinates."""
    path = Path(record["image"])
    if file_digest(path) != record["evidence_sha256"]:
        raise ValueError("Crop changed before magnification")
    with Image.open(path) as crop:
        size = crop.width * factor, crop.height * factor
        shown = crop.resize(size, Image.Resampling.NEAREST)
        return save_display(path, shown, f".{factor}x.png")


def margin_view(page):
    """Make a display-only copy. Never pass the derivative as visual evidence."""
    path = Path(page["image"])
    with Image.open(path) as image:
        if image.mode != "RGB" or pixel_digest(image) != page["pixel_digest"]:
            raise ValueError(f'{page["page_id"]}: logical page pixels changed')
        left, right = margin_columns(image)
        if not (left or right):
            return str(path), None
        w, h = image.size
        edge = MARGIN_EDGE
        shown = Image.new("RGB", (w - left - right, h))
        shown.paste(image.crop((0, 0, edge, h)))
        shown.paste(image.crop((edge + left, 0, w - edge - right, h)), (edge, 0))
        shown.paste(image.crop((w - edge, 0, w, h)), (shown.width - edge, 0))
    return save_display(path, shown, ".view.png"), {"original": str(path), "left": left, "right": right}


def wide_column_gaps(document):
    """Return adjacent passage IDs separated by a possible missing vertical column."""
    lines = {line["id"]: line for line in document["lines"]}
    columns = []
    for passage in document["passages"]:
        for key in passage["lines"]:
            line = lines[key]
            if line["type"] == "本文" and line["bbox"]:
                x, y, right, bottom = line["bbox"]
                columns.append((passage["id"], (x + right) / 2, bottom - y > 3 * (right - x)))
    if sum(tall for _, _, tall in columns) < 4:
        return []
    steps = [(a[0], b[0], a[1] - b[1]) for a, b in zip(columns, columns[1:])]
    pitch = median(d for _, _, d in steps)
    # Require a regular right-to-left run before judging an outlier by its spacing.
    regular = sum(abs(d - pitch) <= pitch / 4 for _, _, d in steps)
    if pitch <= 0 or regular < max(4, len(steps) * .6):
        return []
    return [(a, b) for a, b, d in steps if a != b and d >= 1.75 * pitch]


def page_bundle(text, maps, directory, *, labels, review=False, compact_margins=False):
    """Hand one scene to a multimodal caller without putting image bytes into text."""
    pages, gaps = [], []
    for path in maps:
        document = checked_source(path)
        pages.append(_crop_evidence(path, document, full_page=True, output=directory))
        # A selection can start immediately after a gap in the middle of a page.
        for left, right in wide_column_gaps(document):
            if right in labels:
                note = "" if left in labels else f" (after {left}, check the previous batch for a divider)"
                gaps.append(labels[right] + note)
    ids = [page["page_id"] for page in pages]
    if not pages or len(set(ids)) != len(ids):
        raise ValueError("Supply distinct image-backed pages for a bundle")
    name = "review-scene.md" if review else "draft-scene.md"
    guide = Path(__file__).resolve().parents[1] / "references" / name
    if gaps:
        text += "\n@ Check print for missing text, art or a scene break at wide gaps before " + ", ".join(gaps)
    images, margins = [], {}
    for page in pages:
        path, info = margin_view(page) if compact_margins else (page["image"], None)
        images.append(path)
        if info:
            margins[page["page_id"]] = info
    result = {"guide": guide.read_text(encoding="utf-8"), "text": text, "images": images}
    if margins:
        sizes = " ".join(f'{key} {value["left"]}/{value["right"]}' for key, value in margins.items())
        result["text"] += f"\n@ repeated white margin columns removed for display (left/right px) {sizes}"
        result["margins"] = margins
    return json.dumps(result, ensure_ascii=False)


def review_line(path, line_id, *, after=None, decision="included", reason, image, expected_text=None):
    return review_lines(path, [{'id': line_id, 'after': after, 'decision': decision, 'reason': reason,
                               'expected_text': expected_text}], image=image)


def review_lines(path, decisions, *, image, expected_revision=None):
    """One atomic save for a bounded, homogeneous set of individually viewed lines."""
    if not isinstance(decisions, list) or not 1 <= len(decisions) <= 32:
        raise ValueError('Supply 1–32 explicit line decisions')
    ids = [d['id'] for d in decisions]
    if len(set(ids)) != len(ids) or len({d.get('decision', 'included') for d in decisions}) != 1:
        raise ValueError('Use unique IDs and homogeneous dispositions; review mixed cases separately')
    if expected_revision is not None and file_digest(path) != expected_revision:
        raise ValueError("Source map changed after selection")
    document = checked_source(path)
    for decision in decisions:
        store_line_review(document, decision['id'], after=decision.get('after'),
                          decision=decision.get('decision', 'included'), reason=decision['reason'], image=image,
                          root=path.parent, expected_text=decision.get('expected_text'))
    updated = refresh(document)
    if expected_revision is not None and file_digest(path) != expected_revision:
        raise ValueError("Source map changed during review")
    save_source(path, updated)
    return updated


def store_line_review(document, line_id, *, after, decision, reason, image, root, expected_text=None):
    if not reason.strip() or decision not in ("included", "excluded"):
        raise ValueError("A reviewed disposition and reason are required")
    line = next((line for line in document["lines"] if line["id"] == line_id), None)
    if not line:
        raise ValueError("Unknown source line")
    if expected_text is not None and line["text"] != expected_text:
        raise ValueError(f"Current text does not match the expected text for {line_id}; reopen the current source")
    if decision == "excluded" and not line["bbox"]:
        check_evidence(document, image, bounds=document["source"]["crop_box"])
    else:
        check_evidence(document, image, line_id)
    if decision == "included" and (not line["bbox"] or not contains(document["source"]["crop_box"], line["bbox"])):
        raise ValueError("Cannot include a line outside this logical page; resolve source indexing first")
    after = line["text"] if after is None else after
    if decision == "included" and not after.strip():
        raise ValueError("Included source text cannot be empty; explicitly exclude an artifact")
    document["reviews"][line_id] = {
        "pixel_digest": document["source"]["pixel_digest"], "raw_key": document["raw_key"],
        "before": line["raw_text"], "after": after, "bbox": line["bbox"],
        "decision": decision, "reason": reason, "evidence": relative_path(image, root),
        "evidence_sha256": file_digest(image),
    }


def retire_review(path, line_id, *, reason, image):
    document = checked_source(path)
    if any(line["id"] == line_id for line in document["lines"]):
        raise ValueError("The line is still present; review its current occurrence")
    record = check_evidence(document, image, bounds=document["source"]["crop_box"])
    if not reason.strip() or line_id not in document["reviews"]:
        raise ValueError("Select a missing line with a stored review and explain the retirement")
    review = document["reviews"].pop(line_id)
    document.setdefault("retired_reviews", []).append({
        "id": line_id, "decision": review, "reason": reason,
        "raw_key": document["raw_key"], "image_sha256": document["source"]["image_sha256"],
        "evidence": relative_path(image, path.parent), "evidence_sha256": record["evidence_sha256"],
    })
    save_source(path, refresh(document))
    return {"page": document["page_id"], "retired": line_id}


def review_page(path, *, kind, reason, image, supplement=None):
    document = checked_source(path)
    if kind not in ("blank", "illustration", "text") or not reason.strip():
        raise ValueError("Use an explicit page classification and review reason")
    if (kind == "text") != (supplement is not None):
        raise ValueError("A text classification requires a full-page UTF-8 supplement")
    if supplement is not None and not paragraphs(supplement.read_text(encoding="utf-8-sig")):
        raise ValueError("The full-page transcript is empty")
    if document["passages"]:
        raise ValueError("Resolve recognized lines before accepting an empty or manually transcribed page")
    evidence_record = check_evidence(document, image, bounds=document["source"]["crop_box"])
    document["page_review"] = {"kind": kind, "reason": reason, "evidence": relative_path(image, path.parent),
                               "evidence_sha256": evidence_record["evidence_sha256"],
                               "pixel_digest": document["source"]["pixel_digest"], "raw_key": document["raw_key"]}
    if supplement is not None:
        document["page_review"].update(supplement=relative_path(supplement, path.parent),
                                       supplement_sha256=file_digest(supplement))
    updated = refresh(document)
    save_source(path, updated)
    return {"page": document["page_id"], "kind": updated["kind"], "issues": updated["issues"]}


def review_order(path, ids, *, reason, image):
    document = checked_source(path)
    existing = [line['id'] for line in document['lines']]
    if len(ids) != len(existing) or len(set(ids)) != len(ids) or set(ids) != set(existing):
        raise ValueError('Order must be a unique permutation of every raw line ID, including excluded lines')
    if not reason.strip():
        raise ValueError('A visual reading-order review reason is required')
    check_evidence(document, image, bounds=document['source']['crop_box'])
    document['order_review'] = {
        'ids': list(ids), 'raw_identity': order_identity(document),
        'pixel_digest': document['source']['pixel_digest'], 'raw_key': document['raw_key'],
        'reason': reason, 'evidence': relative_path(image, path.parent), 'evidence_sha256': file_digest(image),
    }
    updated = refresh(document)
    save_source(path, updated)
    return updated


def review_figure(path, figure_id, *, bounds=None, reason, image, reject=False):
    from ocr_images import extract_figures

    document = checked_source(path)
    figure = next((figure for figure in document["figures"] if figure["id"] == figure_id), None)
    if figure_id == "new" and bounds:
        figure = {"id": "fig-" + digest({"image": document["source"]["image_sha256"], "bbox": bounds})[:16],
                  "type": "図版", "bbox": bounds, "confidence": None, "status": "candidate",
                  "manual": True, "pixel_digest": document["source"]["pixel_digest"], "composition_review": True}
        if any(existing["id"] == figure["id"] for existing in document["figures"]):
            raise ValueError("This illustration already exists; review its existing ID")
        document["figures"].append(figure)
    if not figure or not reason.strip():
        raise ValueError("A known illustration and review reason are required")
    bounds = bounds or figure["bbox"]
    if not all(math.isfinite(value) for value in bounds):
        raise ValueError("Nonfinite illustration coordinates")
    check_evidence(document, image, bounds=bounds)
    figure.update(accepted_bbox=bounds, status="rejected" if reject else "accepted", review_note=reason)
    if figure.get("manual"):
        figure["pixel_digest"] = document["source"]["pixel_digest"]
    extract_figures(document, path.parent.parent, reviewed_id=figure["id"])
    save_source(path, document)
    return figure


def exclude_block(path, block_id, *, reason, image):
    document = checked_source(path)
    if not reason.strip() or not any(issue.get("block") == block_id and issue["code"] == "invalid_block" for issue in document["base_issues"]):
        raise ValueError("Select a reported invalid block and give a visual review reason")
    check_evidence(document, image, bounds=document["source"]["crop_box"])
    document.setdefault("block_reviews", {})[block_id] = {
        "pixel_digest": document["source"]["pixel_digest"], "raw_key": document["raw_key"],
        "reason": reason, "evidence": relative_path(image, path.parent), "decision": "excluded",
    }
    updated = refresh(document)
    save_source(path, updated)
    return {"block": block_id, "issues": updated["issues"]}


def contact_sheets(index_path, output, *, columns=4):
    """Artwork coverage overview, preserving original spread compositions."""
    from PIL import ImageDraw

    if not 1 <= columns <= 8:
        raise ValueError("Use 1–8 contact-sheet columns")
    pages = indexed_pages(index_path, read_json(index_path))
    grouped = {}
    for page in pages:
        grouped.setdefault(page.image, []).append(page.id)
    items, results = list(grouped.items()), []
    width, height = 320, 240
    for start in range(0, len(items), 24):
        selection = items[start:start + 24]
        sheet = Image.new("RGB", (width * columns, height * math.ceil(len(selection) / columns)), "white")
        draw = ImageDraw.Draw(sheet)
        for index, (path, ids) in enumerate(selection):
            with Image.open(path) as image:
                thumbnail = ImageOps.exif_transpose(image).convert("RGB")
            thumbnail.thumbnail((width - 8, height - 32))
            x, y = (index % columns) * width, (index // columns) * height
            sheet.paste(thumbnail, (x + (width - thumbnail.width) // 2, y + 24))
            draw.text((x + 4, y + 4), ", ".join(ids), fill="black")
        file = output / f"contact-{start // 24 + 1:03}.png"
        if file.resolve() in grouped:
            raise ValueError("Contact sheet would overwrite an original capture")
        buffer = BytesIO()
        sheet.save(buffer, format="PNG")
        save_atomic(file, buffer.getvalue())
        results.append(str(file.resolve()))
    return {"sheets": results, "source_images": len(items), "logical_pages": len(pages)}


def status(path):
    value = read_json(path)
    paths = [path] if "passages" in value else [(path.parent / row["source"]).resolve() for row in value.get("pages", []) if row.get("source")]
    pages = []
    for source in paths:
        try:
            doc = checked_source(source)
            pages.append({"id": doc["page_id"], "coverage": doc["coverage"],
                          "review": [{"id": line["id"], "reason": line["reason"]} for line in doc["lines"] if line["status"] == "review"],
                          "issues": doc["issues"], "stale_reviews": doc["stale_reviews"],
                          "figures": [{key: f[key] for key in ("id", "image", "status", "composition_review")} for f in doc["figures"]]})
        except (OSError, ValueError) as exc:
            pages.append({"source": str(source), "error": str(exc)})
    return {"pages": pages, "processing_failures": [row for row in value.get("pages", []) if row.get("status") in ("failed", "pending", "stale")]}


def status_summary(report):
    """Keep counts and a first locator per problem without repeating clean pages."""
    coverage, figures, issues = Counter(), Counter(), Counter()
    pending = {}

    def record(key, item):
        entry = pending.setdefault(key, {"count": 0, "first": item})
        entry["count"] += 1

    for row in report["processing_failures"]:
        record(row["status"], {key: row[key] for key in ("id", "detail") if key in row})
    for page in report["pages"]:
        if "error" in page:
            record("unavailable", page)
            continue
        coverage.update(page["coverage"])
        for line in page["review"]:
            record("lines", {"page": page["id"], **line})
        for key in page["stale_reviews"]:
            record("stale_reviews", {"page": page["id"], "id": key})
        for issue in page["issues"]:
            issues[issue["code"]] += 1
            if issue.get("blocking"):
                record("blocking_issues", {"page": page["id"], **issue})
        for figure in page["figures"]:
            figures[figure["status"]] += 1
            if figure["status"] not in ("accepted", "rejected"):
                record("figures", {"page": page["id"], **figure})
    return {"maps": len(report["pages"]), "coverage": coverage, "figures": figures,
            "issues": issues, "pending": pending}


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    show = commands.add_parser("show")
    show.add_argument("source", type=Path, help="Source map, or ledger when using --block")
    show.add_argument("--id", nargs="+")
    show.add_argument("--text")
    show.add_argument("--block", help="Numbered batch alias; resolves its source-map references")
    show.add_argument("--full-page", action="store_true")
    show.add_argument("--full-image", action="store_true")
    show.add_argument("--zoom", type=int, choices=(2, 3, 4),
                      help="Also return an enlarged display copy of a targeted selection")
    show.add_argument("--context", type=int, default=0)
    show.add_argument("--output", type=Path)
    pages = commands.add_parser("pages", help="Prepare full-resolution logical pages in supplied reading order")
    pages.add_argument("sources", type=Path, nargs="+")
    pages.add_argument("--output", type=Path, help="Evidence directory, default beside each source map")
    check = commands.add_parser("status")
    check.add_argument("source", type=Path)
    check.add_argument("--summary", action="store_true", help="Show totals and first open items across all maps")
    screening = commands.add_parser("screen", help="Find source regions to verify before translating")
    screening.add_argument("sources", type=Path, nargs="+")
    screening.add_argument("--cache", type=Path, required=True, help="Project-owned screening cache directory")
    screening.add_argument("--check", action="store_true", help="Check cached results and reviews without OCR")
    screening.add_argument("--policy", choices=("legacy", "conservative"), default="legacy")
    screening.add_argument("--watch-name", action="append", default=[],
                           help="Suggest one-character OCR variants of a recurring Japanese name (repeatable)")
    screening.add_argument("--tasks", action="store_true", help="Include a grouped review plan")
    screening.add_argument("--candidates", type=Path, help="Include verified short-column suggestions in tasks")
    screening.add_argument("--frames", type=Path, help="Link physical edge warnings from capture preflight")
    contacts = commands.add_parser("contact-sheets", help="Overview for missed artwork; not transcription evidence")
    contacts.add_argument("source", type=Path, help="Capture index")
    contacts.add_argument("output", type=Path)
    contacts.add_argument("--columns", type=positive_int, default=4)
    correct = commands.add_parser("correct")
    correct.add_argument("source", type=Path)
    correct.add_argument("id")
    correct.add_argument("--text")
    correct.add_argument("--expect-text", help="Require the exact current text from the screening queue")
    correct.add_argument("--decision", choices=("included", "excluded"), default="included")
    correct.add_argument("--reason", required=True)
    correct.add_argument("--evidence", type=Path, required=True)
    figure = commands.add_parser("figure")
    figure.add_argument("source", type=Path)
    figure.add_argument("id")
    figure.add_argument("--bbox", type=float, nargs=4, help="Original-image pixel bounds: left top right bottom")
    figure.add_argument("--reason", required=True)
    figure.add_argument("--evidence", type=Path, required=True)
    figure.add_argument("--reject", action="store_true", help="Mark a reviewed false-positive candidate")
    block = commands.add_parser("exclude-block", help="Record visual rejection of an invalid layout detection")
    block.add_argument("source", type=Path)
    block.add_argument("id")
    block.add_argument("--reason", required=True)
    block.add_argument("--evidence", type=Path, required=True)
    page = commands.add_parser("page", help="Accept a visually verified empty blank/artwork page")
    page.add_argument("source", type=Path)
    page.add_argument("--kind", choices=("blank", "illustration", "text"), required=True)
    page.add_argument("--supplement", type=Path)
    retire = commands.add_parser("retire-review", help="Archive the review of an OCR line that disappeared")
    retire.add_argument("source", type=Path)
    retire.add_argument("id")
    retire.add_argument("--evidence", type=Path, required=True)
    retire.add_argument("--reason", required=True)
    page.add_argument("--reason", required=True)
    page.add_argument("--evidence", type=Path, required=True)
    order = commands.add_parser('order', help='Persist an original-image-verified full reading sequence')
    order.add_argument('source', type=Path)
    order.add_argument('ids', nargs='+')
    order.add_argument('--reason', required=True)
    order.add_argument('--evidence', type=Path, required=True)
    group = commands.add_parser('review-lines', help='Atomic explicit decisions for 1–32 viewed lines')
    group.add_argument('source', type=Path)
    group.add_argument('decisions', type=Path,
                       help='JSON object with a decisions array: id, reason, optional after/decision/expected_text')
    group.add_argument('--evidence', type=Path, required=True)
    task_lines = commands.add_parser("review-task-lines", help="Apply explicit decisions using full-page evidence")
    task_lines.add_argument("source", type=Path)
    task_lines.add_argument("decisions", type=Path, help="JSON with revision and decisions")
    task_lines.add_argument("--evidence", type=Path, required=True)
    titles = commands.add_parser("titles", help="Preview exact running-title matches")
    titles.add_argument("sources", type=Path, nargs="+")
    titles.add_argument("--exemplar", type=Path, required=True)
    titles.add_argument("--id", required=True)
    titles.add_argument("--title-width", type=positive_int, help="Title pixels excluding an optional leading folio")
    titles.add_argument("--output", type=Path, required=True)
    apply_titles = commands.add_parser("exclude-titles", help="Apply explicitly viewed title exclusions")
    apply_titles.add_argument("manifest", type=Path)
    apply_titles.add_argument("selection", type=Path, help="JSON with selected member IDs and reason")
    args = parser.parse_args()
    try:
        if args.command in ("titles", "exclude-titles"):
            from running_titles import apply, preview

            if args.command == "titles":
                result = preview(args.sources, args.exemplar, args.id, args.output, title_width=args.title_width)
            else:
                selection = read_json(args.selection)
                result = apply(read_json(args.manifest), selection["members"], selection["reason"])
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return int(bool(result.get("pending")))
        if args.command == "screen":
            from source_screen import screen

            result = screen(args.sources, args.cache, cached_only=args.check, policy=args.policy,
                            watch_names=args.watch_name)
            if args.tasks:
                from review_tasks import project

                result["grouped"] = project(result, candidates=args.candidates,
                                            frames=json.loads(args.frames.read_text(encoding="utf-8-sig"))
                                            if args.frames else ())
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return int(args.check and not result["summary"]["ready"])
        if args.command == "pages":
            images = []
            for path in args.sources:
                record = evidence(path.resolve(), full_page=True, output=args.output)
                images.append({"page": record["page_id"], "image": record["image"]})
            print(json.dumps(images, ensure_ascii=False))
            return 0
        source = args.source.resolve()
        if args.command == "show":
            if args.context < 0:
                raise ValueError("Context must be nonnegative")
            if args.zoom and (args.full_page or args.full_image):
                raise ValueError("Use --zoom on a targeted --block, --id or --text selection")
            ids = args.id
            if args.block:
                ledger = read_json(source)
                if int(args.block) < 1:
                    raise ValueError("Batch aliases start at 001")
                passage = ledger["passages"][int(args.block) - 1]
                reference = passage["source_ref"]
                if "passage" not in reference:
                    raise ValueError("This legacy text batch has no image source map")
                issue = reference_issue(reference, source.parent)
                if issue and "requires visual review" not in issue:
                    raise ValueError(f"Batch source changed: {issue}; inspect the current map directly")
                ids = [reference["passage"]]
                source = (source.parent / reference["file"]).resolve()
            result = evidence(source, ids=ids, text=args.text, output=args.output, context=args.context,
                              full_page=args.full_page, full_image=args.full_image)
            if args.zoom:
                result["zoom"] = zoom_view(result, args.zoom)
        elif args.command == "correct":
            doc = review_line(source, args.id, after=args.text, decision=args.decision, reason=args.reason,
                              image=args.evidence.resolve(), expected_text=args.expect_text)
            result = {"page": doc["page_id"], "coverage": doc["coverage"], "reviewed": args.id}
        elif args.command == "figure":
            result = review_figure(source, args.id, bounds=args.bbox, reason=args.reason, image=args.evidence.resolve(), reject=args.reject)
        elif args.command == "exclude-block":
            result = exclude_block(source, args.id, reason=args.reason, image=args.evidence.resolve())
        elif args.command == "page":
            result = review_page(source, kind=args.kind, reason=args.reason, image=args.evidence.resolve(),
                                 supplement=args.supplement)
        elif args.command == "retire-review":
            result = retire_review(source, args.id, reason=args.reason, image=args.evidence.resolve())
        elif args.command == 'order':
            doc = review_order(source, args.ids, reason=args.reason, image=args.evidence.resolve())
            result = {'page': doc['page_id'], 'order': [p['id'] for p in doc['passages']]}
        elif args.command == 'review-lines':
            doc = review_lines(source, read_json(args.decisions)['decisions'], image=args.evidence.resolve())
            result = {'page': doc['page_id'], 'coverage': doc['coverage']}
        elif args.command == "review-task-lines":
            from review_tasks import apply_lines

            selection = read_json(args.decisions)
            result = apply_lines(source, selection["decisions"], image=args.evidence.resolve(),
                                 revision=selection["revision"])
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return int(bool(result["pending"]))
        elif args.command == "contact-sheets":
            result = contact_sheets(source, args.output, columns=args.columns)
        else:
            result = status(source)
            if args.summary:
                result = status_summary(result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
        parser.exit(1, f"Source inspection failed: {exc}\n")


if __name__ == "__main__":
    sys.exit(main())
