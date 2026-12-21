"""Offline tests for capture and OCR review workflows."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "document-translation/scripts"))
try:
    from PIL import Image
except ImportError as exc:
    raise unittest.SkipTest("Pillow required") from exc

from frame_check import frame_report, measure_edges
from source_files import Page, file_digest, indexed_pages, page_image
from running_titles import strip_patch, title_geometry
from source_screen import quote_conflicts
from recognition_candidate import REPETITION_RECIPE, short_bounds, split_eligible


class FrameTests(unittest.TestCase):
    def test_padding_stays_clear_of_neighbors_and_crop(self):
        line = {"id": "l1", "bbox": [15, 20, 35, 700]}
        doc = {"source": {"crop_box": [0,0,100,900]}, "lines": [line], "ruby": []}
        self.assertEqual(short_bounds(doc, line), [13,18,37,702])
        doc["ruby"].append({"bbox": [36,21,40,32]})
        self.assertEqual(short_bounds(doc, line), line["bbox"])
        doc["ruby"].clear()
        doc["source"]["crop_box"][0] = 15
        self.assertEqual(short_bounds(doc, line), line["bbox"])

    def test_shorter_repetition_aspect_and_quote_context(self):
        self.assertFalse(split_eligible(20, 420))
        self.assertTrue(split_eligible(20, 420, recipe=REPETITION_RECIPE))
        self.assertFalse(split_eligible(22, 420, recipe=REPETITION_RECIPE))
        lines = [{"id": str(i), "text": text, "status": status}
                 for i, (text, status) in enumerate((("』", "included"), ("「外『内", "included"),
                                                      ("」", "excluded"), ("内」", "included"),
                                                      ("外」", "included")))]
        self.assertEqual(quote_conflicts(lines), {"3"})
        lines[3]["text"] = "内』"
        self.assertEqual(quote_conflicts(lines), set())

    def test_running_title_patch_ignores_leading_folio_but_checks_pixels(self):
        frame = Image.new("L", (400, 1000), 255)
        frame.paste(0, (180, 12, 280, 19))
        line = {"bbox": [175, 12, 283, 19]}
        page = {"source": {"crop_box": [0, 0, 400, 1000]}}
        self.assertTrue(title_geometry(page, line))
        _, patch = strip_patch(frame, line)
        frame.paste(0, (160, 12, 167, 19))
        _, with_folio = strip_patch(frame, {"bbox": [160, 12, 283, 19]}, patch[0])
        self.assertEqual(patch, with_folio)
        frame.putpixel((180, 13), 100)
        self.assertNotEqual(strip_patch(frame, line)[1], patch)
        self.assertFalse(title_geometry(page, {"bbox": [175, 42, 283, 49]}))

    def test_physical_edges_and_shared_spread(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "spread.png"
            image = Image.new("RGB", (100, 60), "white")
            image.paste("black", (48, 0, 52, 59))
            image.putpixel((0, 0), (0, 0, 0))
            self.assertEqual(measure_edges(image)["right"], 0)
            image.paste("black", (99, 20, 100, 40))
            image.save(path)
            sha = file_digest(path)
            pages = [Page("p1", path, "text", [0,0,.5,1], sha), Page("p2", path, "text", [.5,0,1,1], sha)]
            row, = frame_report(pages)
            self.assertEqual(row["suspect"], ["right"])
            self.assertEqual(row["pages"], ["p1", "p2"])
            self.assertEqual(row["edge_dark_fraction"]["right"], 1/3)
            page_image(pages[0])
            image.putpixel((90, 1), (0, 0, 0))
            image.save(path)
            with self.assertRaisesRegex(ValueError, "capture bytes changed"):
                frame_report(pages)

    def test_confirmed_clipping_blocks_ocr(self):
        with TemporaryDirectory() as directory:
            base = Path(directory)
            image = base / "page.png"
            Image.new("RGB", (30, 30)).save(image)
            index = {"schema_version": 1, "pages": [{"id":"p1", "image":image.name, "capture_review": {
                "status":"clipped", "image_sha256":file_digest(image), "reason":"Cut glyphs at outer edge"}}]}
            page, = indexed_pages(base / "index.json", index)
            with self.assertRaisesRegex(ValueError, "confirmed clipped"):
                page_image(page)
