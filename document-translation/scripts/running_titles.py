"""Preview exact running-title matches and apply explicit per-line exclusions."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from inspect_source import checked_source, evidence, review_lines
from source_files import digest, file_digest, save_json


def title_geometry(page, line):
    if not line["bbox"]:
        return False
    x, y, right, bottom = line["bbox"]
    left, top, limit, end = page["source"]["crop_box"]
    return (left <= x < right <= limit and top <= y < bottom <= top + .03 * (end - top)
            and right - x >= .1 * (limit - left) and right - x > 8 * (bottom - y))


def strip_patch(frame, line, width=None):
    x, y, right, bottom = map(int, line["bbox"])
    strip = frame.crop((max(0,x-8), max(0,y-8), min(frame.width,right+8), min(frame.height,bottom+8)))
    gray = strip.convert("L")
    mask = gray.point(lambda p: 255 if p < 160 else 0)
    ink = mask.getbbox()
    if not ink:
        return strip, None
    if width is not None:
        mask = mask.crop((max(0, ink[2]-width), 0, ink[2], mask.height))
        gray = gray.crop((max(0, ink[2]-width), 0, ink[2], gray.height))
        ink = mask.getbbox()
    patch = gray.crop(ink)
    if width is not None and patch.width != width:
        return strip, None
    return strip, (patch.width, digest([patch.size, patch.tobytes().hex()]))


def binding(page, line):
    return dict(id=line["id"], page=page["page_id"], image_sha256=page["source"]["image_sha256"],
                pixel_digest=page["source"]["pixel_digest"], raw_key=page["raw_key"],
                bbox=line["bbox"], expected_text=line["text"], status=line["status"])


def preview(sources, exemplar, line_id, output, *, title_width=None):
    page = checked_source(exemplar)
    line = next((line for line in page["lines"] if line["id"] == line_id), None)
    if not line or not title_geometry(page, line):
        raise ValueError("Choose an exemplar with a horizontal strip near the top of its page")
    if title_width is not None and title_width < 1:
        raise ValueError("The title width must be positive")
    with Image.open(page["source"]["image"]) as image:
        _, patch = strip_patch(ImageOps.exif_transpose(image), line, title_width)
    if not patch:
        raise ValueError("No exact title patch at the specified width")
    width, signature = patch
    members, strips, seen = {}, [], set()
    for path in sources:
        path = Path(path).resolve()
        if path in seen:
            raise ValueError("Supply each source map once")
        seen.add(path)
        doc = checked_source(path)
        candidates = [l for l in doc["lines"] if title_geometry(doc, l)]
        if not candidates:
            continue
        with Image.open(doc["source"]["image"]) as image:
            frame = ImageOps.exif_transpose(image).convert("RGB")
            for candidate in candidates:
                strip, candidate_patch = strip_patch(frame, candidate, width)
                if candidate_patch != patch:
                    continue
                row = dict(binding(doc, candidate), source=str(path))
                key = digest([signature, row])[:20]
                members[key] = row
                strips.append((key, row, strip))
    output.mkdir(parents=True)
    sheets = []
    for offset in range(0, len(strips), 24):
        batch = strips[offset:offset+24]
        canvas = Image.new("RGB", (max(im.width for _,_,im in batch) + 210,
                                    sum(im.height + 8 for _,_,im in batch)), "white")
        draw = ImageDraw.Draw(canvas)
        y = 0
        for key, row, strip in batch:
            draw.text((4,y+6), f"{row['id']}  {key[:8]}", fill="black")
            canvas.paste(strip, (210,y))
            y += strip.height + 8
        sheet = output / f"titles-{offset//24+1:02}.png"
        canvas.save(sheet)
        sheets.append(str(sheet.resolve()))
    manifest = dict(schema_version=1, title_width=width, patch=signature, sheets=sheets, members=members)
    save_json(output / "titles.json", manifest)
    return manifest


def apply(manifest, selection, reason):
    from source_screen import verified_line

    if manifest.get("schema_version") != 1 or not selection or not reason.strip():
        raise ValueError("Supply a title preview, selected members and a reason")
    if len(set(selection)) != len(selection):
        raise ValueError("Duplicate title selection")
    staged, seen, completed = {}, set(), []
    for key in selection:
        row = manifest["members"].get(key)
        if not row or digest([manifest["patch"], row])[:20] != key:
            raise ValueError("Stale title selection. Review the current preview and select its members again.")
        path = Path(row["source"]).resolve()
        if (path, row["id"]) in seen:
            raise ValueError("Duplicate selected line")
        seen.add((path, row["id"]))
        doc = checked_source(path)
        line = next((l for l in doc["lines"] if l["id"] == row["id"]), None)
        if not line or not title_geometry(doc, line):
            raise ValueError(f"Review a new title preview for {row['id']}")
        current = binding(doc, line)
        prior = {k: row[k] for k in current}
        already = line["status"] == "excluded" and verified_line(path, doc, line)
        if already:
            prior["status"] = "excluded"
        if current != prior:
            raise ValueError(f"Stale title preview for {row['id']}")
        with Image.open(doc["source"]["image"]) as image:
            _, patch = strip_patch(ImageOps.exif_transpose(image), line, manifest["title_width"])
        if patch != (manifest["title_width"], manifest["patch"]):
            raise ValueError(f"Title patch changed for {row['id']}")
        if already:
            completed.append(key)
        elif line["status"] == "excluded" or row["id"] in doc["reviews"]:
            raise ValueError(f"Resolve the existing line decision for {row['id']} individually")
        else:
            entries = staged.setdefault(path, (file_digest(path), []))[1]
            entries.append((key, dict(id=row["id"], expected_text=row["expected_text"],
                                     decision="excluded", reason=reason)))
    for path, (identity, entries) in staged.items():
        try:
            if file_digest(path) != identity:
                raise ValueError(f"Source map changed after selection: {path}")
            if len(entries) > 32:
                raise ValueError("Select up to 32 lines per source map")
            im = evidence(path, ids=[entry["id"] for _, entry in entries])["image"]
            review_lines(path, [entry for _, entry in entries], image=Path(im), expected_revision=identity)
            completed.extend(key for key, _ in entries)
        except (OSError, ValueError, KeyError) as exc:
            return dict(completed=completed, pending=[key for key in selection if key not in completed], error=str(exc))
    return dict(completed=list(selection), pending=[])
