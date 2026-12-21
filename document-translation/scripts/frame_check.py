"""Advisory edge evidence from full physical frames."""
from collections import defaultdict
from hashlib import sha256
from io import BytesIO

from PIL import Image, ImageOps

from source_files import verify_capture_hash

SIDES = ("left", "right", "top", "bottom")
DARK = 240
CONTACT = 0.05


def measure_edges(image):
    width, height = image.size
    boxes = ((0, 0, 1, height), (width-1, 0, width, height),
             (0, 0, width, 1), (0, height-1, width, height))
    fractions = {}
    for side, box in zip(SIDES, boxes):
        histogram = image.crop(box).convert("L").histogram()
        fractions[side] = sum(histogram[:DARK]) / sum(histogram)
    return fractions


def frame_report(pages):
    grouped = defaultdict(list)
    for page in pages:
        grouped[page.image].append(page)
    rows = []
    for path, group in grouped.items():
        data = path.read_bytes()
        identity = sha256(data).hexdigest()
        for page in group:
            verify_capture_hash(page, identity)
        with Image.open(BytesIO(data)) as image:
            frame = ImageOps.exif_transpose(image)
            edges = measure_edges(frame)
            size = list(frame.size)
        rows.append({"image": str(path), "image_sha256": identity, "size": size,
                     "pages": [p.id for p in group], "edge_dark_fraction": edges,
                     "suspect": [side for side in SIDES[:2] if edges[side] >= CONTACT]})
    return rows


def report_warnings(rows):
    import sys
    for row in rows:
        if row["suspect"]:
            sides = ", ".join(row["suspect"])
            pages = ", ".join(row.get("pages", []))
            print(f"Check possible clipped content ({sides}) in {row['image']} {pages}".rstrip(), file=sys.stderr)


def near_edge_lines(lines, width, *, clearance=5):
    return [line["id"] for line in lines if line.get("bbox")
            and min(line["bbox"][0], width - line["bbox"][2]) <= clearance]
