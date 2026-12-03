"""Capture verified numbered reader pages with the optional Windows adapter."""

from __future__ import annotations

import argparse
import hashlib
from io import BytesIO
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

from PIL import Image, ImageOps, ImageStat

from source_files import box, crop, digest, identifier, indexed_pages, positive_int, read_json, save_atomic, save_json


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


def wait_for_frame(reader, profile, expected, read_label, *, timeout, poll=0.22):
    deadline = time.monotonic() + timeout
    previous = rejected = None
    reason = "The reader has yet to show two identical consecutive frames"
    while time.monotonic() < deadline:
        frame = crop(reader.grab().convert("RGB"), profile["region"])
        key = fingerprint(frame)
        if key == previous and key != rejected:
            reason = check_pages(frame, profile, expected, read_label)
            if reason is None:
                confirmation = crop(reader.grab().convert("RGB"), profile["region"])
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


def capture(reader, profile, index_path, first, last, read_label, *, timeout, observe=False, advance_from_last=False):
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
        if existing:
            with Image.open(existing[-1].image) as last_image:
                last_image.load()
                if list(last_image.size) != index.get("frame_size"):
                    raise ValueError("The saved capture geometry differs from the index")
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
        reader.advance()
    while current <= last:
        expected = page_slots(profile, current)
        frame = wait_for_frame(reader, profile, expected, read_label, timeout=timeout)
        size = list(frame.size)
        if index.setdefault("frame_size", size) != size:
            raise RuntimeError("The saved capture geometry differs from the live reader")
        high = max(expected.values())
        file = f"captures/{profile['layout']}-{current:05}-{high:05}-{fingerprint(frame)[:12]}.png"
        write_png(index_path.parent / file, frame)
        for slot, label in expected.items():
            index["pages"].append({
                "id": f"p{label:05}", "label": label, "kind": "text", "slot": slot,
                "image": file, "crop": profile["pages"][slot]["crop"],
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
                            timeout=args.timeout, observe=args.observe, advance_from_last=args.advance_from_last)
        print(f"Capture complete. Next numbered page is {next_page}.")
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f"Capture stopped: {exc}\n")


if __name__ == "__main__":
    main()
