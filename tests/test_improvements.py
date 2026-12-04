"""Offline contract tests for opt-in recovery and optional reader discovery."""
from copy import deepcopy
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'document-translation/scripts'))
try:
    from PIL import Image
except ImportError as exc:
    raise unittest.SkipTest('Pillow required for optional image-stage tests') from exc
import epub_preview
import recognition_candidate
from source_files import Page, page_image, read_json
from source_text import parse_source, raw_outputs, save_source, source_document
from ndl_fixtures import native


class ImprovementTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_recovery_is_distinct_cached_and_bound_to_source_runtime_and_recipe(self):
        image = self.root/'page.png'
        Image.new('RGB', (100, 1000), 'white').save(image)
        _, identity = page_image(Page('p01', image, 'text', None))
        stem = native(self.root/'native/p01', size=(100,1000), lines=[{'text': '原文', 'box': [70,20,90,950]}])
        xml, _, hashes = raw_outputs(stem)
        doc = parse_source('p01', identity, xml, raw_key='raw-v1', input_box=[0,0,100,1000], provenance={})
        source = self.root/'source.json'
        save_source(source, doc)
        original = source.read_bytes()
        calls = []
        def recognize(image):
            calls.append(image.size)
            return ['full', 'first', 'second'][len(calls)-1]
        result = recognition_candidate.candidate(source, 'p01-l0001', self.root/'candidates', recognize, {'model': 'v1'})
        self.assertEqual(result['candidate'], 'firstsecond')
        self.assertEqual(result['kind'], 'derived-recognition-candidate')
        self.assertEqual(result['segments'][0]['bbox'][3], result['segments'][1]['bbox'][1])
        recognition_candidate.candidate(source, 'p01-l0001', self.root/'candidates', recognize, {'model':'v1'})
        self.assertEqual(len(calls), 3)
        self.assertEqual(source.read_bytes(), original)
        self.assertEqual(raw_outputs(stem)[2], hashes)
        for mutation in ('model', 'raw', 'text', 'bbox', 'recipe', 'result'):
            document, record, runtime = source_document(source), deepcopy(result), {'model': 'v1'}
            if mutation == 'model': runtime['model'] = 'v2'
            elif mutation == 'raw': document['raw_key'] = 'v2'
            elif mutation == 'text': document['lines'][0]['text'] = '訂正'
            elif mutation == 'bbox': document['lines'][0]['bbox'][0] += 1
            elif mutation == 'recipe': record['input']['recipe'] = 'v2'
            else: record['candidate'] = 'tampered'
            with self.assertRaisesRegex(ValueError, 'Stale'):
                recognition_candidate.verify(record, document, runtime)
        Image.new('RGB', (100,1000), 'blue').save(image)
        with self.assertRaisesRegex(ValueError, 'capture changed'):
            recognition_candidate.candidate(source, 'p01-l0001', self.root/'candidates', recognize, {'model':'v1'})

    def test_optional_reader_missing_and_unsupported_do_not_change_export(self):
        with patch.object(epub_preview, 'discover', return_value=None):
            self.assertEqual(epub_preview.preview(self.root/'book.epub', self.root/'out')['status'], 'unavailable')
        executable = self.root/'tool.exe'; executable.write_bytes(b'fixture')
        with patch.object(epub_preview, 'discover', return_value=executable), patch.object(epub_preview, 'command', return_value='old help'):
            self.assertEqual(epub_preview.preview(self.root/'book.epub', self.root/'out')['status'], 'unsupported')
        with patch.object(epub_preview, 'discover', return_value=executable), patch.object(epub_preview, 'command', side_effect=ValueError('unknown command')):
            self.assertEqual(epub_preview.preview(self.root/'book.epub', self.root/'out')['status'], 'unsupported')
        self.assertFalse((self.root/'out').exists())

    def test_reader_discovery_explicit_path_and_standard_location(self):
        standard = self.root/'SumatraPDF/sumatrapdf-tool.exe'
        standard.parent.mkdir(); standard.write_bytes(b'fixture')
        with patch.dict(os.environ, {'LOCALAPPDATA': str(self.root)}, clear=True), patch.object(epub_preview.shutil, 'which', return_value=None):
            self.assertEqual(epub_preview.discover(), standard.resolve())
            self.assertIsNone(epub_preview.discover(self.root/'missing.exe'))
            self.assertEqual(epub_preview.discover(standard), standard.resolve())


if __name__ == '__main__':
    unittest.main()
