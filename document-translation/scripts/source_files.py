"""Shared capture index and file operations for the optional source tools."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile


ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")


def identifier(value):
    if not isinstance(value, str) or ID.fullmatch(value) is None:
        raise ValueError(f"Expected a portable identifier, got {value!r}")
    return value


def positive_int(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("Expected a positive integer")
    return number


def read_json(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return data


def save_atomic(path, data, *, check=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as handle:
        staged = Path(handle.name)
    try:
        staged.write_bytes(data)
        if check:
            check(staged)
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


def save_json(path, value):
    save_atomic(path, (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def box(value):
    if (not isinstance(value, list) or len(value) != 4
            or any(type(number) not in (float, int) or not 0 <= number <= 1 for number in value)
            or value[0] >= value[2] or value[1] >= value[3]):
        raise ValueError(f"Expected a normalized [left, top, right, bottom] region, got {value!r}")
    return value


def crop(image, region):
    left, top, right, bottom = pixel_box(image.size, region)
    if left == right or top == bottom:
        raise ValueError("A configured region is too small for this image")
    return image.crop((left, top, right, bottom))


def pixel_box(size, region=None):
    return tuple(round(edge * scale) for edge, scale in zip(region or [0, 0, 1, 1], size * 2))


def file_digest(path):
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else hashlib.sha256(handle.read()).hexdigest()


def page_image(page):
    """Return the indexed crop and its transform in EXIF-oriented source pixels."""
    from PIL import Image, ImageOps

    with Image.open(page.image) as source:
        exif_orientation = source.getexif().get(274, 1)
        original = ImageOps.exif_transpose(source).convert("RGB")
    bounds = pixel_box(original.size, page.region)
    image = crop(original, page.region) if page.region else original
    identity = {
        "image": str(page.image), "image_sha256": file_digest(page.image),
        "image_size": list(original.size), "crop_box": list(bounds),
        "pixel_digest": digest({"size": image.size, "pixels": hashlib.sha256(image.tobytes()).hexdigest()}),
        "orientation": "exif_transposed",
        "exif_orientation": exif_orientation,
    }
    return image, identity


@dataclass(frozen=True)
class Page:
    id: str
    image: Path
    kind: str
    region: list | None


def indexed_pages(path, index):
    records = index.get("pages")
    if index.get("schema_version") != 1 or not isinstance(records, list):
        raise ValueError(f"Expected a version 1 page image index in {path}")
    pages = []
    seen = set()
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Expected a page record")
        key = identifier(record.get("id"))
        if key.casefold() in seen:
            raise ValueError(f"Duplicate page ID: {key}")
        seen.add(key.casefold())
        kind = record.get("kind", "text")
        if kind not in ("text", "illustration", "blank"):
            raise ValueError(f"Invalid page kind for {key}: {kind}")
        image = record.get("image")
        if not isinstance(image, str) or not image:
            raise ValueError(f"Missing image path for {key}")
        region = box(record["crop"]) if "crop" in record else None
        pages.append(Page(key, (path.parent / image).resolve(), kind, region))
    return pages
