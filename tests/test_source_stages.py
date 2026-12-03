"""Test capture and OCR checkpoints with synthetic numbered reader frames."""

from collections import deque
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

try:
    from PIL import Image
except ImportError as exc:
    raise unittest.SkipTest("Pillow is required for optional image-stage tests") from exc

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "document-translation" / "scripts"))
import capture_pages
import ocr_images


PROFILE = {
    "layout": "example",
    "window_title": "Example Reader",
    "region": [0, 0, 1, 1],
    "pages": [
        {"crop": [0.5, 0, 1, 1], "label": [0.8, 0, 0.9, 0.1]},
        {"crop": [0, 0, 0.5, 1], "label": [0.1, 0, 0.2, 0.1]},
    ],
    "loading_gray": [150, 170],
}


def spread(right, left, *, loading=False):
    image = Image.new("RGB", (60, 40), "white")
    if right is not None:
        image.paste((right, 20, 30), (48, 0, 54, 4))
    if loading:
        image.paste((160, 160, 160), (0, 0, 30, 40))
    elif left is not None:
        image.paste((left, 20, 30), (6, 0, 12, 4))
    return image


def label(image):
    value, green, _ = image.getpixel((0, 0))
    return value if green == 20 else None


class Reader:
    def __init__(self, frames, after_turn=None):
        self.frames = deque(frames)
        self.after_turn = after_turn
        self.turns = 0

    def grab(self):
        return self.frames.popleft() if len(self.frames) > 1 else self.frames[0]

    def advance(self):
        self.turns += 1
        if self.after_turn is not None:
            self.frames = deque([self.after_turn])


class SourceStageTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.index = self.root / "capture-index.json"
        self.fast_wait = capture_pages.wait_for_frame
        watcher = patch.object(capture_pages, "wait_for_frame", side_effect=self.poll_quickly)
        watcher.start()
        self.addCleanup(watcher.stop)

    def poll_quickly(self, *args, **kwargs):
        return self.fast_wait(*args, **kwargs, poll=0.001)

    def index_data(self):
        return json.loads(self.index.read_text(encoding="utf-8"))

    def test_wait_rejects_loading_and_wrong_labels_before_accepting_spread(self):
        loading, wrong, complete = spread(12, 13, loading=True), spread(10, 11), spread(12, 13)
        reader = Reader([loading, loading, wrong, wrong, complete])
        next_page = capture_pages.capture(reader, PROFILE, self.index, 12, 13, label, timeout=0.2)
        self.assertEqual(next_page, 14)
        self.assertEqual(reader.turns, 0)
        pages = self.index_data()["pages"]
        self.assertEqual([page["label"] for page in pages], [12, 13])
        self.assertEqual(pages[0]["image"], pages[1]["image"])
        with Image.open(self.root / pages[0]["image"]) as image:
            self.assertEqual(image.tobytes(), complete.tobytes())

    def test_a_timeout_preserves_the_index_for_resuming_at_previous_spread(self):
        before = spread(12, 13)
        reader = Reader([before])
        with self.assertRaisesRegex(RuntimeError, "Timed out waiting for pages"):
            capture_pages.capture(reader, PROFILE, self.index, 12, 14, label, timeout=0.08)
        self.assertEqual(reader.turns, 1)
        self.assertEqual([p["label"] for p in self.index_data()["pages"]], [12, 13])
        restart = Reader([before], spread(14, 15))
        next_page = capture_pages.capture(
            restart, PROFILE, self.index, 12, 14, label, timeout=0.2, advance_from_last=True,
        )
        self.assertEqual(next_page, 16)
        self.assertEqual(restart.turns, 1)
        self.assertEqual([p["label"] for p in self.index_data()["pages"]], [12, 13, 14, 15])

    def test_failed_index_write_stops_before_advancing(self):
        reader = Reader([spread(12, 13)], spread(14, 15))
        with patch.object(capture_pages, "save_json", side_effect=PermissionError("cannot replace index")):
            with self.assertRaisesRegex(PermissionError, "cannot replace index"):
                capture_pages.capture(reader, PROFILE, self.index, 12, 15, label, timeout=0.2)
        self.assertFalse(self.index.exists())
        self.assertEqual(reader.turns, 0)

    def test_single_page_requires_verified_blank_side(self):
        profile = {**PROFILE, "single_pages": {"12": 0}}
        wrong, correct = spread(12, 13), spread(12, None)
        reader = Reader([wrong, wrong, correct])
        next_page = capture_pages.capture(reader, profile, self.index, 12, 12, label, timeout=0.2)
        self.assertEqual(next_page, 13)
        self.assertEqual([p["label"] for p in self.index_data()["pages"]], [12])

    def test_ocr_reuses_unchanged_region_and_retries_only_failed_page(self):
        image = self.root / "spread.png"
        spread(12, 13).save(image)
        index = {
            "schema_version": 1,
            "pages": [
                {"id": "first", "image": image.name, "crop": [0.5, 0, 1, 1]},
                {"id": "second", "image": image.name, "crop": [0, 0, 0.5, 1]},
                {"id": "plate", "image": image.name, "kind": "illustration"},
            ],
        }
        self.index.write_text(json.dumps(index), encoding="utf-8")
        output = self.root / "ocr"

        def run(recognize, model="model-v1"):
            with patch.object(ocr_images, "tesseract_path", return_value="engine"), patch.object(
                ocr_images, "model_fingerprint", return_value=([], model),
            ), patch.object(ocr_images, "image_text", side_effect=recognize):
                return [row["status"] for row in ocr_images.batch(
                    self.index, output, "engine", language="eng", psm=6,
                    tessdata=None, jobs=2, timeout=5, only=None,
                )]

        def incomplete(_engine, image, _options, _timeout):
            if image.getpixel((6, 0))[0] == 13:
                return ""
            return "The first page."

        self.assertEqual(run(incomplete), ["recognized", "failed", "skipped"])
        self.assertEqual(run(lambda *_: "Recovered second page."), ["cached", "recognized", "skipped"])
        spread(12, 14).save(image)
        self.assertEqual(run(lambda *_: "Updated second page."), ["cached", "recognized", "skipped"])
        self.assertEqual(run(lambda *_: "New model result.", "model-v2"), ["recognized", "recognized", "skipped"])

    def test_import_keeps_input_order_and_validates_decode(self):
        first, second = self.root / "z.png", self.root / "a.png"
        spread(12, None).save(first)
        spread(13, None).save(second)
        self.assertEqual(capture_pages.import_pages(self.index, "scan", 12, [first, second]), 2)
        self.assertEqual([(p["id"], p["image"]) for p in self.index_data()["pages"]],
                         [("p00012", "z.png"), ("p00013", "a.png")])
        broken = self.root / "broken.png"
        broken.write_bytes(b"incomplete")
        with self.assertRaises(OSError):
            capture_pages.import_pages(self.root / "second-index.json", "scan", 12, [broken])
        self.assertFalse((self.root / "second-index.json").exists())


if __name__ == "__main__":
    unittest.main()
