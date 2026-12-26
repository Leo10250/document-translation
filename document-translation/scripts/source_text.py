"""NDLOCR XML source maps, conservative line coverage, and source revisions.

No inference or image dependency is imported here; checkpoint validation stays light.
"""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import math
import os
import re
from xml.etree import ElementTree as ET

from source_files import digest, file_digest, read_json, save_atomic, save_json


NORMALIZATION_VERSION = 2


def order_identity(document):
    """Bind an order decision to raw lines, independent of the reviewed sequence."""
    return digest(sorted((line['id'], line['raw_text'], line['bbox']) for line in document['lines']))


def rectangle(element):
    values = [float(element.get(key, "nan")) for key in ("X", "Y", "WIDTH", "HEIGHT")]
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Missing or nonfinite XML rectangle")
    x, y, w, h = values
    if w <= 0 or h <= 0:
        raise ValueError("Empty XML rectangle")
    return [x, y, x + w, y + h]


def area(box):
    return max(0, box[2] - box[0]) * max(0, box[3] - box[1])


def intersection(first, second):
    return area([max(first[0], second[0]), max(first[1], second[1]),
                 min(first[2], second[2]), min(first[3], second[3])])


def contains(outer, inner):
    return outer[0] <= inner[0] < inner[2] <= outer[2] and outer[1] <= inner[1] < inner[3] <= outer[3]


def check_evidence(document, image, line_id=None, bounds=None):
    record = read_json(image.with_suffix(".json"))
    source = document["source"]
    if (record["page_id"] != document["page_id"]
            or record["source_sha256"] != source["image_sha256"]
            or record["pixel_digest"] != source["pixel_digest"]
            or record["evidence_sha256"] != file_digest(image)):
        raise ValueError("Evidence does not match this source capture")
    if line_id:
        line = next((line for line in document["lines"] if line["id"] == line_id), None)
        if (line_id not in record["lines"] or not line or not line["bbox"]
                or not contains(record["bbox"], line["bbox"])):
            raise ValueError("Evidence does not contain the current source line")
    if bounds and not contains(record["bbox"], bounds):
        raise ValueError("Evidence does not contain the requested region")
    return record


def raw_outputs(stem):
    """Validate the complete native image-output triplet, including cross-file text."""
    stem = Path(stem)
    paths = {ext: Path(f"{stem}{ext}") for ext in (".txt", ".json", ".xml")}
    text = paths[".txt"].read_text(encoding="utf-8-sig")
    metadata = read_json(paths[".json"])
    try:
        root = ET.fromstring(paths[".xml"].read_bytes())
    except ET.ParseError as exc:
        raise ValueError(f"Invalid native XML: {exc}") from exc
    pages = [root] if root.tag == "PAGE" else root.findall("PAGE")
    if len(pages) != 1:
        raise ValueError("Expected one PAGE in native image OCR XML")
    page = pages[0]
    size = [int(page.get("WIDTH", 0)), int(page.get("HEIGHT", 0))]
    info = metadata.get("imginfo", {})
    if not isinstance(info, dict) or min(size) <= 0 or size != [info.get("img_width"), info.get("img_height")]:
        raise ValueError("JSON/XML image dimensions disagree")
    contents = metadata.get("contents")
    if not isinstance(contents, list) or len(contents) != 1 or not isinstance(contents[0], list):
        raise ValueError("Expected native image JSON contents containing one line array")
    if not all(isinstance(line, dict) and isinstance(line.get("text"), str) for line in contents[0]):
        raise ValueError("Invalid native JSON line record")
    xml_text = [line.get("STRING", "") for line in page.findall(".//LINE")]
    if [line.get("text") for line in contents[0]] != xml_text:
        raise ValueError("JSON/XML recognized lines disagree")
    if text.replace("\r\n", "\n").strip() != "\n".join(xml_text).strip():
        raise ValueError("TXT/XML recognized text disagrees")
    return page, metadata, {ext: file_digest(path) for ext, path in paths.items()}


def parse_source(page_id, identity, xml_page, *, raw_key, input_box, provenance, kind="text"):
    """Coordinates are input pixels plus an integer crop offset, never detector pixels."""
    bounds = identity["crop_box"]
    full = [0, 0, *identity["image_size"]]
    offset = input_box[:2]
    parent = {child: node for node in xml_page.iter() for child in node}
    textblocks = {node: f"tb{n:04}" for n, node in enumerate(xml_page.iter("TEXTBLOCK"), 1)}
    blocks, issues = [], []
    for index, element in enumerate(xml_page.iter("BLOCK"), 1):
        try:
            box = rectangle(element)
            box = [box[i] + offset[i % 2] for i in range(4)]
            if not contains(full, box):
                raise ValueError("Layout block lies outside original image")
            if not intersection(bounds, box):
                continue
            blocks.append({"id": f"b{index:04}", "type": element.get("TYPE", ""),
                           "bbox": box, "confidence": element.get("CONF")})
        except ValueError as exc:
            issues.append({"code": "invalid_block", "block": f"b{index:04}", "detail": str(exc), "blocking": True})
    lines = []
    for index, element in enumerate(xml_page.iter("LINE"), 1):
        line = {"id": f"{page_id}-l{index:04}", "raw_text": element.get("STRING", ""),
                "type": element.get("TYPE", ""), "confidence": element.get("CONF"),
                'confidence_kind': 'detection', 'recognition_confidence': None,
                "order": element.get("ORDER"), "pred_markdown": element.get("PRED_MARKDOWN"),
                "detected_status": "included", "detected_reason": "ordered OCR line"}
        node = parent.get(element)
        while node is not None and node not in textblocks:
            node = parent.get(node)
        line["textblock"] = textblocks.get(node)
        try:
            box = rectangle(element)
            box = [box[i] + offset[i % 2] for i in range(4)]
            line["bbox"] = box
            if not contains(full, box):
                raise ValueError("Text rectangle lies outside original image")
            if not intersection(bounds, box):
                line.update(detected_status="excluded", detected_reason="outside this indexed logical page")
            elif not contains(bounds, box):
                line.update(detected_status="review", detected_reason="cross-page text region")
            elif not line["raw_text"].strip():
                line.update(detected_status="review", detected_reason="empty recognized line")
            elif kind == "blank":
                line.update(detected_status="review", detected_reason="text detected on an indexed blank page")
            elif line["type"] in ("柱", "ノンブル", "ルビ"):
                line.update(detected_status="review", detected_reason="possible header, page number, or ruby")
            else:
                overlaps = [block for block in blocks if intersection(box, block["bbox"]) / area(box) > 0.15]
                if overlaps:
                    line.update(detected_status="review", detected_reason="text overlaps layout block: " + ", ".join(b["type"] for b in overlaps))
        except ValueError as exc:
            line.update(detected_status="review", detected_reason=str(exc), bbox=None)
        lines.append(line)
    # ORDER is authoritative only when all relevant values are finite and distinct.
    try:
        orders = [float(line["order"]) for line in lines]
        if not all(math.isfinite(n) for n in orders) or len(set(orders)) != len(orders):
            raise ValueError()
        lines.sort(key=lambda line: float(line["order"]))
    except (TypeError, ValueError):
        issues.append({"code": "xml_order", "detail": "Retained native XML order; complete numeric ORDER unavailable", "blocking": False})
    active = [line for line in lines if line["bbox"] and line["detected_status"] != "excluded"]
    for n, first in enumerate(active):
        for second in active[n + 1:]:
            overlap = intersection(first["bbox"], second["bbox"]) / min(area(first["bbox"]), area(second["bbox"]))
            if overlap > 0.5:
                for line in (first, second):
                    line.update(detected_status="review", detected_reason="overlapping or duplicate OCR lines")
    ruby, figures = [], []
    for block in blocks:
        if block["type"] == "ルビ":
            box = block["bbox"]
            # Geometric association is a candidate, not a claimed reading/alignment.
            related = []
            for line in active:
                body = line["bbox"]
                vertical = body[3] - body[1] > body[2] - body[0]
                along = (1, 3) if vertical else (0, 2)
                across = (0, 2) if vertical else (1, 3)
                if (min(box[along[1]], body[along[1]]) > max(box[along[0]], body[along[0]])
                        and min(abs(box[across[0]] - body[across[1]]), abs(box[across[1]] - body[across[0]]))
                        < max(box[across[1]] - box[across[0]], body[across[1]] - body[across[0]]) * 3):
                    related.append(line["id"])
            ruby.append({**block, "related_lines": related, "transcribed": False})
        if block["type"] == "図版":
            figure_id = "fig-" + digest({"image": identity["image_sha256"], "bbox": block["bbox"]})[:16]
            touches_edge = identity["crop_box"] != full and any(abs(block["bbox"][i] - bounds[i]) <= 2 for i in (0, 2))
            figures.append({**block, "id": figure_id, "status": "candidate",
                            "composition_review": touches_edge or not contains(bounds, block["bbox"])})
    if not any(line["detected_status"] != "excluded" for line in lines) and kind == "text":
        issues.append({"code": "empty_page", "detail": "No recognized text on expected text page; inspect blank/artwork/missing content", "blocking": True})
    issues.append({"code": "formatting_untrusted", "detail": "Standalone v2 CLI formatting predictions are not relied on; passages retain OCR line boundaries", "blocking": False})
    return refresh({"schema_version": 1, "normalization_version": NORMALIZATION_VERSION,
                    "page_id": page_id, "kind": kind, "source": identity, "raw_key": raw_key,
                    "provenance": provenance, "lines": lines, "layout_blocks": blocks,
                    "ruby": ruby, "figures": figures, "issues": issues, "reviews": {}})


def refresh(document):
    document = deepcopy(document)
    document["base_issues"] = document.get("base_issues", document["issues"])
    document["issues"] = deepcopy(document["base_issues"])
    document["indexed_kind"] = document.get("indexed_kind", document["kind"])
    document["kind"] = document["indexed_kind"]
    review = document.get('order_review')
    if review:
        ids = [line['id'] for line in document['lines']]
        if (review.get('pixel_digest') == document['source']['pixel_digest']
                and review.get('raw_key') == document['raw_key']
                and review.get('raw_identity') == order_identity(document)
                and len(review.get('ids', [])) == len(ids)
                and len(set(review.get('ids', []))) == len(ids)
                and set(review.get('ids', [])) == set(ids)):
            by_id = {line['id']: line for line in document['lines']}
            document['lines'] = [by_id[key] for key in review['ids']]
        else:
            document['issues'].append({'code': 'stale_order_review', 'blocking': True,
                                       'detail': 'Reading-order review needs revalidation against current pixels/raw lines'})
    for block_id, review in document.get("block_reviews", {}).items():
        if review["pixel_digest"] == document["source"]["pixel_digest"] and review["raw_key"] == document["raw_key"]:
            document["issues"] = [issue for issue in document["issues"] if not (issue["code"] == "invalid_block" and issue.get("block") == block_id)]
    passages, stale_reviews = [], []
    for line in document["lines"]:
        line["text"] = line["raw_text"]
        line["status"], line["reason"] = line["detected_status"], line["detected_reason"]
        review = document.get("reviews", {}).get(line["id"])
        if review:
            if (review["pixel_digest"] == document["source"]["pixel_digest"]
                    and review["raw_key"] == document["raw_key"]
                    and review["before"] == line["raw_text"] and review["bbox"] == line["bbox"]):
                line.update(text=review["after"], status=review["decision"], reason=review["reason"])
            else:
                stale_reviews.append(line["id"])
                line.update(status="review", reason="stored correction/review needs revalidation")
        if line["status"] != "excluded":
            revision = digest({"pixels": document["source"]["pixel_digest"], "id": line["id"],
                               "bbox": line["bbox"], "text": line["text"]})
            passages.append({"id": line["id"], "text": line["text"], "lines": [line["id"]],
                             "revision": revision, "status": line["status"]})
    stale_reviews.extend(key for key in document.get("reviews", {}) if key not in {line["id"] for line in document["lines"]})
    document["passages"] = passages
    # Changes to neighboring passage order also require translation review.
    for index, passage in enumerate(passages):
        passage["revision"] = digest({"content": passage["revision"],
                                      "previous": passages[index - 1]["id"] if index else None,
                                      "next": passages[index + 1]["id"] if index + 1 < len(passages) else None})
    document["stale_reviews"] = sorted(set(stale_reviews))
    orphaned = set(document.get("reviews", {})).difference(line["id"] for line in document["lines"])
    if orphaned:
        document["issues"].append({"code": "orphaned_correction", "blocking": True,
                                   "detail": f"Previously reviewed source lines disappeared: {sorted(orphaned)}"})
    page_review = document.get("page_review")
    if page_review:
        if page_review["pixel_digest"] == document["source"]["pixel_digest"] and page_review["raw_key"] == document["raw_key"]:
            document["kind"] = page_review["kind"]
            if not passages and (page_review["kind"] in ("blank", "illustration") or page_review.get("supplement")):
                document["issues"] = [issue for issue in document["issues"] if issue["code"] != "empty_page"]
        else:
            document["issues"].append({"code": "stale_page_review", "blocking": True, "detail": "Page classification needs revalidation"})
    document["coverage"] = {"recognized": len(document["lines"]), **{
        status: sum(line["status"] == status for line in document["lines"])
        for status in ("included", "excluded", "review")}}
    validate_coverage(document)
    return document


def validate_coverage(document):
    lines = document["lines"]
    ids = [line["id"] for line in lines]
    used = [key for passage in document["passages"] for key in passage["lines"]]
    expected = [line["id"] for line in lines if line["status"] != "excluded"]
    if len(set(ids)) != len(ids) or len(set(used)) != len(used) or used != expected:
        raise ValueError("Source-line coverage has an omission, duplicate, or order change")
    if any(line["status"] not in ("included", "excluded", "review") or not line.get("reason") for line in lines):
        raise ValueError("Every source line needs a disposition and reason")


def save_source(path, document, *, previous=None):
    """The JSON map is authoritative. TXT is a disposable agent-facing projection."""
    validate_coverage(document)
    source = document["source"]
    saved = {**document, "source": {**source, "image": relative_path(source["image"], path.parent)}}
    # A prepared review binds the original JSON bytes. Replaying OCR can
    # reconstruct figure fields in a different order without changing a value.
    if previous is None or digest(previous) != digest(saved):
        save_json(path, saved)
    text = "\n\n".join(p["text"] for p in document["passages"])
    projection = path.with_suffix(".txt")
    data = (text + "\n").encode("utf-8")
    if previous is None or not projection.is_file() or projection.read_bytes() != data:
        save_atomic(projection, data)


def source_document(path):
    path = Path(path)
    document = read_json(path)
    if document.get("schema_version") != 1 or "passages" not in document or "source" not in document:
        raise ValueError(f"Expected a source map: {path}")
    validate_coverage(document)
    document["source"]["image"] = str((path.parent / document["source"]["image"]).resolve())
    review = document.get('order_review')
    if review:
        # Resolve paths only at the filesystem boundary, so relocation is supported.
        document = refresh(document)
        try:
            evidence = path.parent / review['evidence']
            if file_digest(evidence) != review['evidence_sha256']:
                raise ValueError('Evidence bytes changed')
        except (OSError, KeyError, ValueError):
            document['issues'].append({'code': 'stale_order_evidence', 'blocking': True,
                                       'detail': 'Reading-order evidence changed or is unavailable'})
    page_review = document.get("page_review", {})
    if page_review.get("supplement"):
        try:
            if document["passages"]:
                raise ValueError("OCR now recognizes passages; reconcile with the transcript")
            transcript = path.parent / page_review["supplement"]
            if file_digest(transcript) != page_review["supplement_sha256"]:
                raise ValueError("Transcript changed")
            record = check_evidence(document, path.parent / page_review["evidence"], bounds=document["source"]["crop_box"])
            if record["evidence_sha256"] != page_review["evidence_sha256"]:
                raise ValueError("Page evidence changed")
        except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
            document["issues"].append({"code": "stale_transcript_review", "blocking": True,
                                       "detail": f"Recheck the full-page transcript: {exc}"})
    for line in document["lines"]:
        decision = document.get("reviews", {}).get(line["id"])
        if not decision or line["id"] in document["stale_reviews"]:
            continue
        try:
            image = path.parent / decision["evidence"]
            record = check_evidence(document, image, line["id"] if line["bbox"] else None,
                                    bounds=None if line["bbox"] else document["source"]["crop_box"])
            if record["evidence_sha256"] != decision["evidence_sha256"]:
                raise ValueError("Saved evidence hash changed")
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            document["stale_reviews"].append(line["id"])
            document["issues"].append({"code": "stale_line_evidence", "blocking": True,
                                       "detail": f"Recheck evidence for {line['id']}"})
    return document


def relative_path(path, root):
    path, root = Path(path).resolve(), Path(root).resolve()
    try:
        return Path(os.path.relpath(path, root)).as_posix()
    except ValueError:  # Different Windows drives cannot have a relative path.
        return path.as_posix()


def paragraphs(text):
    return [part.strip() for part in re.split(r"\n[ \t]*\n+", text.strip()) if part.strip()]


def reference_path(reference, root, cache):
    """Resolve each source spelling once per operation, relative to its own batch."""
    filename = reference["file"]
    key = ("path", root, filename)
    if key not in cache:
        cache[key] = (Path(root) / filename).resolve()
    return cache[key]


def reference_identity(reference, root, resolved_paths=None):
    path = reference_path(reference, root, resolved_paths if resolved_paths is not None else {})
    if "passage" in reference:
        return str(path), reference["passage"]
    return str(path), reference["block"]


def reference_issue(reference, root, cache=None):
    """Return an affected-source reason without changing any accepted translation."""
    cache = cache if cache is not None else {}
    try:
        path = reference_path(reference, root, cache)
        if "passage" in reference:
            key = ("map", path)
            if key not in cache:
                doc = source_document(path)
                image = Path(doc["source"]["image"])
                image_key = ("image", image)
                if image_key not in cache:
                    cache[image_key] = file_digest(image)
                if cache[image_key] != doc["source"]["image_sha256"]:
                    raise ValueError("source capture changed; refresh source processing")
                cache[key] = doc
            doc = cache[key]
            if any(issue.get("blocking") for issue in doc["issues"]):
                return "source page has unresolved structural issues"
            passage = next((p for p in doc["passages"] if p["id"] == reference["passage"]), None)
            if passage is None:
                return "source passage disappeared"
            if passage["status"] != "included":
                return "source passage requires visual review"
            if passage["revision"] != reference["revision"]:
                return "source revision changed; translation review required"
        else:
            key = ("text", path)
            if key not in cache:
                cache[key] = paragraphs(path.read_text(encoding="utf-8-sig"))
            blocks = cache[key]
            index = reference["block"] - 1
            if index < 0 or index >= len(blocks) or digest(blocks[index]) != reference["revision"]:
                return "source revision changed; translation review required"
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return f"source reference unavailable: {exc}"
    return None


def rebase_references(references, old_root, new_root, *, paths=None):
    paths = {} if paths is None else paths
    result = []
    for ref in references:
        name = ref["file"]
        if name not in paths:
            paths[name] = relative_path(Path(old_root) / name, new_root)
        result.append({**ref, "file": paths[name]})
    return result
