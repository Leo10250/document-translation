"""Capture verified numbered reader pages with the optional Windows adapter."""

from __future__ import annotations

import argparse
import hashlib
import math
from io import BytesIO
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

from PIL import Image, ImageOps, ImageStat

from source_files import box, crop, digest, file_digest, identifier, indexed_pages, pixel_box, positive_int, read_json, save_atomic, save_json


def tesseract_path(configured):
    executable = shutil.which(configured)
    if executable is None:
        raise ValueError("Tesseract was not found. Set --tesseract or add it to PATH for numeric labels.")
    return str(Path(executable).resolve())


def image_text(executable, image, options, timeout):
    """Small numeric-label utility; independent of document OCR and its dependencies."""
    buffer = BytesIO()
    image.save(buffer, format="PNG", compress_level=1)
    result = subprocess.run(
        [executable, "stdin", "stdout", *options], input=buffer.getvalue(),
        capture_output=True, timeout=timeout, check=False,
        env={**os.environ, "OMP_THREAD_LIMIT": "1"},
    )
    if result.returncode:
        raise ValueError(f"Numeric label OCR failed: {result.stderr.decode('utf-8', errors='replace').strip()}")
    return result.stdout.decode("utf-8")


def read_profile(path):
    profile = read_json(path)
    identifier(profile.get("layout"))
    if not isinstance(profile.get("window_title"), str) or not profile["window_title"].strip():
        raise ValueError("Set window_title to a recognizable fragment of the selected reader's title")
    box(profile.get("region"))
    pages = profile.get("pages")
    if not isinstance(pages, list) or len(pages) not in (1, 2):
        raise ValueError("Configure one or two page slots in reading order")
    for page in pages:
        if not isinstance(page, dict):
            raise ValueError("Each page slot must specify a crop and a label region")
        box(page.get("crop"))
        box(page.get("label"))
    singles = profile.get("single_pages", {})
    if not isinstance(singles, dict) or any(
        re.fullmatch("[1-9][0-9]*", key) is None or type(slot) is not int or slot not in range(len(pages))
        for key, slot in singles.items()
    ):
        raise ValueError("single_pages maps printed page numbers to zero-based slots")
    loading = profile.get("loading_gray")
    if 'pointer_guard' in profile and type(profile['pointer_guard']) is not bool:
        raise ValueError('pointer_guard must be a boolean')
    padding = profile.get('pointer_padding', 96)
    if type(padding) is not int or padding < 0:
        raise ValueError('pointer_padding must be a nonnegative physical-pixel distance')
    if loading is not None and (
        not isinstance(loading, list) or len(loading) != 2
        or any(type(number) is not int for number in loading)
        or not 0 <= loading[0] <= loading[1] < 245
    ):
        raise ValueError("loading_gray must be [low, high] below 245")
    return profile


def page_slots(profile, start):
    single = profile.get("single_pages", {}).get(str(start))
    if single is not None:
        return {single: start}
    return {slot: start + slot for slot in range(len(profile["pages"]))}


def fingerprint(frame):
    return hashlib.sha256(frame.tobytes()).hexdigest()


def loading_panel(page, gray_range):
    if gray_range is None:
        return False
    low, high = gray_range
    sample = page.convert('RGB').resize((24, 24), Image.Resampling.BOX)
    pixels = list(sample.get_flattened_data() if hasattr(sample, 'get_flattened_data') else sample.getdata())
    gray = sum(max(p) - min(p) <= 5 and low <= p[0] <= high for p in pixels)
    return gray >= len(pixels) * 0.85


def blank_page(page):
    sample = ImageOps.grayscale(page).resize((36, 36), Image.Resampling.BOX)
    return ImageStat.Stat(sample).mean[0] >= 250 and sum(sample.histogram()[245:]) >= 0.99 * 36**2


def check_pages(frame, profile, expected, read_label):
    for slot, regions in enumerate(profile["pages"]):
        page = crop(frame, regions["crop"])
        if loading_panel(page, profile.get("loading_gray")):
            return f"Slot {slot + 1} shows a loading panel"
        if slot not in expected:
            if not blank_page(page):
                return f"Slot {slot + 1} should be blank for this single-page spread"
            continue
        observed = read_label(crop(frame, regions["label"]))
        if observed != expected[slot]:
            return f"Slot {slot + 1} expected page {expected[slot]}, saw {observed}"
    return None


def guarded_grab(reader, profile):
    pointer = getattr(reader, 'pointer_position', None)
    enabled = profile.get('pointer_guard', pointer is not None)
    if enabled and pointer is None:
        raise RuntimeError('This capture adapter cannot verify pointer position')
    before = pointer() if enabled else None
    frame = reader.grab().convert('RGB')
    after = pointer() if enabled else None
    if enabled:
        region = pixel_box(frame.size, profile['region'])
        size = (region[2]-region[0], region[3]-region[1])
        padding = profile.get('pointer_padding', 96)
        for point in (before, after):
            if len(point) != 2 or not all(math.isfinite(v) for v in point):
                raise RuntimeError('Invalid pointer position from capture adapter')
            for page in profile['pages']:
                for name in ('crop', 'label'):
                    bounds = pixel_box(size, page[name])
                    left, top, right, bottom = [v+region[i % 2] for i,v in enumerate(bounds)]
                    if left-padding <= point[0] <= right+padding and top-padding <= point[1] <= bottom+padding:
                        raise RuntimeError('Pointer/overlay clearance overlaps source or label region; park the pointer outside the page before capturing')
    return crop(frame, profile['region'])


def verify_setup(frame, profile, evidence):
    """Match actually reviewed source pixels, including labels, before saving/turning."""
    with Image.open(evidence) as image:
        reviewed = image.convert('RGB')
    if reviewed.size != frame.size:
        raise RuntimeError('Reviewed setup geometry differs from live capture')
    for page in profile['pages']:
        for name in ('crop', 'label'):
            if fingerprint(crop(frame, page[name])) != fingerprint(crop(reviewed, page[name])):
                raise RuntimeError('Live source differs from reviewed setup evidence; inspect overlays, position and layout before resuming')


def wait_for_frame(reader, profile, expected, read_label, *, timeout, poll=0.22, identity_pending=False):
    deadline = time.monotonic() + timeout
    previous = rejected = None
    reason = "The reader has yet to show two identical consecutive frames"
    while time.monotonic() < deadline:
        frame = guarded_grab(reader, profile)
        key = fingerprint(frame)
        if key == previous and key != rejected:
            if identity_pending:
                reason = next((f'Slot {slot+1} shows a loading panel' for slot,page in enumerate(profile['pages'])
                               if loading_panel(crop(frame, page['crop']), profile.get('loading_gray'))), None)
            else:
                reason = check_pages(frame, profile, expected, read_label)
            if reason is None:
                confirmation = guarded_grab(reader, profile)
                if confirmation.size == frame.size and fingerprint(confirmation) == key:
                    return frame
                reason = "The reader changed while the page labels were being verified"
            else:
                rejected = key
        previous = key
        time.sleep(poll)
    raise RuntimeError(f"Timed out waiting for pages {list(expected.values())}. {reason}")


def write_png(path, frame):
    def verify(staged):
        with Image.open(staged) as image:
            image.load()
            if image.size != frame.size or fingerprint(image.convert("RGB")) != fingerprint(frame):
                raise ValueError("The saved capture differs from the verified reader frame")

    if path.exists():
        verify(path)
        return
    buffer = BytesIO()
    frame.save(buffer, format="PNG", compress_level=2)
    save_atomic(path, buffer.getvalue(), check=verify)


def capture(reader, profile, index_path, first, last, read_label, *, timeout, observe=False, advance_from_last=False, setup_evidence=None):
    index_path = index_path.resolve()
    expected_run = {"profile": digest(profile), "first": first}
    if index_path.exists():
        index = read_json(index_path)
        existing = indexed_pages(index_path, index)
        if index.get("capture_run") != expected_run:
            raise ValueError("The index belongs to a different capture profile or starting page")
        labels = [page.get("label") for page in index["pages"]]
        if labels != list(range(first, first + len(labels))):
            raise ValueError("The saved capture index has a gap or changed order")
        for image in {page.image for page in existing}:
            if not image.is_file():
                raise ValueError(f"A previously accepted capture is missing: {image}")
            with Image.open(image) as saved_image:
                saved_image.load()
                if list(saved_image.size) != index.get('frame_size'):
                    raise ValueError('The saved capture geometry differs from the index')
                pixels = fingerprint(saved_image.convert('RGB'))
            rows = [row for row in index['pages'] if (index_path.parent/row['image']).resolve() == image]
            hashes = {row.get('image_sha256') for row in rows}
            if hashes != {None}:
                if hashes != {file_digest(image)}:
                    raise ValueError('Previously accepted capture bytes changed or hash records disagree')
            else:
                # Older runs already encode a pixel fingerprint in their generated filename.
                legacy = re.fullmatch(re.escape(profile['layout'])+r'-[0-9]{5,}-[0-9]{5,}-([0-9a-f]{12})\.png',image.name)
                if legacy is None or not pixels.startswith(legacy[1]):
                    raise ValueError('Legacy capture pixels changed or have no verifiable fingerprint')
    else:
        index = {"schema_version": 1, "layout": profile["layout"], "pages": [], "capture_run": expected_run}
    current = first + len(index["pages"])
    if current > last:
        return current
    if observe and advance_from_last:
        raise ValueError("--advance-from-last sends a key and cannot be used with --observe")
    if advance_from_last:
        if not index["pages"]:
            raise ValueError("There is no previous saved spread to advance from")
        tail = index["pages"][-1]
        predecessor = {row["slot"]: row["label"] for row in index["pages"] if row["image"] == tail["image"]}
        frame = wait_for_frame(reader, profile, predecessor, read_label, timeout=timeout)
        if list(frame.size) != index["frame_size"]:
            raise RuntimeError("The saved capture geometry differs from the live reader")
        if setup_evidence:
            verify_setup(frame, profile, setup_evidence)
            setup_evidence = None
        reader.advance()
    while current <= last:
        expected = page_slots(profile, current)
        frame = wait_for_frame(reader, profile, expected, read_label, timeout=timeout)
        if setup_evidence:
            verify_setup(frame, profile, setup_evidence)
            setup_evidence = None
        size = list(frame.size)
        if index.setdefault("frame_size", size) != size:
            raise RuntimeError("The saved capture geometry differs from the live reader")
        high = max(expected.values())
        file = f"captures/{profile['layout']}-{current:05}-{high:05}-{fingerprint(frame)[:12]}.png"
        write_png(index_path.parent / file, frame)
        saved_hash = file_digest(index_path.parent / file)
        for slot, label in expected.items():
            index["pages"].append({
                "id": f"p{label:05}", "label": label, "kind": "text", "slot": slot,
                "image": file, "crop": profile["pages"][slot]["crop"],
                "image_sha256": saved_hash,
            })
        save_json(index_path, index)
        print(f"Saved and indexed pages {current}-{high}. Next numbered page is {high + 1}.", flush=True)
        current = high + 1
        if current <= last and not observe:
            reader.advance()
    return current


def import_pages(index_path, layout, first, image_paths):
    index_path = index_path.resolve()
    if index_path.exists():
        raise ValueError("This index already exists. Keep it and choose a new index path.")
    identifier(layout)
    pages = []
    seen = set()
    for number, image_path in enumerate(image_paths, first):
        image_path = image_path.resolve()
        if image_path in seen or image_path == index_path:
            raise ValueError(f"Duplicate or invalid image path: {image_path}")
        with Image.open(image_path) as image:
            image.load()
        seen.add(image_path)
        path = image_path.relative_to(index_path.parent) if image_path.is_relative_to(index_path.parent) else image_path
        pages.append({"id": f"p{number:05}", "kind": "text", "image": path.as_posix()})
    save_json(index_path, {"schema_version": 1, "layout": layout, "pages": pages})
    return len(pages)


def make_label_reader(executable, tessdata, language):
    flags = ["--tessdata-dir", str(tessdata.resolve())] if tessdata else []
    options = [*flags, "-l", language, "--psm", "7", "-c", "tessedit_char_whitelist=0123456789"]

    def read_label(region):
        scale = max(1, 90 / region.height)
        gray = ImageOps.grayscale(region).resize(
            (round(region.width * scale), round(region.height * scale)), Image.Resampling.BICUBIC,
        )
        text = image_text(executable, gray, options, 5).strip()
        return int(text) if re.fullmatch(r"[0-9]{1,9}", text) else None

    return read_label


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("profile", type=Path)
    common.add_argument("--arm-seconds", type=positive_int, default=4)
    commands = parser.add_subparsers(dest="command", required=True)
    imported = commands.add_parser("import", help="Index existing single-page images in the supplied order")
    imported.add_argument("index", type=Path)
    imported.add_argument("--layout", required=True)
    imported.add_argument("--first", type=positive_int, default=1)
    imported.add_argument("images", nargs="+", type=Path)
    sample = commands.add_parser("sample", parents=[common], help="Save one calibration image without turning pages")
    sample.add_argument("output", type=Path)
    run = commands.add_parser("run", parents=[common], help="Verify, save, and advance through numbered pages")
    run.add_argument("index", type=Path)
    run.add_argument("--first", required=True, type=positive_int, help="Initial page number for this capture run")
    run.add_argument("--last", required=True, type=positive_int, help="Stop after the spread containing this page")
    run.add_argument("--timeout", type=positive_int, default=30)
    run.add_argument("--observe", action="store_true", help="Wait for manual turns without sending input")
    run.add_argument("--advance-from-last", action="store_true", help="Verify and turn from the last accepted spread")
    run.add_argument('--setup-evidence', type=Path, help='Actually viewed clean saved-frame PNG; source pixels must match at startup')
    run.add_argument("--tesseract", default="tesseract")
    run.add_argument("--tessdata-dir", type=Path)
    run.add_argument("--label-language", default="eng")
    args = parser.parse_args()
    try:
        if args.command == "import":
            count = import_pages(args.index, args.layout, args.first, args.images)
            print(f"Verified and indexed {count} images.")
            return
        from windows_reader import WindowsReader

        profile = read_profile(args.profile)
        key = None
        read_label = None
        if args.command == "run":
            if args.last < args.first:
                raise ValueError("--last must be at or after --first")
            if not args.observe:
                key = profile.get("advance_key")
                if not key:
                    raise ValueError("Set advance_key or use --observe")
            read_label = make_label_reader(tesseract_path(args.tesseract), args.tessdata_dir, args.label_language)
        elif args.output.suffix.lower() != ".png":
            raise ValueError("Use a .png filename for the calibration sample")
        print(f"Focus the intended reader window within {args.arm_seconds} seconds.", flush=True)
        time.sleep(args.arm_seconds)
        reader = WindowsReader(profile["window_title"], key=key)
        if args.command == "sample":
            write_png(args.output, crop(reader.grab().convert("RGB"), profile["region"]))
            return
        next_page = capture(reader, profile, args.index, args.first, args.last, read_label,
                            timeout=args.timeout, observe=args.observe, advance_from_last=args.advance_from_last, setup_evidence=args.setup_evidence)
        print(f"Capture complete. Next numbered page is {next_page}.")
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f"Capture stopped: {exc}\n")


if __name__ == "__main__":
    main()
