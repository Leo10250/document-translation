"""Behavioral regressions for raw evidence, coverage, inspection and source revisions."""

from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

try:
    from PIL import Image
except ImportError as exc:
    raise unittest.SkipTest("Pillow required for source-stage tests") from exc

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "document-translation" / "scripts"))
import build_epub
import inspect_source
import ocr_images
from source_files import Page, digest, page_image, read_json, save_json
from source_text import parse_source, raw_outputs, refresh, save_source, source_document, validate_coverage
import translation_batch
import validate
import source_text
from ndl_fixtures import native


class NDLSourceTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.image = self.root / "spread.png"
        image = Image.new("RGB", (200, 120), "white")
        image.paste("blue", (140, 10, 180, 110))
        image.save(self.image)
        self.index = self.root / "capture-index.json"
        save_json(self.index, {"schema_version": 1, "pages": [
            {"id": "p00012", "image": self.image.name, "crop": [0.5, 0, 1, 1]},
            {"id": "p00013", "image": self.image.name, "crop": [0, 0, 0.5, 1]},
        ]})
        self.output = self.root / "ocr"
        self.imports = self.root / "native"
        self.lines = [{"text": "静かな朝だった。", "box": [70, 10, 85, 100], "order": 0},
                      {"text": "彼は嗚咽をこらえた。", "box": [45, 10, 60, 100], "order": 1}]

    def run_import(self, lines=None, blocks=()):
        for page in ("p00012", "p00013"):
            native(self.imports / page, lines=lines if lines is not None else self.lines, blocks=blocks)
        return ocr_images.batch(self.index, self.output, import_dir=self.imports)

    def map_path(self, page="p00012"):
        return self.output / "source" / f"{page}.json"

    def project(self):
        ledger = translation_batch.prepare([self.map_path()], root=self.root, unit="u01")
        response = translation_batch.batch_marker(ledger) + "\n[001]\n那是个安静的早晨。\n[002]\n他忍住了呜咽。"
        batch = translation_batch.checked_batch(ledger, response, root=self.root)
        batch_path = self.root / "reviewed" / "01.json"
        translation_batch.rebase_batch(batch, self.root, batch_path.parent)
        save_json(batch_path, batch)
        manifest = self.root / "manifest.json"
        save_json(manifest, {"schema_version": 1, "document": {"id": "test", "title": "测试",
                  "source_language": "ja", "target_language": "zh-Hans", "inventory_complete": True},
                  "units": [{"id": "u01", "kind": "text", "locator": "p12"}],
                  "batches": [{"id": "b01", "section": "c01", "title": "第一章", "path": "reviewed/01.json"}]})
        return ledger, batch_path, manifest

    def test_import_preserves_native_outputs_and_exact_line_coverage(self):
        rows = self.run_import()
        self.assertEqual([r["status"] for r in rows], ["imported", "imported"])
        doc = source_document(self.map_path())
        self.assertEqual(doc["coverage"], {"recognized": 2, "included": 2, "excluded": 0, "review": 0})
        self.assertEqual([p["text"] for p in doc["passages"]], [l["text"] for l in self.lines])
        self.assertEqual(doc["lines"][0]["bbox"], [170, 10, 185, 100])
        self.assertEqual(doc["provenance"]["configuration"], "unknown")
        self.assertFalse(rows[0]["visually_verified"])
        for ext in (".txt", ".json", ".xml"):
            self.assertEqual((self.map_path().parent / (doc["raw"] + ext)).read_bytes(), Path(f"{self.imports / 'p00012'}{ext}").read_bytes())

    def test_coverage_rejects_duplicate_or_dropped_mapping(self):
        self.run_import()
        doc = source_document(self.map_path())
        for passages in (doc["passages"][:1], doc["passages"] * 2):
            altered = deepcopy(doc)
            altered["passages"] = passages
            with self.assertRaisesRegex(ValueError, "coverage"):
                validate_coverage(altered)

    def test_native_triplet_missing_mismatched_or_malformed_is_not_complete(self):
        for variant in ("missing", "text", "xml", "dimensions"):
            with self.subTest(variant=variant):
                stem = native(self.imports / "p00012", lines=self.lines)
                if variant == "missing":
                    Path(f"{stem}.txt").unlink()
                elif variant == "text":
                    Path(f"{stem}.txt").write_text("wrong", encoding="utf-8")
                elif variant == "xml":
                    Path(f"{stem}.xml").write_text("<broken>", encoding="utf-8")
                else:
                    metadata = read_json(Path(f"{stem}.json"))
                    metadata["imginfo"]["img_width"] = 123
                    save_json(Path(f"{stem}.json"), metadata)
                with self.assertRaises((ValueError, OSError)):
                    raw_outputs(stem)

    def test_native_order_and_hierarchy_preserved_without_x_sort_or_paragraph_guessing(self):
        lines = [self.lines[1], self.lines[0]]
        self.run_import(lines=lines)
        doc = source_document(self.map_path())
        self.assertEqual([p["text"] for p in doc["passages"]], [line["text"] for line in self.lines])
        self.assertEqual(len(doc["passages"]), 2)
        self.assertTrue(all(line["textblock"] for line in doc["lines"]))

    def test_artwork_fallback_and_caption_are_reviewable_adjacent_prose_survives(self):
        lines = [self.lines[0], {"text": "あいう??", "box": [5, 10, 40, 100]},
                 {"text": "絵の説明", "box": [5, 102, 40, 115], "type": "キャプション"}]
        self.run_import(lines=lines, blocks=[{"type": "図版", "box": [0, 5, 42, 118]}])
        doc = source_document(self.map_path())
        self.assertEqual([line["status"] for line in doc["lines"]], ["included", "review", "review"])
        self.assertEqual(doc["passages"][2]["text"], "絵の説明")
        with self.assertRaisesRegex(ValueError, "review"):
            translation_batch.prepare([self.map_path()], root=self.root, unit="u01")
        # Known prose remains translatable while ambiguous artwork text waits.
        self.assertEqual(len(translation_batch.prepare([self.map_path()], root=self.root, unit="u01", last_block=1)["passages"]), 1)

    def test_ruby_locations_are_preserved_but_not_claimed_as_transcribed(self):
        self.run_import(blocks=[{"type": "ルビ", "box": [86, 10, 91, 100]}])
        doc = source_document(self.map_path())
        self.assertFalse(doc["ruby"][0]["transcribed"])
        self.assertIn(doc["lines"][0]["id"], doc["ruby"][0]["related_lines"])

    def test_lookup_spanning_lines_and_original_pixel_crop(self):
        self.run_import()
        doc = source_document(self.map_path())
        crop = inspect_source.evidence(self.map_path(), text="だった。彼は")
        self.assertEqual(len(crop["text"]), 2)
        with Image.open(crop["image"]) as image, Image.open(self.image) as original:
            self.assertEqual(image.tobytes(), original.crop(crop["bbox"]).tobytes())
        self.assertEqual({p["id"] for p in crop["text"]}, {l["id"] for l in doc["lines"]})

    def test_confirmed_correction_survives_cache_reuse_without_modifying_raw(self):
        self.run_import()
        doc = source_document(self.map_path())
        raw = (self.map_path().parent / (doc["raw"] + ".xml"))
        before = raw.read_bytes()
        line_id = doc["lines"][1]["id"]
        image = Path(inspect_source.evidence(self.map_path(), ids=[line_id])["image"])
        inspect_source.review_line(self.map_path(), line_id, after="彼女は嗚咽をこらえた。", reason="Verified screenshot", image=image)
        with patch.object(ocr_images, "run_engine", side_effect=AssertionError("unnecessary inference")):
            rows = ocr_images.batch(self.index, self.output, import_dir=self.imports)
        self.assertTrue(all(r["status"] == "cached" for r in rows))
        self.assertEqual(source_document(self.map_path())["passages"][1]["text"], "彼女は嗚咽をこらえた。")
        self.assertEqual(raw.read_bytes(), before)

    def test_source_correction_rejects_pending_and_marks_only_affected_accepted_block(self):
        self.run_import()
        ledger, batch, manifest = self.project()
        original_batch = batch.read_bytes()
        epub = self.root / "book.epub"
        build_epub.build(manifest, epub, allow_partial=False)
        original_epub = epub.read_bytes()
        doc = source_document(self.map_path())
        first_revision = doc["passages"][0]["revision"]
        line_id = doc["lines"][1]["id"]
        image = Path(inspect_source.evidence(self.map_path(), ids=[line_id])["image"])
        inspect_source.review_line(self.map_path(), line_id, after="彼女は嗚咽をこらえた。", reason="Visual correction", image=image)
        with self.assertRaisesRegex(ValueError, "Stale pending batch"):
            translation_batch.checked_batch(ledger, translation_batch.batch_marker(ledger)+"\n[001-002]\n旧稿", root=self.root)
        project = validate.read_project(manifest)
        self.assertFalse(project.complete)
        self.assertEqual([issue["block"] for issue in project.source_issues], [2])
        self.assertEqual(source_document(self.map_path())["passages"][0]["revision"], first_revision)
        self.assertEqual(batch.read_bytes(), original_batch)
        for partial in (True, False):
            with self.assertRaisesRegex(ValueError, "Source review required"):
                build_epub.build(manifest, epub, allow_partial=partial)
        self.assertEqual(epub.read_bytes(), original_epub)

    def test_changed_capture_and_stale_evidence_are_rejected(self):
        self.run_import()
        doc = source_document(self.map_path())
        line_id = doc["lines"][0]["id"]
        image = Path(inspect_source.evidence(self.map_path(), ids=[line_id])["image"])
        Image.new("RGB", (200, 120), "red").save(self.image)
        with self.assertRaisesRegex(ValueError, "Source capture changed"):
            inspect_source.review_line(self.map_path(), line_id, after="変更", reason="Review", image=image)
        ocr_images.batch(self.index, self.output, import_dir=self.imports)
        with self.assertRaisesRegex(ValueError, "Evidence does not match"):
            inspect_source.review_line(self.map_path(), line_id, after="変更", reason="Review", image=image)

    def test_cache_change_requires_revalidating_stored_correction(self):
        self.run_import()
        doc = source_document(self.map_path())
        line_id = doc["lines"][0]["id"]
        image = Path(inspect_source.evidence(self.map_path(), ids=[line_id])["image"])
        inspect_source.review_line(self.map_path(), line_id, after="変更した文。", reason="Review", image=image)
        changed = deepcopy(self.lines)
        changed[1]["text"] = "新しい認識結果。"
        self.run_import(lines=changed)
        new = source_document(self.map_path())
        self.assertIn(line_id, new["stale_reviews"])
        self.assertEqual(new["lines"][0]["status"], "review")
        self.assertEqual(new["lines"][0]["text"], self.lines[0]["text"])

    def test_full_spread_import_filters_logical_pages_and_flags_crossing_regions(self):
        # Use original stem rather than pre-cropped page names.
        native(self.imports / "spread", size=(200, 120), lines=[
            {"text": "右", "box": [170, 10, 185, 100]},
            {"text": "境界", "box": [95, 10, 105, 100]},
            {"text": "左", "box": [45, 10, 60, 100]},
        ], blocks=[{"type": "図版", "box": [20, 102, 180, 118]}])
        ocr_images.batch(self.index, self.output, import_dir=self.imports)
        right, left = source_document(self.map_path()), source_document(self.map_path("p00013"))
        self.assertEqual([line["status"] for line in right["lines"]], ["included", "review", "excluded"])
        self.assertEqual([line["status"] for line in left["lines"]], ["excluded", "review", "included"])
        self.assertEqual(right["figures"][0]["id"], left["figures"][0]["id"])
        with Image.open(self.map_path().parent / right["figures"][0]["image"]) as art:
            self.assertEqual(art.size, (160, 16))

    def test_empty_page_needs_explicit_visual_classification(self):
        self.run_import(lines=[])
        doc = source_document(self.map_path())
        self.assertTrue(any(i["blocking"] for i in doc["issues"]))
        image = Path(inspect_source.evidence(self.map_path(), full_page=True)["image"])
        inspect_source.review_page(self.map_path(), kind="blank", reason="Verified blank", image=image)
        self.assertFalse(any(i["blocking"] for i in source_document(self.map_path())["issues"]))

    def test_duplicate_lines_are_flagged_not_silently_deduplicated(self):
        self.run_import(lines=[self.lines[0], self.lines[0]])
        doc = source_document(self.map_path())
        self.assertEqual(doc["coverage"]["review"], 2)
        self.assertEqual(len(doc["passages"]), 2)

    def test_invalid_illustration_bounds_are_reported_and_not_cropped(self):
        self.run_import(blocks=[{"type": "図版", "box": [5, 5, 300, 100]}])
        doc = source_document(self.map_path())
        self.assertEqual(doc["figures"], [])
        self.assertTrue(any(i["code"] == "invalid_block" and i["blocking"] for i in doc["issues"]))

    def test_project_and_source_refs_survive_directory_move(self):
        self.run_import()
        _, _, manifest = self.project()
        moved = self.root / "moved"
        moved.mkdir()
        for name in ("ocr", "reviewed", "spread.png", "manifest.json"):
            shutil.move(str(self.root / name), str(moved / name))
        self.assertTrue(validate.read_project(moved / manifest.name).complete)

    def test_numeric_capture_import_is_independent_of_document_engine(self):
        scripts = Path(ocr_images.__file__).parent
        code = "import sys; sys.modules['ocr_images']=None; sys.path.insert(0,sys.argv[1]); import capture_pages; print('ok')"
        result = subprocess.run([sys.executable, "-B", "-c", code, str(scripts)], capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_normalized_projection_keeps_revision_checks_and_raw_text_is_rejected(self):
        self.run_import()
        ledger = translation_batch.prepare([self.map_path().with_suffix(".txt")], root=self.root, unit="u01")
        self.assertIn("passage", ledger["passages"][0]["source_ref"])
        with self.assertRaisesRegex(ValueError, "Normalize native OCR"):
            translation_batch.prepare([self.imports / "p00012.txt"], root=self.root, unit="u01")

    def test_invalid_detections_can_be_explicitly_excluded_with_page_evidence(self):
        self.run_import(lines=[self.lines[0], {"text": "?", "box": [120, 5, 130, 90]}],
                        blocks=[{"type": "図版", "box": [5, 5, 300, 100]}])
        doc = source_document(self.map_path())
        image = Path(inspect_source.evidence(self.map_path(), full_page=True)["image"])
        inspect_source.review_line(self.map_path(), doc["lines"][1]["id"], decision="excluded", reason="Outside source pixels", image=image)
        inspect_source.exclude_block(self.map_path(), "b0001", reason="Out-of-bounds false detection", image=image)
        new = source_document(self.map_path())
        self.assertEqual(new["coverage"], {"recognized": 2, "included": 1, "excluded": 1, "review": 0})
        self.assertFalse(any(issue["blocking"] for issue in new["issues"]))
        self.assertEqual(len(translation_batch.prepare([self.map_path()], root=self.root, unit="u01")["passages"]), 1)
        ocr_images.batch(self.index, self.output, import_dir=self.imports)
        self.assertFalse(any(issue["blocking"] for issue in source_document(self.map_path())["issues"]))

    def test_original_resolution_illustrations_can_be_repaired_reviewed_and_rejected(self):
        self.run_import(blocks=[{"type": "図版", "box": [0, 5, 40, 115]}])
        doc = source_document(self.map_path())
        figure = doc["figures"][0]
        art = self.map_path().parent / figure["image"]
        expected = art.read_bytes()
        art.write_bytes(b"broken")
        ocr_images.batch(self.index, self.output, import_dir=self.imports)
        self.assertEqual(art.read_bytes(), expected)
        image = Path(inspect_source.evidence(self.map_path(), full_page=True)["image"])
        result = inspect_source.review_figure(self.map_path(), figure["id"], reason="False positive", image=image, reject=True)
        self.assertEqual(result["status"], "rejected")
        ocr_images.batch(self.index, self.output, import_dir=self.imports)
        self.assertEqual(source_document(self.map_path())["figures"][0]["status"], "rejected")

    def test_missed_spread_art_can_be_recovered_and_persists(self):
        self.run_import()
        image = Path(inspect_source.evidence(self.map_path(), full_image=True)["image"])
        figure = inspect_source.review_figure(self.map_path(), "new", bounds=[20, 102, 180, 118], reason="Missed spread composition", image=image)
        self.assertTrue(figure["manual"])
        with Image.open(self.map_path().parent / figure["image"]) as art:
            self.assertEqual(art.size, (160, 16))
        ocr_images.batch(self.index, self.output, import_dir=self.imports)
        self.assertEqual(source_document(self.map_path())["figures"][0]["id"], figure["id"])

    def test_contact_sheet_preserves_original_spread_overview_and_source_bytes(self):
        original = self.image.read_bytes()
        result = inspect_source.contact_sheets(self.index, self.root / "overview")
        self.assertEqual((result["source_images"], result["logical_pages"]), (1, 2))
        with Image.open(result["sheets"][0]) as sheet:
            sheet.load()
            self.assertGreater(sheet.width, 0)
        self.assertEqual(self.image.read_bytes(), original)

    def test_manual_illustration_revalidation_persists_after_source_change(self):
        self.run_import()
        evidence = Path(inspect_source.evidence(self.map_path(), full_image=True)["image"])
        figure = inspect_source.review_figure(self.map_path(), "new", bounds=[20, 102, 180, 118], reason="Recovered art", image=evidence)
        Image.new("RGB", (200, 120), "red").save(self.image)
        ocr_images.batch(self.index, self.output, import_dir=self.imports)
        self.assertEqual(source_document(self.map_path())["figures"][0]["status"], "review_required")
        evidence = Path(inspect_source.evidence(self.map_path(), full_image=True)["image"])
        inspect_source.review_figure(self.map_path(), figure["id"], reason="Revalidated new capture", image=evidence)
        ocr_images.batch(self.index, self.output, import_dir=self.imports)
        self.assertEqual(source_document(self.map_path())["figures"][0]["status"], "accepted")

    def test_ambiguous_original_stem_import_is_rejected(self):
        second = self.root / "other" / "spread.png"
        second.parent.mkdir()
        shutil.copyfile(self.image, second)
        save_json(self.index, {"schema_version": 1, "pages": [
            {"id": "one", "image": str(self.image)}, {"id": "two", "image": str(second)}]})
        native(self.imports / "spread", size=(200, 120))
        rows = ocr_images.batch(self.index, self.output, import_dir=self.imports)
        self.assertTrue(all(row["status"] == "failed" and "Ambiguous" in row["detail"] for row in rows))

    def test_normalization_change_reuses_raw_cache(self):
        self.run_import()
        before = source_document(self.map_path())["raw"]
        with patch.object(source_text, "NORMALIZATION_VERSION", 2), patch.object(ocr_images, "run_engine", side_effect=AssertionError("inference")):
            rows = ocr_images.batch(self.index, self.output, import_dir=self.imports)
        self.assertTrue(all(row["status"] == "cached" for row in rows))
        doc = source_document(self.map_path())
        self.assertEqual(doc["normalization_version"], 2)
        self.assertEqual(doc["raw"], before)

    def test_damaged_raw_cache_is_not_accepted_or_overwritten(self):
        self.run_import()
        doc = source_document(self.map_path())
        old = self.map_path().parent / (doc["raw"] + ".xml")
        old.write_bytes(b"damaged raw")
        rows = ocr_images.batch(self.index, self.output, import_dir=self.imports)
        self.assertEqual([row["status"] for row in rows], ["imported", "cached"])
        self.assertEqual(old.read_bytes(), b"damaged raw")
        self.assertNotEqual(source_document(self.map_path())["raw"], doc["raw"])

    def test_directory_batch_loads_engine_once_for_both_uncached_pages(self):
        def engine(_python, inputs, results, **_kwargs):
            for file in inputs.glob("*.png"):
                native(results / file.stem, lines=self.lines)
            return {"returncode": 0, "detail": ""}
        with patch.object(ocr_images, "runtime_fingerprint", return_value={"version": "2.0.0"}), patch.object(ocr_images, "run_engine", side_effect=engine) as runner:
            rows = ocr_images.batch(self.index, self.output, batch_size=2)
        self.assertEqual(runner.call_count, 1)
        self.assertEqual([row["status"] for row in rows], ["recognized", "recognized"])

    def test_targeted_import_cli_succeeds_and_keeps_full_inventory_report(self):
        native(self.imports / "p00012", lines=self.lines)
        script = Path(ocr_images.__file__)
        result = subprocess.run([sys.executable, "-B", str(script), str(self.index), str(self.output),
                                 "--import-dir", str(self.imports), "--only", "p00012"], capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", errors="replace"))
        report = read_json(self.output / "ocr-results.json")
        self.assertEqual([r["status"] for r in report["pages"]], ["imported", "pending"])
        self.assertEqual(report["coverage"]["processed"], 1)

    def test_changed_reading_order_invalidates_accepted_source_order(self):
        self.run_import()
        _, _, manifest = self.project()
        changed = deepcopy(self.lines)
        changed[0]["order"], changed[1]["order"] = 1, 0
        self.run_import(lines=changed)
        self.assertTrue(validate.read_project(manifest).source_issues)

    def test_horizontal_ruby_association_is_preserved(self):
        self.run_import(lines=[{"text": "魔法の名前", "box": [10, 40, 90, 55]}],
                        blocks=[{"type": "ルビ", "box": [10, 30, 90, 38]}])
        doc = source_document(self.map_path())
        self.assertEqual(doc["ruby"][0]["related_lines"], [doc["lines"][0]["id"]])

    def test_cli_walkthrough_import_translation_export_then_source_correction(self):
        scripts = Path(ocr_images.__file__).parent
        def cli(script, *arguments, success=True):
            result = subprocess.run([sys.executable, "-B", str(scripts / script), *map(str, arguments)], capture_output=True, check=False)
            self.assertEqual(result.returncode == 0, success, result.stderr.decode("utf-8", errors="replace"))
            return result.stdout.decode("utf-8")
        for page in ("p00012", "p00013"):
            native(self.imports / page, lines=self.lines)
        cli("ocr_images.py", self.index, self.output, "--import-dir", self.imports)
        inspection = json.loads(cli("inspect_source.py", "show", self.map_path(), "--text", "彼は嗚咽"))
        ledger = self.root / "ledger.json"
        marker = cli("translation_batch.py", "prepare", ledger, "--unit", "u01", self.map_path()).splitlines()[0]
        draft = self.root / "draft.txt"
        draft.write_text(marker+"\n[001]\n那是个安静的早晨。\n[002]\n他忍住了呜咽。", encoding="utf-8")
        batch = self.root / "reviewed" / "01.json"
        cli("translation_batch.py", "commit", ledger, draft, batch)
        manifest = self.root / "manifest.json"
        save_json(manifest, {"schema_version": 1, "document": {"id": "cli-test", "title": "测试",
                  "source_language": "ja", "target_language": "zh-Hans", "inventory_complete": True},
                  "units": [{"id": "u01", "kind": "text", "locator": "p12"}],
                  "batches": [{"id": "b01", "section": "c01", "title": "第一章", "path": "reviewed/01.json"}]})
        epub = self.root / "book.epub"
        cli("build_epub.py", manifest, epub)
        cli("validate.py", manifest, "--epub", epub, "--require-complete")
        accepted, exported = batch.read_bytes(), epub.read_bytes()
        cli("inspect_source.py", "show", ledger, "--block", "002")
        cli("inspect_source.py", "correct", self.map_path(), "p00012-l0002", "--text", "彼女は嗚咽をこらえた。",
            "--reason", "Verified synthetic source correction", "--evidence", inspection["image"])
        result = json.loads(cli("validate.py", manifest, success=False))
        self.assertEqual(result["source_review_required"][0]["block"], 2)
        cli("build_epub.py", manifest, epub, "--allow-partial", success=False)
        cli("translation_batch.py", "commit", ledger, draft, self.root / "stale.json", success=False)
        self.assertEqual(batch.read_bytes(), accepted)
        self.assertEqual(epub.read_bytes(), exported)


if __name__ == "__main__":
    unittest.main()
