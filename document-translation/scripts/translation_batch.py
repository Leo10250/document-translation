"""Prepare numbered prose and stage a coverage-checked translation batch."""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys

from editorial import hint_lines, profile_hints
from source_files import digest, identifier, positive_int, read_json, save_json
from source_text import paragraphs, reference_identity, reference_issue, rebase_references, relative_path, source_document


HEADER = re.compile(r"\[([0-9]+)(?:-([0-9]+))?\]")
TERMINAL = ".?!…。！？｣」』】]"


def alias(number):
    return f"{number:03}"


def prepare(files, *, root, unit, first_block=1, last_block=None, screen_cache=None, screen_policy="legacy"):
    unit = identifier(unit)
    inputs = [file.resolve() for file in files]
    if not inputs or len(set(inputs)) != len(inputs):
        raise ValueError("Supply distinct source files in reading order")
    passages = []
    maps = []
    source_cache = {}
    seen_refs = {}
    for index, path in enumerate(inputs):
        map_path = path if path.suffix.lower() == ".json" else path.with_suffix(".json")
        document = None
        if map_path.exists():
            candidate = read_json(map_path)
            if "passages" in candidate and "source" in candidate:
                document = source_document(map_path)
                maps.append(map_path)
            elif path.suffix.lower() == ".json":
                raise ValueError("Supply normalized source maps, not raw OCR JSON")
            elif "contents" in candidate and "imginfo" in candidate:
                raise ValueError("Normalize native OCR before preparing translation; supply its source map")
        blocks = [p["text"] for p in document["passages"]] if document else paragraphs(path.read_text(encoding="utf-8-sig"))
        start = first_block if index == 0 else 1
        stop = last_block if index == len(inputs) - 1 and last_block is not None else len(blocks)
        if not 1 <= start <= stop <= len(blocks):
            raise ValueError(f"Source block range {start}-{stop} is invalid in {path.name}")
        location = Path(relative_path(path, root))
        if document:
            map_location = relative_path(map_path, root)
        for number in range(start, stop + 1):
            if document:
                source = document["passages"][number - 1]
                reference = {"file": map_location, "passage": source["id"], "revision": source["revision"]}
            else:
                reference = {"file": location.as_posix(), "block": number, "revision": digest(blocks[number - 1])}
            check_unique_reference(reference, root, seen_refs, source_cache, f"{path.name} block {number}")
            issue = reference_issue(reference, root, source_cache)
            if issue:
                raise ValueError(f"{path.name} block {number}: {issue}")
            passages.append({
                "file": location.as_posix(),
                "block": number,
                "text": blocks[number - 1],
                "source_ref": reference,
            })
    next_anchor = {'after_file': location.as_posix(), 'after_block': stop, 'requires_next_file': True}
    if stop < len(blocks):
        next_anchor = {'file': location.as_posix(), 'block': stop + 1, 'text': blocks[stop]}
        if document:
            source = document['passages'][stop]
            next_anchor['source_ref'] = {'file': relative_path(map_path, root), 'passage': source['id'], 'revision': source['revision']}
    if maps and screen_policy != "legacy" and screen_cache is None:
        raise ValueError("Supply --screen-cache to enforce the selected screening policy on source maps")
    if screen_cache is not None and maps:
        from source_screen import require_clear

        require_clear(dict.fromkeys(maps), screen_cache, policy=screen_policy)
    return {"schema_version": 1, "unit": unit, "passages": passages, 'next_anchor': next_anchor}


def check_unique_reference(reference, root, seen, resolved_paths, location):
    key = reference_identity(reference, root, resolved_paths)
    if key in seen:
        raise ValueError(f"Duplicate source reference at {location}; already supplied at {seen[key]}")
    seen[key] = location


def boundary_warnings(ledger):
    pairs = {'「': '」', '『': '』', '（': '）', '【': '】', '《': '》'}
    stack = []
    for passage in ledger['passages']:
        for char in passage['text']:
            if char in pairs:
                stack.append(pairs[char])
            elif stack and char == stack[-1]:
                stack.pop()
    warnings = []
    tail = ledger['passages'][-1]['text']
    if stack:
        warnings.append({'code': 'open_quotation', 'detail': 'Selected scope ends inside a quotation/bracket', 'expected': ''.join(stack[::-1])})
    if tail[-1] not in TERMINAL:
        warnings.append({'code': 'possible_continuation', 'detail': 'Selected scope may continue past this boundary'})
    return [{**w, 'tail': tail, 'next_anchor': ledger.get('next_anchor')} for w in warnings]


def target_warnings(targets):
    return [{'code': 'dialogue_single_newline', 'paragraph': index + 1,
             'detail': 'Consecutive dialogue uses a single newline; HTML collapses it. Use blank lines for separate paragraphs.'}
            for index, text in enumerate(targets) if re.search(r'[」』”"]\n[ \t]*[「『“"]', text)]


def batch_marker(ledger):
    return f"!batch {digest(ledger)[:16]}"


def preview(ledger, *, compact=False, profile=None):
    passages = ledger["passages"]
    lines = [batch_marker(ledger)]
    if profile:
        hints = profile_hints(profile, (p["text"] for p in passages))
        lines.extend(f"@ {line}" for line in hint_lines(hints))
    for number, passage in enumerate(passages, 1):
        if compact:
            if number == 1 or passage['file'] != passages[number - 2]['file']:
                lines.append(f'\n@ {passage["file"]} from block {passage["block"]}')
            lines.append(f'[{alias(number)}] {passage["text"]}')
        else:
            location = f'{passage["file"]}, block {passage["block"]}'
            lines.extend(["", f"[{alias(number)}] {location}", passage["text"]])
        if (number < len(passages) and passage["file"] != passages[number]["file"]
                and passage["text"][-1] not in TERMINAL):
            lines.append("(Check whether this continues into the next source file.)")
    for warning in boundary_warnings(ledger):
        anchor = {k: v for k, v in (warning['next_anchor'] or {}).items() if k not in ('text', 'source_ref')}
        lines.extend(['', f"(Review boundary: {warning['detail']}; next anchor: {anchor})"])
    return "\n".join(lines)


def response_groups(response, marker):
    lines = response.strip().splitlines()
    if not lines or lines[0].strip() != marker:
        raise ValueError("Translation must start with the matching !batch line")
    current = None
    body = []
    for line in lines[1:]:
        match = HEADER.fullmatch(line.strip())
        if match:
            if current is not None:
                yield current, "\n".join(body).strip()
            current = match[1], match[2] or match[1]
            body = []
        elif current is not None:
            body.append(line)
        elif line.strip():
            raise ValueError("Expected a numbered heading before the translation text")
    if current is not None:
        yield current, "\n".join(body).strip()


def checked_batch(ledger, response, *, root=None):
    if type(ledger.get("schema_version")) is not int or ledger["schema_version"] != 1:
        raise ValueError("Expected a version 1 source ledger")
    unit = identifier(ledger.get("unit"))
    passages = ledger.get("passages")
    if not isinstance(passages, list) or not passages:
        raise ValueError("The source ledger is empty")
    for passage in passages:
        if (not isinstance(passage, dict)
                or not isinstance(passage.get("file"), str) or not passage["file"]
                or type(passage.get("block")) is not int or passage["block"] < 1
                or not isinstance(passage.get("text"), str) or not passage["text"].strip()):
            raise ValueError("Invalid source passage in ledger")
    locations = [(passage["file"], passage["block"]) for passage in passages]
    if len(set(locations)) != len(locations):
        raise ValueError("Duplicate source locations in ledger")
    cache = {}
    seen_refs = {}
    for passage in passages:
        if "source_ref" in passage:
            if root is None:
                raise ValueError("Pass the ledger directory as root to validate current source revisions")
            location = f"{passage['file']} block {passage['block']}"
            check_unique_reference(passage["source_ref"], root, seen_refs, cache, location)
            issue = reference_issue(passage["source_ref"], root, cache)
            if issue:
                raise ValueError(f"Stale pending batch at {passage['file']} block {passage['block']}: {issue}")
    positions = {alias(i): i for i in range(1, len(passages) + 1)}
    marker = batch_marker(ledger)
    expected = 1
    blocks = []
    groups = []
    for (first, last), body in response_groups(response, marker):
        if first not in positions or last not in positions or positions[first] > positions[last]:
            raise ValueError(f"Invalid source ID or range: [{first}-{last}]")
        start, stop = positions[first], positions[last]
        if start < expected:
            raise ValueError(f"Duplicate or out-of-order source ID {first}; expected {alias(expected)}")
        if start > expected:
            raise ValueError(f"Missing or out-of-order source ID {alias(expected)}; found {first}")
        group = {"first": first, "last": last}
        references = [passage["source_ref"] for passage in passages[start - 1:stop] if "source_ref" in passage]
        # A printed gap belongs before the next paragraph. It has no source ID.
        if body.startswith("!break"):
            line, _, body = body.partition("\n")
            body = body.strip()
            if line.strip() != "!break" or not body or body.startswith("!skip"):
                raise ValueError(f"Put !break alone before the translated text for {first}")
            blocks.append({"break": True})
        if any(line.strip() == "!break" for line in body.splitlines()):
            raise ValueError(f"Put !break directly below a numbered heading for {first}")
        if body.startswith("!skip"):
            reason = body.removeprefix("!skip").strip()
            if not body.startswith("!skip ") or not reason or "\n" in body:
                raise ValueError(f"Give a one-line reason for skipping {first}")
            group["skip"] = reason
            if references:
                group["source_refs"] = references
        else:
            target = paragraphs(body)
            if not target:
                raise ValueError(f"Empty translation for {first}")
            block = {
                "source": [passage["text"] for passage in passages[start - 1:stop]],
                "target": target,
            }
            if references:
                block["source_refs"] = references
            blocks.append(block)
        groups.append(group)
        expected = stop + 1
    if expected <= len(passages):
        raise ValueError(f"Missing source ID {alias(expected)}")
    if not blocks:
        raise ValueError("The staged text unit must include at least one translated passage")
    return {
        "units": [{"id": unit, "blocks": blocks}],
        'review_warnings': [{'block': index, **warning} for index, block in enumerate(blocks, 1) if 'target' in block
                            for warning in target_warnings(block['target'])],
        "coverage": {
            "batch": marker.split()[1],
            "locations": [
                {"id": alias(i), "file": location[0], "block": location[1],
                 **({"source_ref": passages[i - 1]["source_ref"]} if "source_ref" in passages[i - 1] else {})}
                for i, location in enumerate(locations, 1)
            ],
            "groups": groups,
        },
    }


def rebase_batch(batch, old_root, new_root):
    paths = {}
    for unit in batch["units"]:
        for block in unit["blocks"]:
            if "source_refs" in block:
                block["source_refs"] = rebase_references(block["source_refs"], old_root, new_root, paths=paths)
    for group in batch["coverage"]["groups"]:
        if "source_refs" in group:
            group["source_refs"] = rebase_references(group["source_refs"], old_root, new_root, paths=paths)
    for location in batch["coverage"]["locations"]:
        if "source_ref" in location:
            location["source_ref"] = rebase_references([location["source_ref"]], old_root, new_root, paths=paths)[0]
    return batch


def save_once(path, value):
    if path.exists():
        if read_json(path) != value:
            raise ValueError(f"Existing file differs; choose a new path: {path}")
        return
    save_json(path, value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare", help="Freeze ordered source passages and show their short IDs")
    prep.add_argument("ledger", type=Path)
    prep.add_argument("--unit", required=True, help="Stable text unit ID from the project inventory")
    prep.add_argument("--first-block", type=positive_int, default=1)
    prep.add_argument("--last-block", type=positive_int)
    prep.add_argument("--compact", action="store_true", help="Show the locator once per source file")
    prep.add_argument("--editorial-profile", type=Path, help="Show the register note and matching glossary terms")
    prep.add_argument("--screen-cache", type=Path, help="Require cleared screening for image-backed source maps")
    prep.add_argument("--screen-policy", choices=("legacy", "conservative"), default="legacy")
    prep.add_argument("files", nargs="+", type=Path, help="UTF-8 text files in their verified reading order")
    commit = commands.add_parser("commit", help="Check source coverage and stage a portable batch")
    commit.add_argument("ledger", type=Path)
    commit.add_argument("translation", type=Path)
    commit.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        ledger_path = args.ledger.resolve()
        if args.command == "prepare":
            if ledger_path in {file.resolve() for file in args.files}:
                raise ValueError("The ledger path is also a source file")
            profile = read_json(args.editorial_profile) if args.editorial_profile else None
            ledger = prepare(args.files, root=ledger_path.parent, unit=args.unit,
                             first_block=args.first_block, last_block=args.last_block, screen_cache=args.screen_cache,
                             screen_policy=args.screen_policy)
            view = preview(ledger, compact=args.compact, profile=profile)
            save_once(ledger_path, ledger)
            sys.stdout.reconfigure(encoding="utf-8")
            print(view)
        else:
            output = args.output.resolve()
            if output in {ledger_path, args.translation.resolve()}:
                raise ValueError("The batch output is also an input file")
            ledger = read_json(ledger_path)
            names = {p["source_ref"]["file"] for p in ledger["passages"] if "source_ref" in p}
            sources = {(ledger_path.parent / name).resolve() for name in names}
            if output in sources:
                raise ValueError("The batch output is also a source file")
            batch = checked_batch(ledger, args.translation.read_text(encoding="utf-8-sig"), root=ledger_path.parent)
            rebase_batch(batch, ledger_path.parent, output.parent)
            save_once(output, batch)
            print(f'Validated coverage for {len(batch["coverage"]["locations"])} source passages.')
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Batch failed: {exc}\n")


if __name__ == "__main__":
    main()
