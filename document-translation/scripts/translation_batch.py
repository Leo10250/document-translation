"""Prepare numbered prose and stage a coverage-checked translation batch."""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys

from source_files import digest, identifier, positive_int, read_json, save_json


HEADER = re.compile(r"\[([0-9]+)(?:-([0-9]+))?\]")
TERMINAL = ".?!…。！？｣」』】]"


def paragraphs(text):
    return [part.strip() for part in re.split(r"\n[ \t]*\n+", text.strip()) if part.strip()]


def alias(number):
    return f"{number:03}"


def prepare(files, *, root, unit, first_block=1, last_block=None):
    unit = identifier(unit)
    inputs = [file.resolve() for file in files]
    if not inputs or len(set(inputs)) != len(inputs):
        raise ValueError("Supply distinct source files in reading order")
    passages = []
    for index, path in enumerate(inputs):
        blocks = paragraphs(path.read_text(encoding="utf-8-sig"))
        start = first_block if index == 0 else 1
        stop = last_block if index == len(inputs) - 1 and last_block is not None else len(blocks)
        if not 1 <= start <= stop <= len(blocks):
            raise ValueError(f"Source block range {start}-{stop} is invalid in {path.name}")
        location = path.relative_to(root) if path.is_relative_to(root) else path
        for number in range(start, stop + 1):
            passages.append({
                "file": location.as_posix(),
                "block": number,
                "text": blocks[number - 1],
            })
    return {"schema_version": 1, "unit": unit, "passages": passages}


def batch_marker(ledger):
    return f"!batch {digest(ledger)[:16]}"


def preview(ledger):
    passages = ledger["passages"]
    lines = [batch_marker(ledger)]
    for number, passage in enumerate(passages, 1):
        location = f'{passage["file"]}, block {passage["block"]}'
        lines.extend(["", f"[{alias(number)}] {location}", passage["text"]])
        if (number < len(passages) and passage["file"] != passages[number]["file"]
                and passage["text"][-1] not in TERMINAL):
            lines.append("(Check whether this continues into the next source file.)")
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


def checked_batch(ledger, response):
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
        if body.startswith("!skip"):
            reason = body.removeprefix("!skip").strip()
            if not body.startswith("!skip ") or not reason or "\n" in body:
                raise ValueError(f"Give a one-line reason for skipping {first}")
            group["skip"] = reason
        else:
            target = paragraphs(body)
            if not target:
                raise ValueError(f"Empty translation for {first}")
            blocks.append({
                "source": [passage["text"] for passage in passages[start - 1:stop]],
                "target": target,
            })
        groups.append(group)
        expected = stop + 1
    if expected <= len(passages):
        raise ValueError(f"Missing source ID {alias(expected)}")
    if not blocks:
        raise ValueError("The staged text unit must include at least one translated passage")
    return {
        "units": [{"id": unit, "blocks": blocks}],
        "coverage": {
            "batch": marker.split()[1],
            "locations": [
                {"id": alias(i), "file": location[0], "block": location[1]}
                for i, location in enumerate(locations, 1)
            ],
            "groups": groups,
        },
    }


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
            ledger = prepare(args.files, root=ledger_path.parent, unit=args.unit,
                             first_block=args.first_block, last_block=args.last_block)
            save_once(ledger_path, ledger)
            sys.stdout.reconfigure(encoding="utf-8")
            print(preview(ledger))
        else:
            output = args.output.resolve()
            if output in {ledger_path, args.translation.resolve()}:
                raise ValueError("The batch output is also an input file")
            batch = checked_batch(read_json(ledger_path), args.translation.read_text(encoding="utf-8-sig"))
            save_once(output, batch)
            print(f'Validated coverage for {len(batch["coverage"]["locations"])} source passages.')
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Batch failed: {exc}\n")


if __name__ == "__main__":
    main()
