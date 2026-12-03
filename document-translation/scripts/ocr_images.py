"""OCR an ordered page image index with a reusable per-page Tesseract cache."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from io import BytesIO
import os
from pathlib import Path
import re
import shutil
import subprocess

from PIL import Image, ImageOps

from source_files import crop, digest, indexed_pages, positive_int, read_json, save_atomic, save_json


def tesseract_path(configured):
    executable = shutil.which(configured)
    if executable is None:
        raise ValueError("Tesseract was not found. Set --tesseract to its executable or add it to PATH.")
    return str(Path(executable).resolve())


def tesseract(executable, arguments, *, data=None, timeout=60):
    result = subprocess.run(
        [executable, *arguments], input=data, capture_output=True, check=False, timeout=timeout,
        env={**os.environ, "OMP_THREAD_LIMIT": "1"},
    )
    if result.returncode:
        reason = result.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"Tesseract exited with code {result.returncode}: {reason}")
    return result.stdout.decode("utf-8")


def image_text(executable, image, options, timeout):
    buffer = BytesIO()
    image.save(buffer, format="PNG", compress_level=1)
    return tesseract(executable, ["stdin", "stdout", *options], data=buffer.getvalue(), timeout=timeout)


def model_fingerprint(executable, language, psm, tessdata):
    if re.fullmatch(r"[A-Za-z0-9_]+(?:/[A-Za-z0-9_]+)?(?:\+[A-Za-z0-9_]+(?:/[A-Za-z0-9_]+)?)*", language) is None:
        raise ValueError("Use Tesseract model names separated by +")
    flags = ["--tessdata-dir", str(tessdata.resolve())] if tessdata else []
    version = tesseract(executable, ["--version"], timeout=15).splitlines()[0]
    lines = tesseract(executable, [*flags, "--list-langs"], timeout=15).splitlines()
    required = set(language.split("+"))
    if psm in (1, 12):
        required.add("osd")
    missing = required.difference(lines[1:])
    if missing:
        raise ValueError(f"Tesseract models unavailable: {', '.join(sorted(missing))}")
    header = re.search(r'in "([^"]+)"', lines[0]) if lines else None
    if tessdata is None and header is None:
        raise ValueError("Cannot locate the selected OCR models. Pass --tessdata-dir.")
    directory = tessdata.resolve() if tessdata else Path(header.group(1))
    checksums = {}
    for name in sorted(required):
        path = directory / f"{name}.traineddata"
        checksums[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    options = [*flags, "-l", language, "--psm", str(psm)]
    return options, digest({"version": version, "models": checksums, "language": language, "psm": psm})


def recognize(page, output, executable, options, fingerprint, timeout):
    if page.kind != "text":
        return {"id": page.id, "status": "skipped", "kind": page.kind}
    try:
        with Image.open(page.image) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
        if page.region is not None:
            image = crop(image, page.region)
        pixels = hashlib.sha256(image.tobytes()).hexdigest()
        key = digest({"pipeline": 1, "ocr": fingerprint, "dimensions": image.size, "pixels": pixels})
        destination = output / "pages" / f"{page.id}-{key}.txt"
        if destination.exists():
            try:
                if destination.read_text(encoding="utf-8").strip():
                    return {"id": page.id, "status": "cached", "path": destination.relative_to(output).as_posix()}
            except UnicodeError:
                pass
        text = image_text(executable, image, options, timeout).strip()
        if not text:
            raise ValueError("No text recognized. Review whether the page is blank, artwork, or unreadable.")
        save_atomic(destination, (text + "\n").encode("utf-8"))
        return {"id": page.id, "status": "recognized", "path": destination.relative_to(output).as_posix()}
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return {"id": page.id, "status": "failed", "detail": str(exc)}


def batch(index_path, output, executable, *, language, psm, tessdata, jobs, timeout, only):
    index_path = index_path.resolve()
    output = output.resolve()
    if (output / "ocr-results.json").resolve() == index_path:
        raise ValueError("OCR results would overwrite the source index")
    pages = indexed_pages(index_path, read_json(index_path))
    if only:
        unknown = set(only).difference(page.id for page in pages)
        if unknown:
            raise ValueError(f"Unknown page IDs: {', '.join(sorted(unknown))}")
        pages = [page for page in pages if page.id in only]
    if not pages:
        raise ValueError("The capture index has no pages to process")
    if any(page.kind == "text" for page in pages):
        executable = tesseract_path(executable)
        options, fingerprint = model_fingerprint(executable, language, psm, tessdata)
    else:
        options, fingerprint = [], ""
    with ThreadPoolExecutor(max_workers=min(jobs, len(pages))) as pool:
        rows = list(pool.map(
            lambda page: recognize(page, output, executable, options, fingerprint, timeout), pages,
        ))
    save_json(output / "ocr-results.json", {"schema_version": 1, "pages": rows})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--lang", required=True, help="Tesseract model or models joined with +")
    parser.add_argument("--psm", type=int, choices=range(1, 14), default=3)
    parser.add_argument("--jobs", type=positive_int, default=4)
    parser.add_argument("--timeout", type=positive_int, default=90, help="Seconds per page")
    parser.add_argument("--only", nargs="+", help="Process these source IDs in inventory order")
    parser.add_argument("--tesseract", default="tesseract")
    parser.add_argument("--tessdata-dir", type=Path)
    args = parser.parse_args()
    try:
        rows = batch(args.index, args.output, args.tesseract, language=args.lang, psm=args.psm,
                     tessdata=args.tessdata_dir, jobs=args.jobs, timeout=args.timeout, only=args.only)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f"OCR failed: {exc}\n")
    for row in rows:
        print(f'{row["id"]}: {row["status"]}')
    return int(any(row["status"] == "failed" for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
