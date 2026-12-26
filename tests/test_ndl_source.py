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
import fidelity_review
import ocr_images
import source_screen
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
        save_json(self.root / "editorial.json", {"schema_version": 1, "glossary": {"entries": []},
                  "punctuation": {"ordinary_dialogue": ["「", "」"]}})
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
        save_json(manifest, {"schema_version": 1, "editorial_profile": "editorial.json",
                  "document": {"id": "test", "title": "测试",
                  "source_language": "ja", "target_language": "zh-Hans", "inventory_complete": True},
                  "units": [{"id": "u01", "kind": "text", "locator": "p12"}],
                  "batches": [{"id": "b01", "section": "c01", "title": "第一章", "path": "reviewed/01.json"}]})
        return ledger, batch_path, manifest

    def publish_review(self, manifest):
        directory = self.root / "receipt"
        packet_id = fidelity_review.prepare(manifest, "b01", directory)
        packet = read_json(directory / "source.json")
        fidelity_review.stage(manifest, directory, {
            "packet": packet_id, "checked": packet["group_order"],
            "screenshots": [page["id"] for page in packet["pages"]], "unresolved": [], "edits": [],
        })
        output = self.root / "published.json"
        fidelity_review.publish(manifest, output, [directory])
        return output

    def test_bundled_spread_preserves_order_pixels_and_draft_separation(self):
        self.run_import()
        pages = self.root / "originals"
        profile = self.root / "editorial.json"
        save_json(profile, {**read_json(profile), "register": "读者指定的译例"})
        context = self.root / "context.json"
        save_json(context, {"chapter": "夜明け"})
        marker = self.root / "ledger.json"
        prepare = [sys.executable, "-B", translation_batch.__file__, "prepare", marker,
                   "--unit", "u01", "--bundle", pages, "--rows", "--context", context,
                   "--editorial-profile", profile, self.map_path(), self.map_path("p00013")]
        task = json.loads(subprocess.check_output(prepare))
        self.assertIn("读者指定的译例", task["text"])
        self.assertIn("夜明け", task["text"])
        self.assertIn("004 彼は嗚咽をこらえた。", task["text"])
        self.assertEqual([Path(p).stem.split("-")[0] for p in task["images"]], ["p00012", "p00013"])
        for path, color in zip(task["images"], [(0, 0, 255), (255, 255, 255)]):
            with Image.open(path) as page:
                self.assertEqual(page.size, (100, 120))
                self.assertEqual(page.getpixel((50, 15)), color)
        response = self.root / "rows.txt"
        response.write_text(translation_batch.batch_marker(read_json(marker)) +
                            "\n001-002 清晨静悄悄的。他强忍着呜咽。\n003-004 原文重复。", encoding="utf-8")
        staged = self.root / "reviewed" / "b.json"
        subprocess.check_output([sys.executable, "-B", translation_batch.__file__, "commit",
                                 "--rows", marker, response, staged])
        _, _, manifest = self.project()
        data = read_json(manifest)
        data["batches"][0]["path"] = "reviewed/b.json"
        save_json(manifest, data)
        packet = self.root / "review" / "b01"
        command = [sys.executable, "-B", fidelity_review.__file__, "prepare", manifest,
                   "b01", packet, "--bundle", pages, "--context", context]
        source = json.loads(subprocess.check_output(command))
        self.assertEqual(source["images"], task["images"])
        self.assertEqual(source["text"], fidelity_review.preview(packet, compact=True))
        self.assertNotIn("读者指定的译例", str(source))
        self.assertNotIn("强忍", str(source))
        draft = fidelity_review.preview(packet, draft=True, compact=True)
        self.assertIn("读者指定的译例", draft)
        self.assertIn("强忍", draft)
        self.assertEqual(source, json.loads(subprocess.check_output(command)))
        self.image.write_bytes(b"stale")
        for cmd in (prepare, command):
            result = subprocess.run(cmd, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout)

    def test_targeted_zoom_resolves_alias_and_keeps_native_evidence(self):
        self.run_import()
        ledger = self.root / "ledger.json"
        save_json(ledger, translation_batch.prepare([self.map_path()], root=self.root, unit="u01"))
        command = [sys.executable, "-B", inspect_source.__file__, "show", ledger, "--block", "002"]
        native = json.loads(subprocess.check_output(command))
        path = Path(native["image"])
        image_bytes = path.read_bytes()
        sidecar = path.with_suffix(".json").read_bytes()
        result = json.loads(subprocess.check_output(command + ["--zoom", "3"]))
        view = Path(result.pop("zoom"))
        self.assertEqual(result, native)
        self.assertEqual(result["text"][0]["text"], self.lines[1]["text"])
        self.assertEqual(view.parent, path.parent / "display")
        self.assertFalse(view.with_suffix(".json").exists())
        with Image.open(view) as enlarged, Image.open(path) as crop:
            self.assertEqual(enlarged.size, (crop.width * 3, crop.height * 3))
            self.assertEqual(enlarged.resize(crop.size, Image.Resampling.NEAREST).tobytes(), crop.tobytes())
        self.assertEqual(path.read_bytes(), image_bytes)
        self.assertEqual(path.with_suffix(".json").read_bytes(), sidecar)
        for opts in (["--zoom", "5"], ["--full-page", "--zoom", "2"]):
            self.assertNotEqual(subprocess.run(command + opts, capture_output=True).returncode, 0)
        path.write_bytes(b"stale")
        with self.assertRaisesRegex(ValueError, "Crop changed"):
            inspect_source.zoom_view(native, 3)

    def test_bundle_flags_only_in_scope_wide_gaps_without_marking_a_break(self):
        lines = [{"text": f"第{i}列。", "box": [x, 10, x + 6, 100], "order": i}
                 for i, x in enumerate([90, 80, 70, 60, 30, 20, 10])]
        self.run_import(lines)
        source = self.map_path()
        for start, stop, expected in [(1, 7, "005"), (2, 5, "004"), (5, 7, "001"), (6, 7, None), (1, 4, None)]:
            ledger = self.root / f"ledger-{start}-{stop}.json"
            command = [sys.executable, "-B", translation_batch.__file__, "prepare", ledger,
                       "--unit", "u01", "--rows", "--first-block", str(start), "--last-block", str(stop),
                       "--bundle", self.root / "pages", source]
            view = json.loads(subprocess.check_output(command))["text"]
            self.assertEqual(read_json(ledger), translation_batch.prepare(
                [source], root=self.root, unit="u01", first_block=start, last_block=stop))
            self.assertNotIn("!break", view)
            self.assertEqual("check the previous batch" in view, start == 5)
            if expected:
                self.assertIn(f"wide gaps before {expected}", view)
            else:
                self.assertNotIn("wide gaps", view)
        ledger = read_json(self.root / "ledger-1-7.json")
        response = translation_batch.batch_marker(ledger) + "\n001-004 开头。\n005-007 后文。"
        batch = translation_batch.checked_batch(ledger, response, root=self.root, rows=True)
        save_json(self.root / "text.json", batch)
        manifest = self.root / "draft.json"
        save_json(manifest, {"batches": [{"id": "b1", "section": "s1", "title": "一", "path": "text.json"}]})
        review = json.loads(subprocess.check_output([
            sys.executable, "-B", fidelity_review.__file__, "prepare", manifest, "b1",
            self.root / "review", "--bundle", self.root / "pages"]))
        self.assertIn("wide gaps before p00012-l0005", review["text"])
        self.assertNotIn("后文。", review["text"])
        self.assertNotIn("wide gaps", (self.root / "review/source.json").read_text(encoding="utf-8"))

    def test_wide_gap_hint_needs_regular_vertical_body_columns(self):
        def gaps(boxes):
            lines = [{"id": str(i), "type": "本文", "bbox": box} for i, box in enumerate(boxes)]
            doc = {"lines": lines, "passages": [{"lines": [line["id"]], "id": line["id"]} for line in lines]}
            return inspect_source.wide_column_gaps(doc)

        columns = [[x, 10, x + 10, 100] for x in (150, 130, 110, 90, 50, 30, 10)]
        self.assertEqual(gaps(columns), [("3", "4")])
        self.assertEqual(gaps(columns[::-1]), [])
        self.assertEqual(gaps([[x, y, x + 80, y + 8] for x, y, _, _ in columns]), [])
        self.assertEqual(gaps(columns[:4]), [])
        self.assertEqual(gaps([None] * 7), [])
        self.assertEqual(gaps([[x, 10, x + 5, 95] for x in (200, 197, 180, 152, 90, 80, 61)]), [])

    def test_bundle_keeps_a_printed_divider_with_its_own_supplement_reference(self):
        self.run_import()
        supplement = self.root / "marker.txt"
        supplement.write_text("※", encoding="utf-8")
        ledger = self.root / "ledger.json"
        task = json.loads(subprocess.check_output([
            sys.executable, "-B", translation_batch.__file__, "prepare", ledger, "--unit", "u01",
            "--bundle", self.root / "pages", "--rows", supplement, self.map_path()]))
        self.assertEqual(len(task["images"]), 1)
        self.assertIn("001 ※", task["text"])
        data = read_json(ledger)
        response = translation_batch.batch_marker(data) + "\n001 ※\n002-003 清晨静悄悄的。他强忍着呜咽。"
        batch = translation_batch.checked_batch(data, response, root=self.root, rows=True)
        marker, prose = batch["units"][0]["blocks"]
        self.assertEqual(marker["target"], ["※"])
        self.assertEqual(marker["source_refs"][0]["file"], "marker.txt")
        self.assertEqual(len(prose["source_refs"]), 2)

    def test_margin_bundle_retains_complete_evidence_and_reuses_it_for_review(self):
        image = Image.new("RGB", (200, 120), "white")
        image.paste("black", (172, 12, 183, 107))
        image.save(self.image)
        self.run_import()
        _, _, manifest = self.project()
        pages = self.root / "pages"
        options = ["--bundle", pages, "--compact-margins"]
        draft = json.loads(subprocess.check_output([
            sys.executable, "-B", translation_batch.__file__, "prepare", self.root / "new.json",
            "--unit", "u01", *options, self.map_path()]))
        review = json.loads(subprocess.check_output([
            sys.executable, "-B", fidelity_review.__file__, "prepare", manifest, "b01",
            self.root / "packet", *options]))
        self.assertEqual(draft["margins"], review["margins"])
        self.assertEqual(draft["images"], review["images"])
        full = Path(review["margins"]["p00012"]["original"])
        self.assertEqual(list(pages.glob("*.png")), [full])
        self.assertTrue(full.with_suffix(".json").is_file())
        with Image.open(full) as original, Image.open(draft["images"][0]) as display:
            self.assertEqual(original.size, (100, 120))
            self.assertEqual(display.size, (64, 120))
            self.assertEqual(display.getpixel((36, 20)), (0, 0, 0))
        packet = read_json(self.root / "packet" / "source.json")
        self.assertEqual(packet["pages"][0]["image"], "spread.png")
        self.assertNotIn("view.png", json.dumps(packet))

    def test_replay_preserves_packet_dependencies_and_repairs_text_projection(self):
        self.run_import()
        ocr_images.batch(self.index, self.output, import_dir=self.imports)
        path = self.map_path()
        # A reviewer may have saved the same map with a different field order.
        path.write_bytes(json.dumps(read_json(path), ensure_ascii=False, sort_keys=True).encode('utf-8'))
        before = path.read_bytes()
        projection = path.with_suffix('.txt')
        plain = projection.read_bytes()
        projection.write_bytes(b'stale')
        _, _, manifest = self.project()
        directory = self.root / 'packet'
        packet_id = fidelity_review.prepare(manifest, 'b01', directory)
        with patch.object(ocr_images, 'save_json', wraps=save_json) as reports:
            result = ocr_images.batch(self.index, self.output, import_dir=self.imports)
        self.assertEqual(reports.call_count, 1)
        self.assertEqual(read_json(self.output / 'ocr-results.json')['pages'], result)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(projection.read_bytes(), plain)
        packet = read_json(directory / 'source.json')
        receipt = fidelity_review.stage(manifest, directory, dict(
            packet=packet_id, checked=packet['group_order'], screenshots=['p00012'], unresolved=[], edits=[]))
        self.assertEqual(receipt['edits'], [])
        # JSON true and 1 compare equal in Python, but are distinct map values.
        changed = read_json(path)
        changed['schema_version'] = True
        save_json(path, changed)
        ocr_images.batch(self.index, self.output, import_dir=self.imports)
        self.assertIs(type(read_json(path)['schema_version']), int)

    def test_source_status_summary_counts_only_current_maps_and_surfaces_failures(self):
        self.run_import()
        report = self.output / 'ocr-results.json'
        command = [sys.executable, '-B', inspect_source.__file__, 'status', str(report), '--summary']
        clean = json.loads(subprocess.check_output(command))
        self.assertEqual(clean['maps'], 2)
        self.assertEqual(clean['coverage']['included'], 4)
        self.assertEqual(clean['issues'], {'formatting_untrusted': 2})
        self.assertEqual(clean['pending'], {})
        # A stale report must not mask changes or replace actual line counts.
        data = read_json(report)
        data['pages'][0]['coverage']['included'] = 999
        data['pages'] += [{'id': 'p14', 'status': 'pending'}, {'id': 'p15', 'status': 'failed', 'detail': 'error'}]
        save_json(report, data)
        self.map_path('p00013').unlink()
        current = json.loads(subprocess.check_output(command))
        self.assertEqual(current['coverage']['included'], 2)
        pending = current['pending']
        self.assertEqual(pending['failed']['first'], {'id': 'p15', 'detail': 'error'})
        self.assertEqual(pending['pending']['first']['id'], 'p14')
        self.assertIn('p00013', pending['unavailable']['first']['source'])
        path = self.map_path()
        full = inspect_source.status(path)
        page = full['pages'][0]
        page['review'] = [{'id': 'a'}, {'id': 'b'}]
        page['stale_reviews'] = ['missing']
        page['issues'].append({'code': 'invalid_block', 'blocking': True})
        page['figures'] = [{'id': 'f1', 'status': 'accepted'}, {'id': 'f2', 'status': 'candidate'}]
        pending = inspect_source.status_summary(full)['pending']
        self.assertEqual(pending['lines']['count'], 2)
        self.assertEqual(pending['stale_reviews']['first']['id'], 'missing')
        self.assertEqual(pending['blocking_issues']['first']['code'], 'invalid_block')
        self.assertEqual(pending['figures']['first']['id'], 'f2')

    def test_prepare_optionally_enforces_screening_before_writing_a_ledger(self):
        self.run_import()
        source = self.map_path()
        cache = self.root/'screen'
        ledger = self.root/'gated-ledger.json'
        script = Path(translation_batch.__file__)
        command = [sys.executable, '-B', str(script), 'prepare', str(ledger), '--unit', 'u01',
                   '--screen-cache', str(cache), str(source.with_suffix('.txt'))]
        result = subprocess.run(command, capture_output=True, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'screening_cache_missing_or_stale', result.stderr)
        self.assertFalse(ledger.exists())
        self.assertEqual(len(translation_batch.prepare([source], root=self.root, unit='u01')['passages']), 2)
        digital = self.root/'original.txt'
        digital.write_text('静かな朝だった。', encoding='utf-8')
        self.assertEqual(len(translation_batch.prepare([digital], root=self.root, unit='u01',
                                                       screen_cache=cache)['passages']), 1)

        self.assertFalse(source_screen.screen([source], cache)['summary']['ready'])
        result = subprocess.run(command, capture_output=True, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'full_page_review_required', result.stderr)
        self.assertFalse(ledger.exists())
        evidence = Path(inspect_source.evidence(source, full_page=True)['image'])
        lines = source_document(source)['lines']
        decisions = [{'id': line['id'], 'reason': 'Checked full page', 'expected_text': line['text']} for line in lines]
        inspect_source.review_lines(source, decisions, image=evidence)
        result = subprocess.run(command, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))
        self.assertEqual(len(read_json(ledger)['passages']), 2)

    def test_expected_text_guards_queue_edits_and_preserves_atomic_group_review(self):
        self.run_import()
        path = self.map_path()
        first, second = source_document(path)['lines']
        full = Path(inspect_source.evidence(path, full_page=True)['image'])
        before = path.read_bytes()
        decisions = [{'id': first['id'], 'expected_text': first['text'], 'after': '確かな原文。', 'reason': 'Read first'},
                     {'id': second['id'], 'expected_text': first['text'], 'reason': 'Wrong line'}]
        with self.assertRaisesRegex(ValueError, 'Current text does not match'):
            inspect_source.review_lines(path, decisions, image=full)
        self.assertEqual(path.read_bytes(), before)
        inspect_source.review_line(path, first['id'], expected_text=first['text'], after='確かな原文。',
                                   reason='Read first', image=full)
        self.assertEqual(source_document(path)['lines'][0]['text'], '確かな原文。')
        with self.assertRaisesRegex(ValueError, 'Current text does not match'):
            inspect_source.review_line(path, first['id'], expected_text=first['text'], reason='Stale queue', image=full)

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

    def test_order_review_replays_with_text_review_and_invalidates_neighbors(self):
        self.run_import()
        path = self.map_path()
        original = source_document(path)
        ids = [line['id'] for line in original['lines']]
        image = Path(inspect_source.evidence(path, full_page=True)['image'])
        inspect_source.review_line(path, ids[0], after='訂正。', reason='Visible text', image=image)
        before = source_document(path)
        raw = path.parent / (before['raw'] + '.xml')
        raw_bytes = raw.read_bytes()
        inspect_source.review_order(path, ids[::-1], reason='Verified reading sequence', image=image)
        reordered = source_document(path)
        self.assertEqual([p['id'] for p in reordered['passages']], ids[::-1])
        self.assertNotEqual(before['passages'][0]['revision'], reordered['passages'][1]['revision'])
        self.run_import()
        replayed = source_document(path)
        self.assertEqual(replayed['passages'], reordered['passages'])
        self.assertEqual(replayed['passages'][1]['text'], '訂正。')
        self.assertEqual(raw.read_bytes(), raw_bytes)

    def test_order_review_rejects_invalid_permutations_and_partial_evidence(self):
        self.run_import()
        path = self.map_path()
        ids = [l['id'] for l in source_document(path)['lines']]
        image = Path(inspect_source.evidence(path, ids=[ids[0]])['image'])
        for sequence in (ids[:1], ids * 2, [ids[0], 'missing']):
            with self.assertRaisesRegex(ValueError, 'permutation'):
                inspect_source.review_order(path, sequence, reason='Review', image=image)
        with self.assertRaisesRegex(ValueError, 'contain'):
            inspect_source.review_order(path, ids[::-1], reason='Review', image=image)

    def test_order_review_stale_for_pixels_raw_lines_and_evidence(self):
        self.run_import()
        path = self.map_path()
        ids = [l['id'] for l in source_document(path)['lines']]
        image = Path(inspect_source.evidence(path, full_page=True)['image'])
        inspect_source.review_order(path, ids[::-1], reason='Review', image=image)
        doc = source_document(path)
        for mutation in ('pixels', 'raw', 'removed', 'text', 'duplicate'):
            changed = deepcopy(doc)
            if mutation == 'pixels': changed['source']['pixel_digest'] = 'changed'
            elif mutation == 'raw': changed['raw_key'] = 'changed'
            elif mutation == 'removed': changed['lines'].pop()
            elif mutation == 'text': changed['lines'][0]['raw_text'] = 'changed'
            else: changed['order_review']['ids'] = ids * 2
            self.assertTrue(any(i['code'] == 'stale_order_review' and i['blocking'] for i in refresh(changed)['issues']))
        image.write_bytes(b'changed')
        self.assertTrue(any(i['code'] == 'stale_order_evidence' for i in source_document(path)['issues']))

    def test_order_review_survives_project_relocation(self):
        self.run_import()
        path = self.map_path()
        ids = [l['id'] for l in source_document(path)['lines']]
        image = Path(inspect_source.evidence(path, full_page=True)['image'])
        inspect_source.review_order(path, ids[::-1], reason='Review', image=image)
        moved = self.root / 'relocated'
        moved.mkdir()
        for name in ('ocr', 'spread.png'):
            shutil.move(str(self.root/name), str(moved/name))
        doc = source_document(moved/'ocr/source/p00012.json')
        self.assertEqual([p['id'] for p in doc['passages']], ids[::-1])
        self.assertFalse(any(i.get('blocking') for i in doc['issues']))

    def bind_inventory(self, manifest, pages=('p00012', 'p00013')):
        raw = read_json(manifest)
        raw['source_inventory'] = {'index': 'capture-index.json', 'complete': True,
                                   'maps': [f'ocr/source/{p}.json' for p in pages]}
        save_json(manifest, raw)

    def test_global_inventory_detects_omitted_page_and_incomplete_terminal_scope(self):
        self.run_import()
        _, _, manifest = self.project()
        self.bind_inventory(manifest)
        project = validate.read_project(manifest)
        self.assertFalse(project.complete)
        self.assertEqual(len(project.scope_issues), 2)
        self.assertTrue(all('p00013' in str(i) for i in project.scope_issues))
        draft = read_json(manifest)
        draft["document"]["inventory_complete"] = False
        save_json(manifest, draft)
        published = self.publish_review(manifest)
        build_epub.build(published, self.root/'partial.epub', allow_partial=True)
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            build_epub.build(published, self.root/'full.epub', allow_partial=False)
        self.bind_inventory(manifest, pages=('p00012',))
        self.assertTrue(any('map' in str(i) for i in validate.read_project(manifest).scope_issues))

    def test_global_inventory_matches_actual_refs_not_declarations(self):
        self.run_import()
        _, batch_path, manifest = self.project()
        # Bind a legitimate one-page source scope with its own index.
        index = read_json(self.index)
        index['pages'] = index['pages'][:1]
        save_json(self.index, index)
        self.bind_inventory(manifest, pages=('p00012',))
        self.assertEqual(validate.read_project(manifest).source_scope, 'complete')
        original = read_json(batch_path)
        for mutation in ('omission', 'duplicate', 'reorder', 'extra_location', 'source_text'):
            batch = deepcopy(original)
            blocks = batch['units'][0]['blocks']
            if mutation == 'omission': blocks.pop()
            elif mutation == 'duplicate': blocks.append(deepcopy(blocks[0]))
            elif mutation == 'reorder': blocks.reverse()
            elif mutation == 'source_text': blocks[0]['source'][0] = 'Invented source'
            else: batch['coverage']['locations'].append(deepcopy(batch['coverage']['locations'][0]))
            save_json(batch_path, batch)
            project = validate.read_project(manifest)
            self.assertFalse(project.complete, mutation)
            self.assertTrue(project.scope_issues, mutation)
            with self.assertRaisesRegex(ValueError, 'inventory integrity'):
                build_epub.build(manifest, self.root/'invalid-preview.epub', allow_partial=True)
        save_json(batch_path, original)
        raw = read_json(manifest)
        raw['source_inventory']['complete'] = False
        save_json(manifest, raw)
        self.assertFalse(validate.read_project(manifest).complete)
        raw['source_inventory']['index'] = 'missing-index.json'; save_json(manifest,raw)
        with self.assertRaisesRegex(ValueError, 'inventory integrity'):
            build_epub.build(manifest,self.root/'missing-index.epub',allow_partial=True)

    def test_source_map_and_projection_share_reference_identity(self):
        self.run_import()
        path = self.map_path()
        with self.assertRaisesRegex(ValueError, "Duplicate source reference"):
            translation_batch.prepare([path, path.with_suffix(".txt")], root=self.root, unit="u01")
        ledger = translation_batch.prepare([path], root=self.root, unit="u01")
        duplicate = dict(ledger["passages"][0], file="alternate.txt", block=3)
        ledger["passages"].append(duplicate)
        with self.assertRaisesRegex(ValueError, "Duplicate source reference"):
            translation_batch.checked_batch(ledger, "", root=self.root)

    def test_global_inventory_rejects_out_of_order_skips(self):
        self.run_import()
        _, batch_path, manifest = self.project()
        index = read_json(self.index)
        index['pages'] = index['pages'][:1]
        save_json(self.index, index)
        self.bind_inventory(manifest, pages=('p00012',))
        ledger = translation_batch.prepare([self.map_path()], root=batch_path.parent, unit='u01')
        response = translation_batch.batch_marker(ledger) + '\n[001]\n!skip Running header\n[002]\n他忍住了呜咽。'
        batch = translation_batch.checked_batch(ledger, response, root=batch_path.parent)
        save_json(batch_path, batch)
        self.assertEqual(validate.read_project(manifest).source_scope, 'complete')
        groups = batch['coverage']['groups']
        groups[0], groups[1] = dict(groups[1], first='001', last='001'), dict(groups[0], first='002', last='002')
        batch['coverage']['locations'].reverse()
        save_json(batch_path, batch)
        self.assertTrue(any('reading order' in issue['reason'] and issue['blocking']
                            for issue in validate.read_project(manifest).scope_issues))

    def test_global_inventory_accepts_merges_splits_skips_and_supplements(self):
        self.run_import()
        _, batch_path, manifest = self.project()
        index = read_json(self.index); index['pages'] = index['pages'][:1]; save_json(self.index, index)
        supplement = self.root/'manual.txt'
        supplement.write_text('Manual source supplement', encoding='utf-8')
        ledger = translation_batch.prepare([self.map_path(), supplement], root=batch_path.parent, unit='u01')
        response = translation_batch.batch_marker(ledger)+'\n[001]\n!skip Reviewed running header\n[002-003]\n第一段。\n\n第二段。'
        batch = translation_batch.checked_batch(ledger, response, root=batch_path.parent)
        save_json(batch_path, batch)
        self.bind_inventory(manifest, pages=('p00012',))
        raw = read_json(manifest); raw['source_inventory']['supplements'] = ['manual.txt']; save_json(manifest, raw)
        project = validate.read_project(manifest)
        self.assertEqual(project.scope_issues, [])
        self.assertFalse(project.complete)
        self.assertEqual(project.checkpoint()['source_scope'], 'complete')

    def test_legacy_status_does_not_claim_global_source_audit(self):
        self.run_import()
        _, _, manifest = self.project()
        project = validate.read_project(manifest)
        self.assertFalse(project.complete)
        self.assertEqual(project.checkpoint()['source_scope'], 'legacy-unbound')

    def test_group_review_is_atomic_and_keeps_individual_evidence(self):
        self.run_import()
        path = self.map_path()
        ids = [l['id'] for l in source_document(path)['lines']]
        image = Path(inspect_source.evidence(path, full_page=True)['image'])
        decisions = [{'id': key, 'reason': 'Individually read in shared evidence', 'after': f'確認{i}。'} for i, key in enumerate(ids)]
        before = path.read_bytes()
        with self.assertRaisesRegex(ValueError, 'empty'):
            inspect_source.review_lines(path, [decisions[0], {**decisions[1], 'after': ''}], image=image)
        self.assertEqual(path.read_bytes(), before)
        with patch.object(inspect_source, 'save_source', wraps=inspect_source.save_source) as save:
            inspect_source.review_lines(path, decisions, image=image)
        self.assertEqual(save.call_count, 1)
        doc = source_document(path)
        self.assertEqual(set(doc['reviews']), set(ids))
        self.assertTrue(all(r['evidence_sha256'] for r in doc['reviews'].values()))
        self.run_import()
        self.assertEqual([p['text'] for p in source_document(path)['passages']], ['確認0。', '確認1。'])
        for bad in (decisions * 17, [decisions[0], {**decisions[1], 'decision': 'excluded'}]):
            with self.assertRaises(ValueError): inspect_source.review_lines(path, bad, image=image)

    def test_global_inventory_reconciles_accepted_artwork_and_exact_bytes(self):
        self.run_import(blocks=[{'type': '図版', 'box': [0,5,40,115]}])
        path = self.map_path()
        art = source_document(path)['figures'][0]
        image = Path(inspect_source.evidence(path, full_page=True)['image'])
        art = inspect_source.review_figure(path, art['id'], reason='Viewed art', image=image)
        _, batch_path, manifest = self.project()
        index = read_json(self.index); index['pages'] = index['pages'][:1]; save_json(self.index, index)
        self.bind_inventory(manifest, pages=('p00012',))
        raw = read_json(manifest)
        raw['figures'] = [{'id':'art', 'unit':'u01', 'path': 'ocr/source/'+art['image'], 'alt':'Illustration',
                           'source_ref': {'file':'ocr/source/p00012.json', 'figure':art['id']}}]
        # Manifest paths are normalized project-relative paths.
        raw['figures'][0]['path'] = (path.parent/art['image']).resolve().relative_to(self.root).as_posix()
        save_json(manifest, raw)
        batch = read_json(batch_path); batch['units'][0]['blocks'].append({'figure':'art'}); save_json(batch_path,batch)
        self.assertEqual(validate.read_project(manifest).source_scope, 'complete')
        duplicate = deepcopy(raw)
        duplicate["figures"].append(dict(raw["figures"][0], id="art2"))
        duplicate["document"]["inventory_complete"] = False
        save_json(manifest, duplicate)
        batch['units'][0]['blocks'].append({'figure': 'art2'})
        save_json(batch_path, batch)
        with self.assertRaisesRegex(ValueError, 'artwork duplicated'):
            build_epub.build(manifest, self.root / "duplicate-art.epub", allow_partial=True)
        batch['units'][0]['blocks'].pop()
        save_json(batch_path, batch)
        save_json(manifest, raw)
        accepted_file = path.parent/art['image']
        original_bytes = accepted_file.read_bytes()
        Image.new('RGB',(40,110),'red').save(accepted_file)
        self.assertTrue(any('bytes changed' in i['reason'] for i in validate.read_project(manifest).scope_issues))
        accepted_file.write_bytes(original_bytes)
        # A separately named, valid PNG with changed pixels must fail the source-art audit.
        altered = self.root/'other.png'; Image.new('RGB',(40,110),'red').save(altered)
        raw['figures'][0]['path'] = 'other.png'; save_json(manifest,raw)
        self.assertTrue(any('artwork' in i['reason'] for i in validate.read_project(manifest).scope_issues))
        raw.pop('figures'); save_json(manifest,raw)
        batch['units'][0]['blocks'].pop(); save_json(batch_path,batch)
        self.assertTrue(any('artwork missing' in i['reason'] for i in validate.read_project(manifest).scope_issues))

    def test_source_correction_rejects_pending_and_marks_only_affected_accepted_block(self):
        self.run_import()
        ledger, batch, manifest = self.project()
        original_batch = batch.read_bytes()
        epub = self.root / "book.epub"
        manifest = self.publish_review(manifest)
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

    def test_orphaned_review_can_be_retired_with_current_evidence(self):
        self.run_import()
        path = self.map_path()
        proof = Path(inspect_source.evidence(path, full_page=True)["image"])
        key = "p00012-l0002"
        inspect_source.review_line(path, key, reason="Confirmed", image=proof)
        self.run_import(lines=self.lines[:1])
        with self.assertRaisesRegex(ValueError, "structural issues"):
            translation_batch.prepare([path], root=self.root, unit="u01")
        with self.assertRaisesRegex(ValueError, "still present"):
            inspect_source.retire_review(path, "p00012-l0001", reason="Still present", image=proof)
        inspect_source.retire_review(path, key, reason="Detection was retired after full-page review", image=proof)
        self.run_import(lines=self.lines[:1])
        self.assertEqual(read_json(path)["retired_reviews"][0]["id"], key)
        self.assertEqual(len(translation_batch.prepare([path], root=self.root, unit="u01")["passages"]), 1)

    def test_full_page_transcript_can_be_reviewed_and_exported(self):
        self.run_import(lines=[])
        path = self.map_path()
        proof = Path(inspect_source.evidence(path, full_page=True)["image"])
        transcript = self.root / "transcript.txt"
        transcript.write_text("手で読んだ。", encoding="utf8")
        inspect_source.review_page(path, kind="text", reason="Manually read the full page",
                                   image=proof, supplement=transcript)
        self.assertTrue(source_screen.screen([path], self.root / "cache")["summary"]["ready"])
        index = read_json(self.index)
        index["pages"] = index["pages"][:1]
        save_json(self.index, index)
        ledger = translation_batch.prepare([transcript], root=self.root, unit="u01")
        batch = translation_batch.checked_batch(ledger, translation_batch.batch_marker(ledger)
                                                + "\n[001]\n手动读出的文字。", root=self.root)
        save_json(self.root / "batch.json", batch)
        manifest = self.root / "manifest.json"
        save_json(manifest, {
            "schema_version": 1, "document": {"id": "book", "title": "书", "source_language": "ja",
                "target_language": "zh-Hans", "inventory_complete": True},
            "editorial_profile": "editorial.json",
            "source_inventory": {"index": self.index.name, "maps": ["ocr/source/p00012.json"],
                                 "supplements": [transcript.name], "complete": True},
            "units": [{"id": "u01", "kind": "text", "locator": "p12"}],
            "batches": [{"id": "b01", "section": "c01", "title": "章", "path": "batch.json"}],
        })
        folder = self.root / "receipt"
        with self.assertRaisesRegex(ValueError, "source-page"):
            fidelity_review.prepare(manifest, "b01", folder)
        packet = fidelity_review.prepare(manifest, "b01", folder, source_pages=[path])
        fidelity_review.stage(manifest, folder, {"packet": packet, "checked": ["u01:1"],
                                           "screenshots": ["p00012"], "unresolved": [], "edits": []})
        output = self.root / "published.json"
        fidelity_review.publish(manifest, output, [folder])
        self.assertTrue(build_epub.build(output, self.root / "book.epub", allow_partial=False).complete)
        transcript.write_text("変更。", encoding="utf8")
        self.assertTrue(any(issue["blocking"] for issue in validate.read_project(output).scope_issues))
        self.assertFalse(source_screen.screen([path], self.root / "cache", cached_only=True)["summary"]["ready"])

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
        for name in ("ocr", "reviewed", "spread.png", "manifest.json", "editorial.json"):
            shutil.move(str(self.root / name), str(moved / name))
        self.assertFalse(validate.read_project(moved / manifest.name).source_issues)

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

    def test_evidence_must_list_the_line_even_when_its_box_fits(self):
        self.run_import(lines=self.lines[:1])
        path = self.map_path()
        image = Path(inspect_source.evidence(path, full_page=True)["image"])
        self.run_import()
        key = "p00012-l0002"
        with self.assertRaisesRegex(ValueError, "current source line"):
            inspect_source.review_line(path, key, image=image, reason="Unlisted line")
        renewed = Path(inspect_source.evidence(path, full_page=True)["image"])
        inspect_source.review_line(path, key, image=renewed, reason="Verified new line")
        self.assertFalse(source_document(path)["stale_reviews"])

    def test_pages_cli_returns_ordered_verified_images_and_repairs_stale_crops(self):
        self.run_import()
        paths = [self.map_path(page) for page in ('p00013', 'p00012')]
        command = [sys.executable, '-B', inspect_source.__file__, 'pages', *map(str, paths)]
        result = json.loads(subprocess.check_output(command, encoding='utf-8'))
        self.assertEqual([r['page'] for r in result], [p.stem for p in paths])
        image = Path(result[0]['image'])
        original = image.read_bytes()
        with patch.object(inspect_source, 'save_atomic', side_effect=AssertionError('rewrote valid evidence')):
            record = inspect_source.evidence(paths[0], full_page=True)
        self.assertEqual(record['image'], str(image))
        # Even a matching sidecar file hash cannot turn the other page into this one.
        image.write_bytes(Path(result[1]['image']).read_bytes())
        record['evidence_sha256'] = inspect_source.file_digest(image)
        save_json(image.with_suffix('.json'), record)
        self.assertEqual(json.loads(subprocess.check_output(command, encoding='utf-8')), result)
        self.assertEqual(image.read_bytes(), original)
        Image.new('RGB', (200, 120), 'red').save(self.image)
        with self.assertRaisesRegex(ValueError, 'capture changed'):
            inspect_source.evidence(paths[0], full_page=True)

    def test_old_line_crop_cannot_review_moved_ocr_line(self):
        self.run_import()
        path = self.map_path()
        key = "p00012-l0001"
        old = Path(inspect_source.evidence(path, ids=[key])["image"])
        full = Path(inspect_source.evidence(path, full_page=True)["image"])
        self.run_import(lines=[{**self.lines[0], "box": [5, 10, 18, 100]}, self.lines[1]])
        before = path.read_bytes()
        with self.assertRaisesRegex(ValueError, "current source line"):
            inspect_source.review_line(path, key, image=old, reason="Old location")
        self.assertEqual(path.read_bytes(), before)
        accepted = inspect_source.review_line(path, key, image=full, reason="Current location")
        # Simulate loading a decision made before evidence rectangles were checked.
        accepted["reviews"][key]["evidence"] = str(old.relative_to(path.parent))
        from source_files import file_digest
        accepted["reviews"][key]["evidence_sha256"] = file_digest(old)
        save_source(path, accepted)
        with self.assertRaisesRegex(ValueError, "structural issues"):
            translation_batch.prepare([path], root=self.root, unit="u01")
        self.assertFalse(source_screen.screen([path], self.root / "cache")["summary"]["ready"])

    def test_spread_art_is_bound_to_reviewed_rectangle(self):
        self.run_import()
        path = self.map_path()
        evidence = Path(inspect_source.evidence(path, full_image=True)["image"])
        art = inspect_source.review_figure(path, "new", bounds=[10, 5, 195, 110], reason="Spread", image=evidence)
        asset = path.parent / art["image"]
        before = asset.read_bytes()
        with Image.open(self.image) as original:
            updated = original.convert("RGB")
        updated.putpixel((4, 40), (255, 0, 0))
        updated.save(self.image)
        self.run_import()
        self.assertEqual(source_document(path)["figures"][0]["status"], "accepted")
        updated.putpixel((20, 40), (255, 0, 0))
        updated.save(self.image)
        self.run_import()
        self.assertEqual(source_document(path)["figures"][0]["status"], "review_required")
        self.assertEqual(asset.read_bytes(), before)
        evidence = Path(inspect_source.evidence(path, full_image=True)["image"])
        renewed = inspect_source.review_figure(path, art["id"], reason="Reviewed changed spread", image=evidence)
        self.assertNotEqual(renewed["image"], art["image"])
        self.assertEqual(asset.read_bytes(), before)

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

    def test_raw_directory_publish_retries_only_transient_windows_denials(self):
        replace = Path.replace
        attempts = []
        denied = PermissionError("Directory temporarily locked")
        denied.winerror = 5

        def replace_locked(path, destination):
            if path.name == "result":
                attempts.append(destination)
                if len(attempts) == 1 or destination.name.startswith("p00013-"):
                    raise denied
            return replace(path, destination)

        with patch.object(Path, "replace", replace_locked), patch.object(ocr_images.time, "sleep"):
            rows = self.run_import()
        self.assertEqual([row["status"] for row in rows], ["imported", "failed"])
        self.assertEqual(attempts[0], attempts[1])
        self.assertLessEqual(len(attempts), 6)
        self.assertFalse(attempts[-1].exists())
        self.assertEqual([row["status"] for row in self.run_import()], ["cached", "imported"])

    def test_capture_hash_is_checked_before_ocr_and_bound_export(self):
        self.run_import()
        _, _, manifest = self.project()
        self.bind_inventory(manifest)
        index = read_json(self.index)
        from source_files import file_digest
        index["pages"][0]["image_sha256"] = file_digest(self.image)
        save_json(self.index, index)
        before = self.map_path().read_bytes()
        Image.new("RGB", (200, 120), "red").save(self.image)
        rows = self.run_import()
        self.assertTrue(all(row["status"] == "failed" and "capture bytes changed" in row["detail"] for row in rows))
        self.assertEqual(before, self.map_path().read_bytes())
        for partial in (False, True):
            with self.assertRaisesRegex(ValueError, "source capture changed"):
                build_epub.build(manifest, self.root / "bad.epub", allow_partial=partial)
        fresh = self.root / "fresh"
        rows = ocr_images.batch(self.index, fresh, import_dir=self.imports)
        self.assertTrue(all(row["status"] == "failed" for row in rows))
        self.assertFalse((fresh / "source").exists())
        # Simulate maps regenerated by an older or otherwise unbound ingestion path.
        unbound = self.root / "unbound.json"
        del index["pages"][0]["image_sha256"]
        save_json(unbound, index)
        ocr_images.batch(unbound, self.output, import_dir=self.imports)
        _, _, manifest = self.project()
        self.bind_inventory(manifest)
        self.assertFalse(validate.read_project(manifest).source_issues)
        for partial in (False, True):
            with self.assertRaisesRegex(ValueError, "capture bytes changed"):
                build_epub.build(manifest, self.root / "bad.epub", allow_partial=partial)

    def test_page_id_and_original_stem_collision_is_rejected(self):
        other = self.root / "p00012.png"
        Image.new("RGB", (200, 120), "blue").save(other)
        pages = [{"id": "p00012", "image": self.image.name, "crop": [0.5, 0, 1, 1]},
                 {"id": "p00013", "image": other.name, "crop": [0.5, 0, 1, 1]}]
        native(self.imports / "p00012", size=(200, 120))
        for order in (pages, pages[::-1]):
            save_json(self.index, {"schema_version": 1, "pages": order})
            for only in (None, ["p00013"]):
                rows = ocr_images.batch(self.index, self.output, import_dir=self.imports, only=only)
                selected = [row for row in rows if only is None or row["id"] in only]
                self.assertTrue(all("Ambiguous" in row["detail"] for row in selected))

    def test_targeted_cached_run_persists_trailing_stale_rows(self):
        self.run_import()
        index = read_json(self.index)
        index["pages"][1]["crop"] = [0, 0, 0.4, 1]
        save_json(self.index, index)
        rows = ocr_images.batch(self.index, self.output, import_dir=self.imports, only=["p00012"])
        report = self.output / "ocr-results.json"
        self.assertEqual(read_json(report)["pages"], rows)
        self.assertEqual(read_json(report)["coverage"]["processed"], 1)
        self.assertEqual(inspect_source.status(report)["processing_failures"][0]["status"], "stale")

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

    def test_adjacent_text_pages_share_a_decode_but_check_the_actual_bytes(self):
        with patch.object(Image, "open", wraps=Image.open) as opened:
            self.run_import()
        self.assertEqual(opened.call_count, 1)
        right, left = [read_json(self.map_path(page))["source"] for page in ("p00012", "p00013")]
        self.assertNotEqual(right["pixel_digest"], left["pixel_digest"])
        cache = {}
        page = Page("p1", self.image, "text", [0.5, 0, 1, 1])
        first, identity = page_image(page, frame_cache=cache)
        first.close()
        second, same = page_image(page, frame_cache=cache)
        self.assertEqual(identity, same)
        self.assertEqual(second.getpixel((50, 50)), (0, 0, 255))
        second.close()
        Image.new("RGB", (200, 120), "red").save(self.image)
        protected = Page("p2", self.image, "text", [0, 0, 0.5, 1], identity["image_sha256"])
        with self.assertRaisesRegex(ValueError, "capture bytes changed"):
            page_image(protected, frame_cache=cache)
        fresh, changed = page_image(page, frame_cache=cache)
        self.assertEqual(fresh.getpixel((50, 50)), (255, 0, 0))
        self.assertNotEqual(changed["image_sha256"], identity["image_sha256"])
        self.assertEqual(len(cache), 1)

    def test_changed_spread_during_inference_cannot_publish_text_maps(self):
        def engine(_python, inputs, results, **_kwargs):
            for file in inputs.glob("*.png"):
                native(results / file.stem, lines=self.lines)
            Image.new("RGB", (200, 120), "red").save(self.image)
            return {"returncode": 0, "detail": ""}
        with patch.object(ocr_images, "runtime_fingerprint", return_value={"version": "2.0.0"}), \
                patch.object(ocr_images, "run_engine", side_effect=engine):
            rows = ocr_images.batch(self.index, self.output)
        self.assertEqual([r["status"] for r in rows], ["failed", "failed"])
        self.assertTrue(all("changed during OCR" in r["detail"] for r in rows))
        self.assertFalse(any(self.map_path(p["id"]).exists() for p in rows))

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

    def test_horizontal_hint_reuses_raw_screen_but_follows_current_text(self):
        sentence = '港の古い切符売り場には、藍色の小旗が六本並ぶ。'
        lines = [{'text': sentence, 'box': [4, 5 + i * 16, 96, 9 + i * 16], 'order': i}
                 for i in range(5)]
        lines[3]['text'] = '港の古い切符売り場には。'
        lines[4]['text'] = 'OPEN'
        self.run_import(lines=lines)
        path = self.map_path()
        cache = self.root / 'cache'
        original = source_screen.screen([path], cache)
        self.assertFalse(original['summary']['ready'])
        alert, = original['attention']
        self.assertEqual(alert['reason'], 'full_page_review_required')
        self.assertEqual(alert['short_rows'], ['p00012-l0004'])
        crop = inspect_source.evidence(path, full_page=True)
        inspect_source.review_line(path, 'p00012-l0004', after=sentence, image=Path(crop['image']),
                                   reason='Synthetic recovered clause', expected_text=lines[3]['text'])
        current = source_screen.screen([path], cache, cached_only=True)
        self.assertEqual(current['summary']['cached_pages'], 1)
        self.assertFalse(current['summary']['ready'])
        self.assertNotIn('short_rows', current['attention'][0])
        self.assertEqual(current['attention'][0]['reason'], 'full_page_review_required')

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
        save_json(manifest, {"schema_version": 1, "editorial_profile": "editorial.json",
                  "document": {"id": "cli-test", "title": "测试",
                  "source_language": "ja", "target_language": "zh-Hans", "inventory_complete": True},
                  "units": [{"id": "u01", "kind": "text", "locator": "p12"}],
                  "batches": [{"id": "b01", "section": "c01", "title": "第一章", "path": "reviewed/01.json"}]})
        epub = self.root / "book.epub"
        manifest = self.publish_review(manifest)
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
