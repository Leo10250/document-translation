"""Screen body text before translation without changing the OCR."""

from __future__ import annotations

import math
from pathlib import Path
import re
from statistics import median
from unicodedata import east_asian_width

from PIL import Image

from inspect_source import checked_source
from recognition_candidate import (RECIPE as SPLIT_RECIPE, REPETITION_RECIPE, candidate, candidate_filename,
                                   recognizer, split_eligible, verify)
from source_files import digest, identifier, read_json, save_json
from source_text import check_evidence, contains


RECIPE = "vertical-pitch4-repeat5-gap12-run6-split5-v1"
REPETITION = re.compile(r"(.{5,}).{0,12}\1|(.)\2{5,}")
POLICIES = ("legacy", "conservative")
CONSERVATIVE_SPLIT_VERSION = "repeat-exact-quote-aspect20-v2"
CONSERVATIVE_VERSION = "repeat-exact-quote-aspect20-sparse-v3"
NAME_RUN = re.compile(r"[ァ-ヺー\u3400-\u9fff々]{3,}")


def geometry(bounds, box):
    if (not isinstance(box, list) or len(box) != 4
            or any(type(value) not in (int, float) or not math.isfinite(value) for value in box)
            or not contains(bounds, box)):
        return None
    left, top, right, bottom = map(int, box)
    return (right - left, bottom - top) if right > left and bottom > top else None


def normalized(text):
    return "".join(text.split())


def edit_distance(first, second):
    previous = list(range(len(second) + 1))
    for i, left in enumerate(first, 1):
        row = [i]
        for j, right in enumerate(second, 1):
            row.append(min(row[-1] + 1, previous[j] + 1, previous[j - 1] + (left != right)))
        previous = row
    return previous[-1]


def raw_signals(lines, bounds):
    measured = []
    samples = []
    for line in lines:
        size = geometry(bounds, line["bbox"])
        if line["type"] != "本文" or not size or size[1] <= 3 * size[0]:
            continue
        text = normalized(line["raw_text"])
        measured.append((line["id"], text, size[1]))
        if len(text) >= 20:
            samples.append(size[1] / len(text))
    pitch = median(samples) if len(samples) >= 3 else None
    signals = {}
    for key, text, height in measured:
        if pitch is not None and height / pitch - len(text) >= 4:
            signals[key] = "short_column"
        elif REPETITION.search(text):
            signals[key] = "repetition"
    return {"signals": signals, "splits": {}}


def read_cache(path, identity):
    try:
        envelope = read_json(path)
        data = envelope["result"]
        if (isinstance(data, dict) and isinstance(data.get("signals"), dict) and isinstance(data.get("splits"), dict)
                and envelope["identity"] == identity and envelope["result_digest"] == digest(data)):
            return data
    except (OSError, ValueError, KeyError):
        pass
    return None


def verified_line(path, doc, line, *, full_page=False):
    review = doc.get("reviews", {}).get(line["id"])
    if not review or (review.get("pixel_digest"), review.get("raw_key"), review.get("before"),
                      review.get("bbox"), review.get("after"), review.get("decision")) != (
                      doc["source"]["pixel_digest"], doc["raw_key"], line["raw_text"],
                      line["bbox"], line["text"], line["status"]):
        return False
    try:
        evidence = path.parent / review["evidence"]
        record = check_evidence(doc, evidence, line["id"] if line["bbox"] else None,
                                bounds=doc["source"]["crop_box"] if full_page or not line["bbox"] else None)
        return review["evidence_sha256"] == record["evidence_sha256"]
    except (OSError, ValueError, KeyError, TypeError):
        return False


def layout_limits(doc, lines):
    if not lines and doc["kind"] in ("blank", "illustration"):
        return ["non_text_page"]
    bounds = doc["source"]["crop_box"]
    body = [(geometry(bounds, line["bbox"]), len(normalized(line["raw_text"])))
            for line in lines if line["type"] == "本文"]
    reasons = []
    if any(geometry(bounds, line["bbox"]) is None for line in lines):
        reasons.append("missing_geometry")
    if not body or any(size and size[0] >= size[1] and count >= 5 for size, count in body):
        reasons.append("unsupported_body_layout")
    if sum(bool(size and size[1] > 3 * size[0] and count >= 20) for size, count in body) < 3:
        reasons.append("insufficient_pitch_samples")
    return reasons


def short_rows(lines, bounds):
    """Advisory only. Use current Japanese so a repair can retire a hint on a cache hit."""
    rows = []
    for line in lines:
        size = geometry(bounds, line['bbox'])
        text = line['text'].strip()
        if (line['type'] != '本文' or not size or size[0] <= 3 * size[1] or not text
                or sum(east_asian_width(c) in ('F', 'W', 'A') for c in text) < .8 * len(text)):
            continue
        rows.append((line['id'], size[0], size[1], len(text)))
    samples = [(width / count, height) for _, width, height, count in rows if count >= 20]
    if len(samples) < 3:
        return []
    pitch = median(p for p, _ in samples)
    body = median(h for _, h in samples)
    return [key for key, width, height, count in rows
            if abs(height - body) <= body / 4 and width / pitch - count >= 4]


def sparse_column(line, bounds):
    """Catch near-empty vertical readings even without a reliable body pitch."""
    if line['type'] not in ('本文', 'タイトル本文') or len(normalized(line['raw_text'])) > 2:
        return False
    size = geometry(bounds, line['bbox'])
    return bool(size and size[1] >= 5 * size[0])


def name_hints(lines, names):
    """Group one-character variants of selected names in current page order."""
    pieces = []
    ids = []
    for line in lines:
        if line["status"] != "excluded":
            text = normalized(line["text"])
            pieces.append(text)
            ids.extend([line["id"]] * len(text))
    hints = {}
    for match in NAME_RUN.finditer("".join(pieces)):
        reading = match.group()
        if reading in names:
            continue
        close = [name for name in names if len(name) == len(reading)
                 and sum(a != b for a, b in zip(name, reading)) == 1]
        if len(close) == 1:
            hints.setdefault((reading, close[0]), []).extend(ids[match.start():match.end()])
    return [{"reading": reading, "name": name, "lines": list(dict.fromkeys(locations))}
            for (reading, name), locations in hints.items()]


def verified_layout(path, doc, lines):
    if lines:
        return all(verified_line(path, doc, line, full_page=True) for line in lines)
    review = doc.get("page_review", {})
    if doc["kind"] == "text" and review.get("supplement"):
        return not any(issue.get("blocking") for issue in doc["issues"])
    if (doc["kind"] not in ("blank", "illustration") or review.get("kind") != doc["kind"]
            or review.get("raw_key") != doc["raw_key"] or review.get("pixel_digest") != doc["source"]["pixel_digest"]):
        return False
    try:
        evidence = check_evidence(doc, path.parent / review["evidence"], bounds=doc["source"]["crop_box"])
        # Older page decisions recorded the hash in the evidence sidecar only.
        return evidence["evidence_sha256"] == review.get("evidence_sha256", evidence["evidence_sha256"])
    except (OSError, ValueError, KeyError, TypeError):
        return False


def quote_conflicts(lines):
    expected = []
    conflicts = set()
    for line in lines:
        if line["status"] == "excluded":
            continue
        for char in line["text"]:
            if char in "「『":
                expected.append("」" if char == "「" else "』")
            elif char in "」』" and expected and expected.pop() != char:
                conflicts.add(line["id"])
    return conflicts


def verified_split(cache, doc, line, guess):
    try:
        filename = guess["candidate_file"]
        if not re.fullmatch(re.escape(line["id"]) + r"-[0-9a-f]{24}\.json", filename):
            return False
        record = read_json(cache / "candidates" / filename)
        verify(record, doc, record["input"]["runtime"], recipe=REPETITION_RECIPE)
        segments = record["segments"]
        text = normalized(record["candidate"])
        return (candidate_filename(record["input"]) == filename
                and record["input"]["line"] == line["id"]
                and record["result_digest"] == guess["result_digest"]
                and len(segments) == 2 and all(normalized(s["text"]) for s in segments)
                and record["candidate"] == "".join(s["text"] for s in segments) == guess["candidate"]
                and edit_distance(normalized(line["raw_text"]), text) == guess["distance"])
    except (OSError, ValueError, TypeError, KeyError):
        return False


def screen(paths, cache, *, cached_only=False, policy="legacy", watch_names=()):
    if policy not in POLICIES:
        raise ValueError(f"Unknown screening policy: {policy}")
    conservative = policy == "conservative"
    paths = [Path(path).resolve() for path in paths]
    if not paths or len(set(paths)) != len(paths):
        raise ValueError("Supply distinct source maps for the chapter or section")
    cache = Path(cache).resolve()
    report = {"review": [], "attention": [], "full_page_review_reused": [], "summary": {
        "pages": len(paths), "cached_pages": 0, "initial_candidates": 0, "split_results": 0}}
    summary = report["summary"]
    names = set(watch_names)
    if names:
        if not all(NAME_RUN.fullmatch(name) for name in names):
            raise ValueError("Watch names of at least three katakana or kanji characters")
        report["name_hints"] = []
    if conservative:
        report["deferred"] = []
        summary["policy"] = CONSERVATIVE_VERSION
    readable = set()
    retry = None
    unavailable = None
    for path in paths:
        where = {"source": str(path)}
        try:
            doc = checked_source(path)
            where["page"] = identifier(doc["page_id"])
            source = doc["source"]
            bounds = source["crop_box"]
            raw = [{key: line[key] for key in ("id", "raw_text", "type", "bbox")} for line in doc["lines"]
                   if line["detected_status"] != "excluded"]
            parts = [RECIPE, SPLIT_RECIPE, where["page"], doc["raw_key"], bounds, source["pixel_digest"],
                     source["image_sha256"], sorted(raw, key=lambda line: line["id"])]
            if conservative:
                parts.extend([CONSERVATIVE_SPLIT_VERSION, REPETITION_RECIPE])
            identity = digest(parts)
            record_path = cache / "pages" / f"{where['page']}-{identity}.json"
            result = read_cache(record_path, identity)
            changed = result is None
            if result is None:
                if cached_only:
                    report["attention"].append({**where, "reason": "screening_cache_missing_or_stale"})
                    continue
                if source["image_sha256"] not in readable:
                    with Image.open(source["image"]) as image:
                        image.load()
                    readable.add(source["image_sha256"])
                result = raw_signals(raw, bounds)
            else:
                summary["cached_pages"] += 1
        except (OSError, ValueError, KeyError, TypeError) as error:
            report["attention"].append({**where, "reason": "source_unavailable", "detail": str(error)})
            continue

        summary["initial_candidates"] += len(result["signals"])
        active = []
        conflicts = quote_conflicts(doc["lines"]) if conservative else set()
        for line in doc["lines"]:
            key = line["id"]
            if line["status"] == "excluded" and line["detected_status"] == "excluded":
                continue
            reason = result["signals"].get(key)
            # This inexpensive check also runs on earlier compatible split caches.
            if conservative and not reason and sparse_column(line, bounds):
                reason = 'sparse_column'
                summary['initial_candidates'] += 1
            if key in doc.get("reviews", {}):
                if verified_line(path, doc, line):
                    if line["status"] != "excluded":
                        active.append(line)
                    continue
                reason = "stale_line_review"
            active.append(line)
            if line["status"] == "review" and reason != "stale_line_review":
                reason = "structural_line_review"
            entry = {**where, "id": key, "text": line["text"], "reason": reason}
            if reason == "repetition":
                if conservative and key in conflicts:
                    entry["detail"] = "Current reading order has an incompatible closing quotation mark"
                    report["review"].append(entry)
                    continue
                size = geometry(bounds, line["bbox"])
                recipe = REPETITION_RECIPE if conservative else SPLIT_RECIPE
                if size and split_eligible(*size, recipe=recipe):
                    guess = result["splits"].get(key)
                    if guess is not None and conservative and not verified_split(cache, doc, line, guess):
                        guess = None
                    if guess is None and not cached_only and unavailable is None:
                        if retry is None:
                            try:
                                retry = recognizer()
                            except Exception as error:
                                unavailable = str(error)
                        if retry is not None:
                            try:
                                options = {"recipe": recipe} if conservative else {}
                                derived = candidate(path, key, cache / "candidates", *retry, **options)
                                text = normalized(derived["candidate"])
                                if any(not normalized(segment["text"]) for segment in derived["segments"]):
                                    raise ValueError("Split OCR returned an empty segment")
                                guess = {"distance": edit_distance(normalized(line["raw_text"]), text),
                                         "candidate": derived["candidate"], "result_digest": derived["result_digest"]}
                                if conservative:
                                    guess["candidate_file"] = candidate_filename(derived["input"])
                                result["splits"][key] = guess
                                changed = True
                            except Exception as error:
                                entry["detail"] = str(error)
                    if guess is not None:
                        if conservative and guess["distance"] == 0:
                            report["deferred"].append({**entry, "comparison": guess["candidate"],
                                                       "candidate_digest": guess["result_digest"],
                                                       "detail": "Exact split agreement after whitespace normalization"})
                            continue
                        if not conservative and guess["distance"] < 5:
                            continue
                        entry.update({"split_distance": guess["distance"], "candidate": guess["candidate"]})
                    else:
                        entry.setdefault("detail", unavailable or "No usable cached split reading")
            if reason:
                report["review"].append(entry)

        if names:
            report["name_hints"].extend({"page": where["page"], **hint} for hint in name_hints(active, names))
        limits = layout_limits(doc, active)
        if limits:
            if verified_layout(path, doc, active):
                report["full_page_review_reused"].append({**where, "reasons": limits})
            else:
                alert = {**where, "reason": "full_page_review_required", "limits": limits}
                if "unsupported_body_layout" in limits:
                    rows = short_rows(active, bounds)
                    if rows:
                        alert["short_rows"] = rows
                report["attention"].append(alert)
        report["attention"].extend({**where, "reason": issue["code"], "detail": issue["detail"]}
                                   for issue in doc["issues"] if issue.get("blocking"))
        summary["split_results"] += len(result["splits"])
        if changed:
            save_json(record_path, {"identity": identity, "result": result, "result_digest": digest(result)})
    summary["ready"] = not report["review"] and not report["attention"]
    return report


def require_clear(paths, cache, *, policy="legacy"):
    report = screen(paths, cache, cached_only=True, policy=policy)
    if not report["summary"]["ready"]:
        pending = report["attention"] + report["review"]
        first = pending[0]
        location = first.get("id", first.get("page", first["source"]))
        raise ValueError(f"Source screening requires review at {location} ({first['reason']}, "
                         f"{len(pending)} open). Run inspect_source.py screen for details.")
