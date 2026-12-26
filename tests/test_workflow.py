"""Exercise the portable checkpoint and EPUB commands on synthetic material."""

import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile


SCRIPTS = Path(__file__).resolve().parents[1] / "document-translation" / "scripts"
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAABAAAAAKCAIAAAAy3EnL"
    "AAAAF0lEQVR4nGO0yexhIAUwkaR6VMOg0QAAWkQBRcXphQIAAAAASUVORK5CYII="
)
HTML = "{http://www.w3.org/1999/xhtml}"


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "مشروع sample"
        (self.root / "reviewed").mkdir(parents=True)
        (self.root / "images").mkdir()
        (self.root / "images" / "river.png").write_bytes(PNG)
        self.first = [
            {
                "id": "u01",
                "blocks": [
                    {"source": ["The river < rose & spilled over."], "target": ["ارتفع النهر.", "وفاض."]},
                    {"figure": "river"},
                    {"break": True},
                ],
            },
            {"id": "u02", "blocks": []},
        ]
        self.second = [{"id": "u03", "blocks": [{"source": ["The rain stopped."], "target": ["توقف المطر."]}]}]
        self.manifest = {
            "schema_version": 1,
            "editorial_profile": "editorial.json",
            "document": {
                "id": "river-notes",
                "title": "ملاحظات النهر",
                "source_language": "en",
                "target_language": "ar",
                "direction": "rtl",
                "page_progression": "rtl",
                "toc_label": "المحتويات",
                "partial_label": "ترجمة جزئية",
                "inventory_complete": True,
            },
            "units": [
                {"id": "u01", "kind": "text", "locator": "Initial layout, page 5 through paragraph 2"},
                {"id": "u02", "kind": "blank", "locator": "Initial layout, blank page 6"},
                {"id": "u03", "kind": "text", "locator": "Second layout, page 3 after the rain anchor"},
            ],
            "figures": [
                {
                    "id": "river",
                    "unit": "u01",
                    "path": "images/river.png",
                    "alt": 'نهر "واسع"',
                    "caption": ["النهر قبل المطر."],
                },
            ],
            "batches": [{"id": "b01", "section": "chapter-1", "title": "النهر", "path": "reviewed/b01.json"}],
        }
        self.write_json("editorial.json", {"schema_version": 1, "glossary": {"entries": []},
                                           "punctuation": {"ordinary_dialogue": ["«", "»"]}})
        self.write_json("reviewed/b01.json", {"units": self.first})
        self.write_manifest()

    def write_json(self, location, value):
        (self.root / location).write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")

    def write_manifest(self):
        self.write_json("manifest.json", self.manifest)

    def command(self, script, *args, success=True):
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPTS / script), str(self.root / "manifest.json"), *map(str, args)],
            cwd=self.root.parent,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={**os.environ, "PYTHONUTF8": "1"},
            check=False,
        )
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
        return result

    def accept_second(self):
        self.write_json("reviewed/b02.json", {"units": self.second})
        self.manifest["batches"].append(
            {"id": "b02", "section": "chapter-1", "title": "النهر", "path": "reviewed/b02.json"}
        )
        self.write_manifest()

    def test_resume_from_manifest_after_staged_write_and_move(self):
        self.write_json("reviewed/b02.json", {"units": self.second})
        moved = self.root.parent / "new location"
        shutil.move(self.root, moved)
        self.root = moved
        progress = json.loads(self.command("validate.py").stdout)
        self.assertEqual(progress["reviewed_units"], 2)
        self.assertEqual(progress["next_unit"]["id"], "u03")
        self.assertFalse(progress["complete"])
        self.accept_second()
        progress = json.loads(self.command("validate.py", "--require-complete").stdout)
        self.assertTrue(progress["complete"])
        self.assertIsNone(progress["next_unit"])

    def test_partial_epub_only_when_requested(self):
        output = self.root / "preview.epub"
        self.assertIn("Checkpoint incomplete", self.command("build_epub.py", output, success=False).stderr)
        self.assertFalse(output.exists())
        self.command("build_epub.py", output, "--allow-partial")
        self.command("validate.py", "--epub", output)
        with ZipFile(output) as book:
            page = ET.fromstring(book.read("EPUB/section-chapter-1.xhtml"))
            self.assertIn("blank page 6", page.find(f".//{HTML}p[@class='partial-note']").text)

    def test_summary_keeps_a_blocker_after_many_pending_items(self):
        (self.root / 'source.txt').write_text('未処理。\n\n' * 1000, encoding='utf-8')
        self.manifest['source_inventory'] = {'text_files': ['source.txt'], 'complete': False}
        self.write_manifest()
        full = self.command('validate.py', success=False)
        short = self.command('validate.py', '--summary', success=False)
        items = json.loads(full.stdout)['source_scope_issues']
        summary = json.loads(short.stdout)
        report = summary['findings']['source_scope_issues']
        self.assertEqual(report['count'], len(items))
        self.assertEqual(report['blocking'], sum(item['blocking'] for item in items))
        self.assertFalse(report['first']['blocking'])
        self.assertTrue(report['first_blocking']['blocking'])
        self.assertEqual(summary['first_uncovered_source'][1], 1)
        self.assertLess(len(short.stdout), len(full.stdout) // 10)

    def test_full_rtl_epub_preserves_inline_art_and_reviewed_sequence(self):
        self.accept_second()
        output = self.root / "book.epub"
        self.command("build_epub.py", output)
        self.command("validate.py", "--epub", output, "--require-complete")
        with ZipFile(output) as book:
            page = ET.fromstring(book.read("EPUB/section-chapter-1.xhtml"))
            self.assertEqual(page.get("dir"), "rtl")
            self.assertEqual(
                [element.tag.removeprefix(HTML) for element in page.find(f".//{HTML}section")],
                ["h1", "p", "p", "figure", "hr", "p"],
            )
            self.assertEqual(book.read("EPUB/media/river.png"), PNG)
        self.assertFalse(list(self.root.glob("*.tmp")))

    def test_figure_only_heading_is_optional_and_navigation_and_art_remain(self):
        self.manifest['units'] = [{'id': 'u01', 'kind': 'illustration', 'locator': 'Unnumbered cover'}]
        self.manifest['figures'][0]['cover'] = True
        self.manifest['batches'][0]['show_heading'] = False
        self.write_json('reviewed/b01.json', {'units': [{'id': 'u01', 'blocks': [{'figure': 'river'}]}]})
        self.write_manifest()
        output = self.root/'cover.epub'
        self.command('build_epub.py', output)
        self.command('validate.py', '--epub', output, '--require-complete')
        with ZipFile(output) as book:
            page = ET.fromstring(book.read('EPUB/section-chapter-1.xhtml'))
            self.assertIsNone(page.find(f'.//{HTML}h1'))
            self.assertEqual(book.read('EPUB/media/river.png'), PNG)
            self.assertEqual(ET.fromstring(book.read('EPUB/nav.xhtml')).find(f'.//{HTML}a').text, 'النهر')
        self.manifest['figures'][0]['cover'] = False
        self.write_manifest()
        self.command('build_epub.py', output)
        self.command('validate.py', '--epub', output, '--require-complete')
        with ZipFile(output) as book:
            page = ET.fromstring(book.read('EPUB/section-chapter-1.xhtml'))
            self.assertIsNone(page.find(f'.//{HTML}h1'))
            self.assertEqual(book.read('EPUB/media/river.png'), PNG)
            self.assertEqual(page.find(f'.//{HTML}figcaption/{HTML}p').text, 'النهر قبل المطر.')
            self.assertEqual(ET.fromstring(book.read('EPUB/nav.xhtml')).find(f'.//{HTML}a').text, 'النهر')

    def test_meaningful_text_heading_cannot_be_suppressed(self):
        self.manifest['batches'][0]['show_heading'] = False
        self.write_manifest()
        self.assertIn('solely one figure', self.command('validate.py', success=False).stderr)

    def test_gap_and_duplicate_are_rejected(self):
        self.write_json("reviewed/b01.json", {"units": [self.first[0], self.second[0]]})
        failure = self.command("validate.py", success=False)
        self.assertIn("expected u02, found u03", failure.stderr)
        self.write_json("reviewed/b01.json", {"units": [self.first[0], self.first[0]]})
        failure = self.command("validate.py", success=False)
        self.assertIn("expected u02, found u01", failure.stderr)

    def test_validator_rejects_extra_visible_xhtml_content(self):
        self.accept_second()
        output = self.root / "book.epub"
        self.command("build_epub.py", output)
        for index, (needle, extra) in enumerate([
            ("</section>", "</section><p>Extra body content.</p>"),
            ("</p>", "</p>Extra visible tail."),
            ("</figure>", "<span>Extra figure content.</span></figure>"),
        ]):
            altered = self.root / f"altered-{index}.epub"
            with ZipFile(output) as source, ZipFile(altered, "w") as destination:
                for item in source.infolist():
                    data = source.read(item)
                    if item.filename == "EPUB/section-chapter-1.xhtml":
                        self.assertIn(needle.encode(), data)
                        data = data.replace(needle.encode(), extra.encode(), 1)
                    destination.writestr(item, data)
            result = self.command("validate.py", "--epub", altered, success=False)
            self.assertIn("Validation failed", result.stderr)
        self.command("validate.py", "--epub", output)

    def test_bad_anchor_does_not_replace_existing_epub(self):
        self.accept_second()
        output = self.root / "book.epub"
        self.command("build_epub.py", output)
        accepted = output.read_bytes()
        self.first[0]["blocks"][1] = {"figure": "missing"}
        self.write_json("reviewed/b01.json", {"units": self.first})
        failure = self.command("build_epub.py", output, success=False)
        self.assertIn("misplaced figure", failure.stderr)
        self.assertEqual(output.read_bytes(), accepted)

    def test_bound_text_inventory_tracks_appended_paragraph_after_resume(self):
        sys.path.insert(0, str(SCRIPTS))
        from translation_batch import prepare, batch_marker, checked_batch
        sections = []
        for n in (1, 2):
            filename = f'ch{n}.txt'
            (self.root / filename).write_bytes(f'\ufeffLine {n}.\r\n \r\nNext {n}.\r\n'.encode('utf-8'))
            chapter = f'ch{n}'
            ledger = prepare([self.root / filename], root=self.root, unit=chapter)
            text = batch_marker(ledger) + '\n[001]\nFirst translated.\n[002]\nSecond translated.'
            self.write_json(f'{chapter}.json', checked_batch(ledger, text, root=self.root))
            sections.append({'id': chapter, 'section': chapter, 'title': chapter, 'path': f'{chapter}.json'})
        self.manifest['source_inventory'] = {'text_files': ['ch1.txt', 'ch2.txt'], 'complete': True}
        self.manifest['units'] = [{'id': b['id'], 'kind': 'text', 'locator': b['id']} for b in sections]
        self.manifest.pop('figures')
        self.manifest['batches'] = sections[:1]
        self.write_manifest()
        summary = json.loads(self.command('validate.py', '--summary').stdout)
        self.assertFalse(summary['complete'])
        self.assertEqual(summary['next_unit']['id'], 'ch2')
        self.assertEqual(summary['first_uncovered_source'], [str((self.root / 'ch2.txt').resolve()), 1])
        pending = summary['findings']['source_scope_issues']
        self.assertEqual((pending['count'], pending['blocking']), (2, 0))
        self.assertEqual(pending['first']['source'], summary['first_uncovered_source'])
        self.assertNotIn('source_scope_issues', summary)
        failure = self.command('validate.py', '--summary', '--require-complete', success=False)
        self.assertIn('first_uncovered_source', failure.stderr)
        self.command('build_epub.py', self.root / 'preview.epub', '--allow-partial')
        moved = self.root.with_name('Moved')
        shutil.move(self.root, moved)
        self.root = moved
        self.manifest['batches'] = sections
        self.write_manifest()
        book = self.root / 'book.epub'
        self.command('build_epub.py', book)
        self.command('validate.py', '--epub', book, '--require-complete')
        before = book.read_bytes()
        with (self.root / 'ch2.txt').open('a', encoding='utf8') as handle:
            handle.write('\n\nAppended.')
        result = self.command('build_epub.py', book, success=False)
        self.assertIn('incomplete', result.stderr)
        self.assertEqual(book.read_bytes(), before)

    def test_optional_preview_reports_missing_pillow_before_rendering(self):
        sys.path.insert(0, str(SCRIPTS))
        from unittest.mock import patch
        import epub_preview
        output = self.root / "preview"
        with patch.dict(sys.modules, {"PIL": None}), patch.object(epub_preview, "discover", return_value=Path("reader.exe")), \
                patch.object(epub_preview, "command", return_value="info x\ntoc x\nrender x\n") as command:
            report = epub_preview.preview(self.root / "synthetic.epub", output)
        self.assertEqual(report["status"], "unavailable")
        self.assertIn("Pillow", report["reason"])
        self.assertFalse(output.exists())
        self.assertEqual(command.call_count, 1)

    def test_source_inventory_must_be_confirmed_to_export_as_full(self):
        self.accept_second()
        self.manifest["document"]["inventory_complete"] = False
        self.write_manifest()
        progress = json.loads(self.command("validate.py").stdout)
        self.assertFalse(progress["complete"])
        self.assertEqual(progress["known_units"], progress["reviewed_units"])
        self.assertIn("Incomplete checkpoint", self.command("validate.py", "--require-complete", success=False).stderr)

    def test_invalid_staged_epub_does_not_replace_good_output(self):
        self.accept_second()
        output = self.root / "book.epub"
        self.command("build_epub.py", output)
        accepted = output.read_bytes()
        self.second[0]["blocks"][0]["target"] = ["Invalid XML \u0000 character."]
        self.write_json("reviewed/b02.json", {"units": self.second})
        failure = self.command("build_epub.py", output, success=False)
        self.assertIn("invalid token", failure.stderr)
        self.assertEqual(output.read_bytes(), accepted)
        self.assertFalse(list(self.root.glob("*.tmp")))


if __name__ == "__main__":
    unittest.main()
