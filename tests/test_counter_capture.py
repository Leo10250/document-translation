"""Counter capture regressions with a synthetic reader and UI Automation nodes."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

try:
    from PIL import Image
except ImportError as exc:
    raise unittest.SkipTest("Pillow required for counter capture tests") from exc

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "document-translation" / "scripts"))
import capture_pages as capture
from source_files import read_json, save_json
from windows_reader import DocumentCounter, parse_counter


class Reader:
    geometry = (0, 0, 200, 120)

    def __init__(self, *, jump=2, blank=False):
        self.position = 1
        self.total = 3
        self.turns = 0
        self.jump = jump
        self.blank = blank

    def reader_position(self):
        return self.position, self.total

    def grab(self):
        frame = Image.new("RGB", (200, 120), "white" if self.blank else "blue")
        frame.paste("orange" if self.position == 1 else "green", (100, 0, 200, 120))
        return frame

    def advance(self):
        self.turns += 1
        self.position += self.jump


class CounterCaptureTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.log = self.root / "capture.json"
        self.profile = {"layout": "fixture", "window_title": "Book", "region": [0, 0, 1, 1],
                        "window_size": [200, 120], "pages": [{"crop": [0.5, 0, 1, 1]}, {"crop": [0, 0, 0.5, 1]}]}
        self.profile_path = self.root / "profile.json"
        save_json(self.profile_path, self.profile)
        sleeper = patch.object(capture.time, "sleep")
        sleeper.start()
        self.addCleanup(sleeper.stop)

    def capture(self, reader):
        return capture.capture_counter(reader, self.profile, self.log, timeout=2)

    def test_counter_handoff_preserves_hash_and_checks_ambiguous_spread(self):
        reader = Reader()
        result = self.capture(reader)
        self.assertEqual(reader.turns, 1)
        self.assertTrue(result["rows"][1]["spread_review_required"])
        self.assertEqual(result["rows"][1]["changed_slots"], [0])
        self.assertEqual(self.capture(reader), result)
        self.assertEqual(reader.turns, 1)
        decisions = self.root / "review.json"
        output = self.root / "pages.json"
        view = {"reader_position": 3, "pages": [{"id": "pA", "crop": [0.5, 0, 1, 1]},
                                                {"id": "pB", "crop": [0, 0, 0.5, 1]}]}
        save_json(decisions, {"views": [view]})
        with self.assertRaisesRegex(ValueError, "repeated spread"):
            capture.counter_pages(self.log, self.profile_path, decisions, output)
        view["spread_review"] = "Both halves verified against the reader"
        save_json(decisions, {"views": [view]})
        self.assertEqual(capture.counter_pages(self.log, self.profile_path, decisions, output), 2)
        hashes = {page["image_sha256"] for page in read_json(output)["pages"]}
        self.assertEqual(hashes, {result["rows"][1]["image_sha256"]})
        (self.root / result["rows"][1]["image"]).write_bytes(b"changed source")
        with self.assertRaisesRegex(ValueError, "screenshot changed"):
            capture.counter_pages(self.log, self.profile_path, decisions, self.root / "bad.json")

    def test_counter_handoff_rejects_duplicate_or_unprotected_pixels(self):
        self.profile["pages"][0]["crop"][2] = 0.9
        save_json(self.profile_path, self.profile)
        self.capture(Reader(blank=True))
        for crops, message in [([[0, 0, .5, 1]] * 2, "overlap"),
                               ([[0, 0, 1, 1]], "protected"),
                               ([[0, 0, .001, 1]], "too small")]:
            with self.subTest(crops=crops):
                decisions, output = self.root / "review.json", self.root / f"{message}.json"
                pages = [{"id": f"p{i}", "crop": crop} for i, crop in enumerate(crops)]
                save_json(decisions, {"views": [{"reader_position": 1, "pages": pages}]})
                with self.assertRaisesRegex(ValueError, message):
                    capture.counter_pages(self.log, self.profile_path, decisions, output)
                self.assertFalse(output.exists())

    def test_blank_half_and_window_size(self):
        reader = Reader(blank=True)
        reader.geometry = (0, 0, 201, 120)
        with self.assertRaisesRegex(RuntimeError, "window size"):
            self.capture(reader)
        self.assertFalse(self.log.exists())
        reader.geometry = Reader.geometry
        self.assertFalse(self.capture(reader)["rows"][1]["spread_review_required"])

    def test_manual_turn_during_save_does_not_send_another_key(self):
        reader = Reader()
        def save_and_move(path, index):
            save_json(path, index)
            reader.position = 3
        with patch.object(capture, "save_json", side_effect=save_and_move):
            with self.assertRaisesRegex(RuntimeError, "moved during save"):
                self.capture(reader)
        self.assertEqual(reader.turns, 0)
        self.assertEqual(len(read_json(self.log)["rows"]), 1)
        self.assertTrue(self.capture(reader)["complete"])
        self.assertEqual(reader.turns, 0)

    def test_same_window_document_change_stops_counter(self):
        class Nodes:
            Length = 1
            CachedName = "1/3"
            url = "https://example.org/book/one"

            def ElementFromHandle(self, handle): return self
            def FindFirst(self, *args): return self
            def GetCurrentPropertyValue(self, *args): return self.url
            def FindAllBuildCache(self, *args): return self
            def GetElement(self, index): return self

        nodes = Nodes()
        counter = DocumentCounter.__new__(DocumentCounter)
        vars(counter).update(api=nodes, address_property=1, document=None, descendants=None, text=None,
                             cache=None, document_id=None)
        self.assertEqual(counter.read(1), (1, 3))
        nodes.url, nodes.CachedName = "https://example.org/book/two", "2/3"
        with self.assertRaisesRegex(RuntimeError, "document changed"):
            counter.read(1)
        with self.assertRaisesRegex(RuntimeError, "Multiple"):
            parse_counter(["1/3", "2/3"])

    def test_numeric_vote_handles_agreement_and_conflict(self):
        labels = capture.TesseractLabels("synthetic", [])
        for readings, mismatch in [([7], None), ([None, 7], None),
                                   ([8, 7, 7], None), ([8, 7, 8], [8, 7, 8])]:
            with self.subTest(readings=readings), patch.object(labels, "readings", return_value=iter(readings)):
                self.assertEqual(capture.label_mismatch(None, 7, labels), mismatch)
