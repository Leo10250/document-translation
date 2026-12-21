"""Capture a whole book by reader counter or verify individual printed page numbers."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from io import BytesIO
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

from PIL import Image, ImageOps, ImageStat

from source_text import area, intersection, relative_path
from source_files import box, crop, digest, file_digest, identifier, indexed_pages, pixel_box, positive_int, read_json, save_atomic, save_json
from frame_check import CONTACT, frame_report, measure_edges, report_warnings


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


def label_ink(gray):
    """Isolate the printed number without using the expected page as a hint."""
    low, high = gray.getextrema()
    if high - low < 16:
        return None
    if ImageStat.Stat(gray).median[0] < (low + high) / 2:
        gray = ImageOps.invert(gray)
    gray = ImageOps.autocontrast(gray)
    ink = gray.point(lambda v: 255 if v < 150 else 0)
    left, top, right, bottom = ink.getbbox()
    height = bottom - top
    # A running title can intrude at one edge as the number of digits changes.
    # Only trim a clipped fragment separated by at least a character height.
    if (left == 0) != (right == gray.width):
        columns = [x for x, used in enumerate(ink.getprojection()[0]) if used]
        gaps = [(a, b) for a, b in zip(columns, columns[1:]) if b - a - 1 >= height]
        if len(gaps) == 1:
            a, b = gaps[0]
            if left == 0:
                left = b
            else:
                right = a + 1
    if height < 3 or right - left > 12 * height:
        return None
    return gray.crop((left, top, right, bottom))


def padded_number(ink, height):
    width = max(1, round(ink.width * height / ink.height))
    scaled = ink.resize((width, height), Image.Resampling.LANCZOS)
    return ImageOps.expand(scaled, border=12, fill=255)


class TesseractLabels:
    def __init__(self, executable, options):
        self.executable = executable
        self.options = options

    def _number(self, image, psm, deadline):
        options = [*self.options, "--psm", str(psm), "-c", "tessedit_char_whitelist=0123456789"]
        timeout = 5 if deadline is None else min(5, deadline - time.monotonic())
        if timeout <= 0:
            raise subprocess.TimeoutExpired(self.executable, 0)
        text = image_text(self.executable, image, options, timeout).strip()
        return int(text) if re.fullmatch(r"[0-9]{1,9}", text) else None

    def readings(self, region, deadline=None):
        gray = ImageOps.grayscale(region)
        low, high = gray.getextrema()
        if low == high:
            yield None
            return
        ink = label_ink(gray)
        if ink is not None:
            # Size the glyphs, not the surrounding whitespace. PSM 8 reads one word.
            yield self._number(padded_number(ink, 36), 8, deadline)
        # Keep the original full-crop line reader for unusual fonts and layouts.
        scale = max(1, 90 / gray.height)
        full = gray.resize((round(gray.width * scale), round(gray.height * scale)), Image.Resampling.BICUBIC)
        yield self._number(full, 7, deadline)
        if ink is not None:
            yield self._number(padded_number(ink, 44), 7, deadline)
            yield self._number(padded_number(ink, 64), 8, deadline)

    def __call__(self, region):
        return next(self.readings(region))


def make_label_reader(executable, tessdata, language):
    flags = ["--tessdata-dir", str(tessdata.resolve())] if tessdata else []
    return TesseractLabels(executable, [*flags, "-l", language])


def label_mismatch(region, expected, read_label, *, deadline=None):
    """Return the attempted readings on failure. Never substitute a guessed number."""
    if not isinstance(read_label, TesseractLabels):
        number = read_label(region)
        return None if number == expected else [number]
    attempts = []
    for number in read_label.readings(region, deadline):
        attempts.append(number)
        if len(attempts) == 1 and number == expected:
            return None
        # After a disagreement, require two matching reads. Stop on a repeated
        # wrong number as well, even if another variant matched the expectation.
        if number is not None and attempts.count(number) >= 2:
            return None if number == expected else attempts
    # An empty read contributes no evidence in either direction.
    return None if set(attempts) - {None} == {expected} else attempts


def read_profile(path, *, require_labels=True, auto_book=False):
    profile = read_json(path)
    identifier(profile.get("layout"))
    if auto_book:
        # Only the layout is shared. Bind the actual title after the countdown.
        profile.pop("window_title", None)
    elif not isinstance(profile.get("window_title"), str) or not profile["window_title"].strip():
        raise ValueError("Set window_title to a recognizable fragment of the selected reader's title")
    if "window_size" in profile:
        size = profile["window_size"]
        if not isinstance(size, list) or len(size) != 2 or any(type(n) is not int or n <= 0 for n in size):
            raise ValueError("window_size must contain two positive pixel dimensions")
    box(profile.get("region"))
    pages = profile.get("pages")
    if not isinstance(pages, list) or len(pages) not in (1, 2):
        raise ValueError("Configure one or two page slots in reading order")
    for page in pages:
        if not isinstance(page, dict):
            raise ValueError("Each page slot must specify its regions")
        box(page.get("crop"))
        if require_labels or "label" in page:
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


def check_pages(frame, profile, expected, read_label, *, identity_pending=False, deadline=None):
    for slot, regions in enumerate(profile["pages"]):
        page = crop(frame, regions["crop"])
        if loading_panel(page, profile.get("loading_gray")):
            return f"Slot {slot + 1} shows a loading panel"
        if not identity_pending and slot not in expected and not blank_page(page):
            return f"Slot {slot + 1} should be blank for this single-page spread"
    if identity_pending:
        return None
    for slot, number in expected.items():
        region = crop(frame, profile["pages"][slot]["label"])
        mismatch = label_mismatch(region, number, read_label, deadline=deadline)
        if mismatch:
            values = ", ".join("unreadable" if v is None else str(v) for v in mismatch)
            return f"Slot {slot + 1} expected page {number}, saw {values}"
    return None


class PointerOverlap(RuntimeError):
    """A temporary obstruction. Other adapter failures must stop capture."""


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
                    if name not in page:
                        continue
                    bounds = pixel_box(size, page[name])
                    left, top, right, bottom = [v+region[i % 2] for i,v in enumerate(bounds)]
                    if left-padding <= point[0] <= right+padding and top-padding <= point[1] <= bottom+padding:
                        raise PointerOverlap('Pointer/overlay clearance overlaps source or label region; park the pointer outside the page before capturing')
    return crop(frame, profile['region'])


def source_signature(frame, profile):
    """Ignore only unused pixels. Labels may be outside the page crops."""
    return frame.size, tuple(
        fingerprint(crop(frame, page[name]))
        for page in profile["pages"] for name in ("crop", "label") if name in page
    )


def wait_for_frame(reader, profile, expected, read_label, *, timeout, poll=0.22,
                   identity_pending=False, setup_evidence=None, last_source=None, position=None):
    reviewed = None
    if setup_evidence is not None:
        with Image.open(setup_evidence) as image:
            reviewed = source_signature(image.convert("RGB"), profile)
    deadline = time.monotonic() + timeout
    previous = None
    rejected = False
    reason = "The reader has yet to show two consecutive frames with identical pages and labels"
    ocr_timeouts = 0
    while time.monotonic() < deadline:
        try:
            frame = guarded_grab(reader, profile)
            key = source_signature(frame, profile)
            if key != previous:
                rejected = False
            if reviewed and frame.size != reviewed[0]:
                raise RuntimeError("Reviewed setup geometry differs from live capture")
            if key == last_source:
                reason = "The reader still shows the last saved pages. Check keyboard focus and the page-turn key."
            elif reviewed and key != reviewed:
                reason = "Live source differs from reviewed setup evidence. Check overlays, position and layout."
            elif key == previous and not rejected:
                reason = check_pages(frame, profile, expected, read_label,
                                     identity_pending=identity_pending, deadline=deadline)
                if reason is None:
                    if position is not None and wait_for_position(reader, deadline) != position:
                        raise RuntimeError("Reader counter changed during verification. Check the current position.")
                    confirmation = guarded_grab(reader, profile)
                    confirmed = source_signature(confirmation, profile)
                    if confirmed == key:
                        return confirmation
                    key = confirmed
                    reason = "The reader changed while the page labels were being verified"
                else:
                    # All OCR variants are deterministic for this exact source.
                    rejected = True
            previous = key
        except PointerOverlap as exc:
            if reason != str(exc):
                print(f"{exc}. Waiting for clearance.", flush=True)
            reason = str(exc)
            previous = None
        except subprocess.TimeoutExpired as exc:
            ocr_timeouts += 1
            if ocr_timeouts > 1:
                raise RuntimeError("Numeric label OCR timed out twice. Check Tesseract and the label regions.") from exc
            reason = "Numeric label OCR timed out"
            previous = None
        time.sleep(min(poll, max(0, deadline - time.monotonic())))
    target = "a pending capture" if identity_pending else f"pages {list(expected.values())}"
    if position:
        target = f"reader position {position[0]}/{position[1]}"
    raise RuntimeError(f"Timed out waiting for {target}. {reason}")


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
    warn_frame(path, frame)


def warn_frame(path, frame):
    edges = measure_edges(frame)
    report_warnings([{"image": path, "suspect": [side for side in ("left", "right")
                                                 if edges[side] >= CONTACT]}])


def capture(reader, profile, index_path, first, last, read_label, *, timeout, observe=False, advance_from_last=False, setup_evidence=None):
    index_path = index_path.resolve()
    expected_run = {"profile": digest(profile), "first": first}
    last_source = None
    if index_path.exists():
        index = read_json(index_path)
        existing = indexed_pages(index_path, index)
        if index.get("capture_run") != expected_run:
            raise ValueError("The index belongs to a different capture profile or starting page")
        labels = [page.get("label") for page in index["pages"]]
        if labels != list(range(first, first + len(labels))):
            raise ValueError("The saved capture index has a gap or changed order")
        rows_by_image = {}
        for page, row in zip(existing, index["pages"]):
            rows_by_image.setdefault(page.image, []).append(row)
        for image, rows in rows_by_image.items():
            if not image.is_file():
                raise ValueError(f"A previously accepted capture is missing: {image}")
            hashes = {row.get('image_sha256') for row in rows}
            with Image.open(image) as saved_image:
                saved_image.load()
                if list(saved_image.size) != index.get('frame_size'):
                    raise ValueError('The saved capture geometry differs from the index')
                if image == existing[-1].image:
                    last_source = source_signature(saved_image.convert("RGB"), profile)
                if hashes == {None}:
                    pixels = fingerprint(saved_image.convert("RGB"))
                warn_frame(image, saved_image)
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
        frame = wait_for_frame(reader, profile, predecessor, read_label, timeout=timeout,
                               setup_evidence=setup_evidence)
        if list(frame.size) != index["frame_size"]:
            raise RuntimeError("The saved capture geometry differs from the live reader")
        setup_evidence = None
        last_source = source_signature(frame, profile)
        reader.advance()
    while current <= last:
        expected = page_slots(profile, current)
        frame = wait_for_frame(reader, profile, expected, read_label, timeout=timeout,
                               setup_evidence=setup_evidence, last_source=last_source)
        setup_evidence = None
        last_source = source_signature(frame, profile)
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


def wait_for_position(reader, deadline, *, previous=None):
    """Wait for the public counter to appear or advance, without sending another key."""
    reason = "No current/total counter found. Check the active reader and Windows accessibility access."
    while time.monotonic() < deadline:
        position = reader.reader_position()
        if position is not None:
            if position != previous:
                return position
            reason = f"Reader stayed at {position[0]}/{position[1]}. Check keyboard focus and the turn key."
        time.sleep(min(0.1, max(0, deadline - time.monotonic())))
    raise RuntimeError(f"Timed out waiting for the reader counter. {reason}")


def check_position(current, total, last):
    # A single turn can expose one page or a spread. Neither implies printed labels.
    if type(current) is not int or not 1 <= current <= total:
        raise ValueError(f"Invalid reader position {current}/{total}")
    if last == 0 and current != 1:
        raise ValueError("Open the cover at reader position 1 to start a full book")
    if current - last not in (1, 2):
        raise ValueError(f"Unexpected turn from reader position {last} to {current}/{total}")


def book_index_path(root, book):
    """Use a readable Windows name and a stable suffix even when titles collide."""
    title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", book["title"])
    title = " ".join(title.split()).strip(" .")
    title = title.encode("utf-16-le")[:160].decode("utf-16-le", errors="ignore").rstrip(" .") or "Book"
    if re.match(r"^(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]) *\.", title, re.I):
        title = "_" + title
    root = root.expanduser().resolve()
    folder = root / f"{title} - {digest(book)[:12]}"
    path = folder / "index.json"
    if path.resolve().parent != folder or (folder / "screenshots").resolve().parent != folder:
        raise ValueError("Book output must stay inside its dedicated directory")
    return path


def counter_index(path, profile, book=None, *, ambiguous=None):
    """Check the ordered screenshot log and every file before a resume can turn."""
    binding = {"schema_version": 1, "type": "reader-position-screenshots", "profile_digest": digest(profile)}
    if book is not None:
        binding["book"] = book
    if not path.exists():
        return {**binding, "rows": [], "complete": False}, None
    index = read_json(path)
    if any(index.get(key) != value for key, value in binding.items()):
        raise ValueError("This index belongs to a different capture mode or profile")
    rows = index.get("rows")
    total = index.get("reader_total")
    if type(total) is not int or not isinstance(rows, list) or not rows:
        raise ValueError("Invalid reader counter index")
    last, signature = 0, None
    for row in rows:
        if not isinstance(row, dict) or row.get("after_reader_position") != last:
            raise ValueError("Reader position history is out of order")
        current = row.get("reader_position")
        check_position(current, total, last)
        file = f"screenshots/reader-{current:03}.png"
        if row.get("image") != file or file_digest(path.parent / file) != row.get("image_sha256"):
            raise ValueError(f"Previously saved screenshot changed at reader position {current}")
        with Image.open(path.parent / file) as image:
            frame = image.convert("RGB")
        previous, signature = signature, source_signature(frame, profile)
        if list(signature[0]) != index.get("frame_size") or digest(signature) != row.get("source_sha256"):
            raise ValueError(f"Saved source or geometry changed at reader position {current}")
        if ambiguous is not None:
            _, needs_review = spread_changes(profile, previous, signature, frame, current - last)
            if needs_review:
                ambiguous.add(current)
        else:
            warn_frame(path.parent / file, frame)
        last = current
    if index.get("complete") is not (last == total):
        raise ValueError("Reader completion status disagrees with the last saved position")
    return index, signature


def check_window_size(reader, profile):
    if "window_size" in profile:
        left, top, right, bottom = reader.geometry
        if profile["window_size"] != [right - left, bottom - top]:
            raise RuntimeError("Reader window size differs from the calibrated layout. Use a matching profile.")


def spread_changes(profile, previous, current, frame, advance):
    slots = []
    offset = 0
    for slot, page in enumerate(profile["pages"]):
        if previous is None or previous[1][offset] != current[1][offset]:
            slots.append(slot)
        offset += 1 + ("label" in page)
    ambiguous = advance == 2 and any(
        slot not in slots and not blank_page(crop(frame, page["crop"]))
        for slot, page in enumerate(profile["pages"])
    )
    return slots, ambiguous


def capture_counter(reader, profile, index_path, *, timeout, setup_evidence=None, expected_total=None, book=None):
    """Capture one full PNG per view, including covers, foldouts and unnumbered pages."""
    check_window_size(reader, profile)
    path = index_path.resolve()
    index, last_source = counter_index(path, profile, book)
    rows = index["rows"]
    total = index.get("reader_total", expected_total)
    if expected_total is not None and expected_total != total:
        raise ValueError("The requested total differs from the saved book")
    if index["complete"]:
        return index
    last = rows[-1]["reader_position"] if rows else 0
    resuming = bool(rows)
    while True:
        deadline = time.monotonic() + timeout
        previous = (last, total) if last and not resuming else None
        current, observed_total = wait_for_position(reader, deadline, previous=previous)
        if total is None:
            total = observed_total
        if observed_total != total:
            raise ValueError(f"Reader total changed. Expected {total}, saw {observed_total}")
        on_saved_view = resuming and current == last
        if not on_saved_view:
            check_position(current, total, last)
        frame = wait_for_frame(
            reader, profile, {}, None, timeout=max(0, deadline - time.monotonic()),
            identity_pending=True, position=(current, total), setup_evidence=setup_evidence,
            last_source=None if on_saved_view else last_source,
        )
        setup_evidence = None
        resuming = False
        signature = source_signature(frame, profile)
        if index.setdefault("frame_size", list(frame.size)) != list(frame.size):
            raise RuntimeError("Reader geometry differs from the saved book")
        if on_saved_view:
            if signature != last_source:
                raise RuntimeError("Live reader differs from the last saved view at this position")
        else:
            file = f"screenshots/reader-{current:03}.png"
            output = path.parent / file
            if wait_for_position(reader, deadline) != (current, total):
                raise RuntimeError("Reader moved before save. Resume from the current view.")
            slots, ambiguous = spread_changes(profile, last_source, signature, frame, current - last)
            write_png(output, frame)
            rows.append({"after_reader_position": last, "reader_position": current, "image": file,
                         "image_sha256": file_digest(output), "source_sha256": digest(signature),
                         "changed_slots": slots, "spread_review_required": ambiguous})
            if ambiguous:
                print(f"Review repeated nonblank spread content at reader position {current}.", flush=True)
            index["reader_total"] = total
            index["complete"] = current == total
            save_json(path, index)
            print(f"Saved view {len(rows)} at reader position {current}/{total}.", flush=True)
            if index["complete"]:
                return index
            last, last_source = current, signature
        # A manual turn during a slow save must never cause a second turn.
        if wait_for_position(reader, time.monotonic() + timeout) != (current, total):
            raise RuntimeError("Reader moved during save. Resume from the current view.")
        reader.advance()


def capture_active_book(reader, profile, root, *, timeout, setup_evidence=None, expected_total=None):
    """Select the active book and use the standard counter loop."""
    check_window_size(reader, profile)
    _, total = wait_for_position(reader, time.monotonic() + timeout)
    if expected_total is not None and total != expected_total:
        raise ValueError(f"Expected {expected_total} reader positions, saw {total}")
    book = reader.book_identity
    path = book_index_path(root, book)
    # Redirected Windows output can use a legacy code page that lacks the title.
    if sys.platform == "win32" and not sys.stdout.isatty() and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(f"Book folder: {path.parent}", flush=True)
    return capture_counter(reader, profile, path, timeout=timeout, setup_evidence=setup_evidence,
                           expected_total=total, book=book)


def check_logical_crops(pages, profile, frame_size):
    """Only hand off distinct pixels inside the regions checked during capture."""
    if not isinstance(pages, list) or not 1 <= len(pages) <= 2:
        raise ValueError("Explicitly identify one or two logical pages per saved view")
    protected = [slot["crop"] for slot in profile["pages"]]
    regions = []
    for page in pages:
        if not isinstance(page, dict):
            raise ValueError("Each logical page must be an object")
        region = box(page.get("crop"))
        if not area(pixel_box(frame_size, region)):
            raise ValueError("Logical crop is too small for the saved frame")
        covered = sum(intersection(region, slot) for slot in protected)
        if len(protected) == 2:
            a, b = protected
            overlap = [max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])]
            covered -= intersection(region, overlap)
        if covered < area(region) - 1e-12:
            raise ValueError("Reviewed page lies outside the protected source region")
        if any(intersection(region, previous) > 1e-12 for previous in regions):
            raise ValueError("Logical pages overlap; retain a complete composition as one page")
        regions.append(region)


def counter_pages(log_path, profile_path, decisions_path, output):
    """Bind visually reviewed logical crops to the original verified screenshot rows."""
    log_path, output = log_path.resolve(), output.resolve()
    if output.exists():
        raise ValueError("Choose a new logical page index path")
    original = read_json(log_path)
    book = original.get("book")
    profile = read_profile(profile_path, require_labels=False, auto_book=book is not None)
    ambiguous = set()
    log, _ = counter_index(log_path, profile, book, ambiguous=ambiguous)
    if not log["rows"]:
        raise ValueError("The capture log has no saved views")
    rows = {row["reader_position"]: row for row in log["rows"]}
    decisions = read_json(decisions_path).get("views")
    if not isinstance(decisions, list) or not decisions:
        raise ValueError("Supply a nonempty list of reviewed views")
    pages, last = [], 0
    for decision in decisions:
        current = decision["reader_position"]
        if type(current) is not int or current <= last or current not in rows:
            raise ValueError("Reviewed views must follow the saved capture order")
        row = rows[current]
        reason = decision.get("spread_review")
        if current in ambiguous and (not isinstance(reason, str) or not reason.strip()):
            raise ValueError(f"Explain how repeated spread content was resolved at reader position {current}")
        image = log_path.parent / row["image"]
        logical = decision.get("pages", [])
        check_logical_crops(logical, profile, log["frame_size"])
        for page in logical:
            pages.append({
                "id": identifier(page.get("id")), "kind": page.get("kind", "text"),
                "crop": page["crop"], "image": relative_path(image, output.parent),
                "image_sha256": row["image_sha256"], "reader_position": current,
                **({"spread_review": reason} if reason else {}),
            })
        last = current
    index = {"schema_version": 1, "layout": profile["layout"], "pages": pages}
    indexed_pages(output, index)
    save_json(output, index)
    return len(pages)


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
        pages.append({"id": f"p{number:05}", "kind": "text", "image": path.as_posix(),
                      "image_sha256": file_digest(image_path)})
    save_json(index_path, {"schema_version": 1, "layout": layout, "pages": pages})
    return len(pages)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    arm = argparse.ArgumentParser(add_help=False)
    arm.add_argument("--arm-seconds", type=positive_int, default=4)
    common = argparse.ArgumentParser(add_help=False, parents=[arm])
    common.add_argument("profile", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    imported = commands.add_parser("import", help="Index existing single-page images in the supplied order")
    imported.add_argument("index", type=Path)
    imported.add_argument("--layout", required=True)
    imported.add_argument("--first", type=positive_int, default=1)
    imported.add_argument("images", nargs="+", type=Path)
    preflight = commands.add_parser("preflight", help="Measure physical frame edges before OCR")
    preflight.add_argument("index", type=Path)
    logical = commands.add_parser("counter-pages", help="Create a logical crop index from reviewed reader views")
    logical.add_argument("profile", type=Path)
    logical.add_argument("log", type=Path)
    logical.add_argument("decisions", type=Path)
    logical.add_argument("output", type=Path)
    sample = commands.add_parser("sample", parents=[common], help="Save one calibration image without turning pages")
    sample.add_argument("output", type=Path)
    sample.add_argument("--auto-book", action="store_true", help="Use the foreground Brave book with a titleless profile")
    counter = commands.add_parser("counter", parents=[arm], help="Capture a full book from the active Brave window")
    default_profile = Path(__file__).resolve().parents[1] / "references" / "brave-reader.json"
    counter.add_argument("profile", nargs="?", type=Path, default=default_profile,
                         help="Reusable layout profile (default: bundled maximized Brave layout)")
    destination = counter.add_mutually_exclusive_group()
    destination.add_argument("index", nargs="?", type=Path, help="Explicit index, using the profile's window_title")
    destination.add_argument("--output-root", type=Path,
                             help="Auto-detect the book and store its folder here (default: ~/Documents/BookCaptures)")
    counter.add_argument("--total", type=positive_int, help="Check the reader's detected total against this value")
    counter.add_argument("--timeout", type=positive_int, default=30, help="Seconds to wait for each view")
    counter.add_argument("--setup-evidence", type=Path, help="Optional reviewed PNG of the starting view")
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
        if args.command == "preflight":
            print(json.dumps(frame_report(indexed_pages(args.index, read_json(args.index))), indent=2))
            return
        if args.command == "import":
            count = import_pages(args.index, args.layout, args.first, args.images)
            report_warnings(frame_report(indexed_pages(args.index, read_json(args.index))))
            print(f"Verified and indexed {count} images.")
            return
        if args.command == "counter-pages":
            count = counter_pages(args.log, args.profile, args.decisions, args.output)
            report_warnings(frame_report(indexed_pages(args.output, read_json(args.output))))
            print(f"Verified and indexed {count} logical pages.")
            return
        from windows_reader import WindowsReader

        auto_book = ((args.command == "counter" and args.index is None)
                     or (args.command == "sample" and args.auto_book))
        profile = read_profile(args.profile, require_labels=args.command == "run", auto_book=auto_book)
        key = None
        read_label = None
        if args.command in ("run", "counter"):
            if args.command == "run" and args.last < args.first:
                raise ValueError("--last must be at or after --first")
            if args.command == "counter" or not args.observe:
                key = profile.get("advance_key")
                if not key:
                    raise ValueError("Set advance_key in the capture profile for automatic turns")
            if args.command == "run":
                read_label = make_label_reader(tesseract_path(args.tesseract), args.tessdata_dir, args.label_language)
        elif args.output.suffix.lower() != ".png":
            raise ValueError("Use a .png filename for the calibration sample")
        print(f"Focus the intended reader window within {args.arm_seconds} seconds.", flush=True)
        time.sleep(args.arm_seconds)
        reader = WindowsReader(None if auto_book else profile["window_title"], key=key)
        if args.command == "sample":
            check_window_size(reader, profile)
            write_png(args.output, guarded_grab(reader, profile))
            return
        if args.command == "counter":
            if auto_book:
                destination = args.output_root or Path.home() / "Documents" / "BookCaptures"
                capture_method = capture_active_book
            else:
                destination = args.index
                capture_method = capture_counter
            index = capture_method(reader, profile, destination, timeout=args.timeout,
                                   setup_evidence=args.setup_evidence, expected_total=args.total)
            print(f"Capture complete. Saved {len(index['rows'])} views through position {index['reader_total']}.")
            return
        next_page = capture(reader, profile, args.index, args.first, args.last, read_label,
                            timeout=args.timeout, observe=args.observe, advance_from_last=args.advance_from_last, setup_evidence=args.setup_evidence)
        print(f"Capture complete. Next numbered page is {next_page}.")
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f"Capture stopped: {exc}\n")


if __name__ == "__main__":
    main()
