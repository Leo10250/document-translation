"""Project a flat screening report into review tasks without altering clearance."""
from collections import Counter, defaultdict, deque
from pathlib import Path

from inspect_source import checked_source, review_lines
from recognition_candidate import COLUMN_RECIPES, SHORT_RECIPE, verify
from source_files import digest, file_digest, read_json
from source_text import check_evidence


COLUMN_SIGNALS = {"short_column", "sparse_column", "repetition"}


def candidate_index(directory):
    indexed = defaultdict(list)
    for path in sorted(directory.glob("*.json")) if directory else []:
        try:
            record = read_json(path)
            identity = record["input"]
            if identity["recipe"] in COLUMN_RECIPES:
                indexed[(identity["page"], identity["line"])].append(record)
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return indexed


def project(report, *, candidates=None, frames=()):
    groups = defaultdict(list)
    for category in ("review", "attention"):
        for index, finding in enumerate(report[category]):
            path = str(Path(finding["source"]).resolve())
            groups[path].append((category, index, finding))
    tasks = {}
    frame_tasks = {str(Path(frame["image"]).resolve()): dict(frame, linked_pages=[])
                   for frame in frames if frame["suspect"]}
    alternatives = candidate_index(candidates)
    for path, findings in groups.items():
        source_path = Path(path)
        revision = None
        try:
            revision = file_digest(source_path)
            doc = checked_source(source_path)
        except (OSError, ValueError, TypeError, KeyError):
            doc = None
        source = doc["source"] if doc else None
        page = doc["page_id"] if doc else findings[0][2].get("page")
        lines = {line["id"]: line for line in doc["lines"]} if doc else {}
        issues = defaultdict(deque)
        if doc:
            for issue in doc["issues"]:
                if issue.get("blocking"):
                    issues[(issue["code"], issue["detail"])].append(issue)
        occurrences = Counter()
        for category, index, finding in findings:
            line = lines.get(finding.get("id"))
            issue = None
            if category == "attention":
                matching = issues[(finding["reason"], finding.get("detail"))]
                issue = matching.popleft() if matching else None
            column = finding.get("id") if finding["reason"] in COLUMN_SIGNALS else None
            task_key = (path, column)
            if task_key not in tasks:
                row = {"source": path, "revision": revision, "page": page, "line": column,
                       "image": source["image"] if source else None, "findings": [],
                       "image_sha256": source["image_sha256"] if source else None,
                       "logical_bbox": source["crop_box"] if source else None}
                tasks[task_key] = row
                if doc and not column:
                    row["reading_order"] = doc["lines"]
                    row["figures"] = doc["figures"]
                    row["ruby"] = doc["ruby"]
                    boxes = defaultdict(list)
                    for block in doc["layout_blocks"]:
                        if block.get("bbox"):
                            boxes[tuple(block["bbox"])].append(block["id"])
                    row["layout_overlays"] = [{"bbox": list(box), "blocks": ids} for box, ids in boxes.items()]
            identity = (category, finding["reason"], finding.get("id"), issue.get("block") if issue else None)
            occurrences[identity] += 1
            entry = {"finding_id": digest([path, revision, identity, occurrences[identity]])[:24],
                     "category": category, "index": index, "finding": finding}
            if issue:
                entry["issue"] = issue
            if line:
                entry["bbox"] = line["bbox"]
                if column:
                    position = list(lines).index(column)
                    entry["context"] = list(lines.values())[max(0, position-1):position+2]
                for record in alternatives[(page, line["id"])]:
                    try:
                        verify(record, doc, record["input"]["runtime"], recipe=SHORT_RECIPE)
                    except (ValueError, KeyError, TypeError):
                        continue
                    entry["short_column_candidate"] = record
                    break
            tasks[task_key]["findings"].append(entry)
        frame = frame_tasks.get(str(Path(source["image"]).resolve())) if source else None
        if frame and frame["image_sha256"] == source["image_sha256"]:
            frame["linked_pages"].append(page)
    return {"tasks": list(tasks.values()), "frames": list(frame_tasks.values())}


def apply_lines(path, decisions, *, image, revision):
    """Apply explicit homogeneous chunks with one full-page evidence image."""
    if not decisions:
        raise ValueError("Supply explicit line decisions")
    if file_digest(path) != revision:
        raise ValueError("Source map changed; reopen the current task")
    doc = checked_source(path)
    check_evidence(doc, image, bounds=doc["source"]["crop_box"])
    lines = {line["id"]: line for line in doc["lines"]}
    ids = [entry["id"] for entry in decisions]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate line decision")
    groups = defaultdict(list)
    for entry in decisions:
        decision = entry.get("decision", "included")
        line = lines.get(entry["id"])
        if (decision not in ("included", "excluded") or not entry["reason"].strip()
                or not line or entry["expected_text"] != line["text"]):
            raise ValueError(f"Invalid or stale decision for {entry['id']}")
        groups[decision].append(entry)
    completed = []
    for group in groups.values():
        for offset in range(0, len(group), 32):
            batch = group[offset:offset+32]
            try:
                review_lines(path, batch, image=image, expected_revision=revision)
                revision = file_digest(path)
                completed.extend(entry["id"] for entry in batch)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                return {"completed": completed, "pending": [i for i in ids if i not in completed],
                        "revision": revision, "error": str(exc)}
    return {"completed": completed, "pending": [], "revision": revision}
