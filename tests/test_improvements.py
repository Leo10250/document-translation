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
import inspect_source
import recognition_candidate
import review_tasks
import running_titles
import source_screen
import translation_batch
from source_files import Page, file_digest, page_image, pixel_digest, read_json, save_json
from source_text import parse_source, raw_outputs, save_source, source_document
from ndl_fixtures import native


class ImprovementTests(unittest.TestCase):
    BODY = 'いろはにほへとちりぬるをわかよたれそつねならむうゐのおくやまけふこえてあさきゆめみ'

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_split_uses_lowest_ink_in_middle_band_then_nearest_and_earliest(self):
        image = Image.new('L', (10, 100), 179)
        image.paste(255, (0, 41, 10, 42))  # Outside the middle band.
        for y in (42, 49, 51):
            image.paste(180, (0, y, 9, y + 1))
        self.assertEqual(recognition_candidate.split_row(image), 49)
        image.putpixel((9, 42), 180)
        self.assertEqual(recognition_candidate.split_row(image), 42)

    def test_margin_display_reconstructs_every_pixel_and_preserves_interior_space(self):
        page = Image.new("RGB", (600, 340), "white")
        page.paste("black", (0, 0, 2, 340))
        page.paste("gray", (0, 0, 600, 1))
        page.paste("black", (450, 25, 467, 300))
        page.paste("black", (210, 30, 222, 250))
        page.putpixel((103, 298), (255, 254, 255))
        path = self.root / "page.png"
        page.save(path)
        original = path.read_bytes()
        record = {"image": str(path), "page_id": "p1", "pixel_digest": pixel_digest(page)}
        view, meta = inspect_source.margin_view(record)
        self.assertEqual(meta, {"original": str(path), "left": 67, "right": 97})
        with Image.open(view) as shown:
            self.assertEqual(shown.size, (436, 340))
            restored = Image.new("RGB", page.size)
            restored.paste(shown.crop((0, 0, 4, 340)))
            restored.paste(shown.crop((4, 0, 5, 340)).resize((67, 340)), (4, 0))
            restored.paste(shown.crop((4, 0, 432, 340)), (71, 0))
            restored.paste(shown.crop((431, 0, 432, 340)).resize((97, 340)), (499, 0))
            restored.paste(shown.crop((432, 0, 436, 340)), (596, 0))
            self.assertEqual(restored.tobytes(), page.tobytes())
        Path(view).write_bytes(b"stale derivative")
        self.assertEqual(inspect_source.margin_view(record), (view, meta))
        with Image.open(view) as shown:
            self.assertEqual(shown.size, (436, 340))
        self.assertEqual(path.read_bytes(), original)
        page.putpixel((400, 9), (255, 0, 0))
        page.save(path)
        with self.assertRaisesRegex(ValueError, "pixels changed"):
            inspect_source.margin_view(record)

    def test_margin_display_does_not_trim_art_or_assume_white_borders(self):
        for size in ((1200, 700), (12, 8)):
            page = Image.new("RGB", size, "white")
            self.assertEqual(inspect_source.margin_columns(page), (0, 0))
        page = Image.new("RGB", (600, 340), "gray")
        page.paste("white", (100, 10, 505, 303))
        self.assertEqual(inspect_source.margin_columns(page), (0, 0))
        page = Image.new("RGB", (600, 340), "white")
        page.putpixel((24, 50), (254, 255, 255))
        page.putpixel((559, 0), (254, 255, 255))
        self.assertEqual(inspect_source.margin_columns(page), (0, 0))

    def test_horizontal_retry_keeps_coordinates_and_never_writes_the_source(self):
        image = self.root / 'page.png'
        pixels = Image.new('RGB', (500, 100), 'white')
        pixels.paste('blue', (20, 40, 200, 60))
        pixels.paste('red', (270, 40, 420, 60))
        pixels.save(image)
        _, identity = page_image(Page('p01', image, 'text', None))
        stem = native(self.root / 'native/p01', size=(500, 100), lines=[
            {'text': '昨日の', 'box': [20, 40, 420, 60]},
            {'text': '夜', 'box': [10, 70, 60, 90]}])
        xml, _, _ = raw_outputs(stem)
        doc = parse_source('p01', identity, xml, raw_key='raw', input_box=[0, 0, 500, 100], provenance={})
        source = self.root / 'row.json'
        save_source(source, doc)
        original = source.read_bytes()
        calls = []

        def recognize(crop):
            calls.append((crop.size, crop.getpixel((crop.width // 2, 5))))
            return '昨日の' if len(calls) == 1 else '夕暮れ'

        def retry(key, read):
            return recognition_candidate.candidate(source, key, self.root / 'retry', read, {},
                                                   recipe=recognition_candidate.ROW_RECIPE)

        result = retry('p01-l0001', recognize)
        self.assertEqual(calls, [((200, 20), (0, 0, 255)), ((200, 20), (255, 0, 0))])
        self.assertEqual([item['bbox'] for item in result['segments']], [[20, 40, 220, 60], [220, 40, 420, 60]])
        self.assertEqual(result['candidate'], '昨日の夕暮れ')
        self.assertEqual(result['changes'][0]['candidate'], '夕暮れ')
        self.assertEqual(retry('p01-l0001', self.fail), result)
        self.assertEqual(source.read_bytes(), original)
        with self.assertRaisesRegex(ValueError, 'horizontal row'):
            retry('p01-l0002', self.fail)
        with self.assertRaisesRegex(ValueError, 'Stale'):
            recognition_candidate.verify(result, doc, {})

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

    def mapped_page(self, lines, kind='text'):
        image = self.root/'p01.png'
        Image.new('RGB', (200, 1000), 'white').save(image)
        _, identity = page_image(Page('p01', image, kind, None))
        stem = native(self.root/'native/p01', size=(200, 1000), lines=[
            {**line, 'order': index} for index, line in enumerate(lines)])
        xml, _, _ = raw_outputs(stem)
        doc = parse_source('p01', identity, xml, raw_key='raw-v1', input_box=[0, 0, 200, 1000], provenance={}, kind=kind)
        path = self.root/'source.json'
        save_source(path, doc)
        return path

    def sample_columns(self):
        return [{'text': self.BODY[:40], 'box': [x, 10, x + 20, 810]} for x in (120, 150, 180)]

    def test_title_selection_cannot_transfer_to_another_preview_revision(self):
        source = self.mapped_page([{"text": "Title", "box": [20, 10, 110, 18]}])
        image = self.root / "p01.png"
        frame = Image.new("RGB", (200, 1000), "white")
        frame.paste("black", (20, 10, 110, 18))
        frame.save(image)
        doc = read_json(source)
        _, doc["source"] = page_image(Page("p01", image, "text", None))
        save_source(source, doc)
        first = running_titles.preview([source], source, "p01-l0001", self.root / "first")
        doc["raw_key"] = "raw-v2"
        save_source(source, doc)
        second = running_titles.preview([source], source, "p01-l0001", self.root / "second")
        before = file_digest(source)
        with self.assertRaisesRegex(ValueError, "selection"):
            running_titles.apply(second, list(first["members"]), "Checked old title")
        self.assertEqual(file_digest(source), before)
        selected = list(second["members"])
        result = running_titles.apply(second, selected, "Checked current title")
        self.assertEqual(result["completed"], selected)
        self.assertEqual(running_titles.apply(second, selected, "Checked current title"), result)

    def test_explicit_conservative_screening_requires_cache_on_maps(self):
        path = self.mapped_page(self.sample_columns())
        with self.assertRaisesRegex(ValueError, "screen-cache"):
            translation_batch.prepare([path], root=self.root, unit="a", screen_policy="conservative")
        cache = self.root / "screen"
        source_screen.screen([path], cache, policy="conservative")
        ledger = translation_batch.prepare([path], root=self.root, unit="a", screen_policy="conservative",
                                           screen_cache=cache)
        self.assertEqual(len(ledger["passages"]), 3)

    def test_conservative_screen_preserves_disagreement_and_cached_only_checks(self):
        repeated = 'あいうえお' * 6
        path = self.mapped_page(self.sample_columns() + [
            {'text': repeated, 'box': [20, 10, 38, 490]},
            {'text': repeated, 'box': [49, 10, 67, 490]},
        ])
        calls = iter((repeated[:15], repeated[15:], repeated[:15], repeated[15:-1] + '。'))
        cache = self.root / 'screen'
        with patch.object(source_screen, 'recognizer', return_value=(lambda image: next(calls), {"model": "test"})):
            result = source_screen.screen([path], cache, policy='conservative')
        self.assertEqual([r['id'] for r in result['deferred']], ['p01-l0004'])
        self.assertEqual([r['id'] for r in result['review']], ['p01-l0005'])
        with patch.object(source_screen, 'recognizer', side_effect=AssertionError('unexpected inference')):
            replay = source_screen.screen([path], cache, policy='conservative', cached_only=True)
        self.assertEqual(replay['review'], result['review'])
        self.assertEqual(replay['deferred'], result['deferred'])
        deferred = result['deferred'][0]['id']
        next((cache / 'candidates').glob(f'{deferred}-*.json')).write_text('{}', encoding='utf-8')
        damaged = source_screen.screen([path], cache, policy='conservative', cached_only=True)
        self.assertEqual(damaged['deferred'], [])
        self.assertIn(deferred, {r['id'] for r in damaged['review']})
        self.assertEqual(source_screen.screen([path], cache, cached_only=True)['attention'][0]['reason'],
                         'screening_cache_missing_or_stale')

    def test_grouping_preserves_findings_and_needs_clean_page_evidence(self):
        path = self.mapped_page(self.sample_columns())
        report = source_screen.screen([path], self.root / 'screen')
        entry = {'source': str(path), 'page': 'p01', 'reason': 'full_page_review_required'}
        report['attention'] += [entry, dict(entry)]
        task, = review_tasks.project(report)['tasks']
        self.assertEqual([r['finding'] for r in task['findings']], report['attention'])
        self.assertEqual(len({r['finding_id'] for r in task['findings']}), len(report['attention']))
        decisions = [{'id': 'p01-l0001', 'expected_text': self.BODY[:40], 'reason': 'Checked against fixture'}]
        crop = inspect_source.evidence(path, ids=['p01-l0001'])
        with self.assertRaises(ValueError):
            review_tasks.apply_lines(path, decisions, image=Path(crop['image']), revision=task['revision'])
        page = inspect_source.evidence(path, full_page=True)
        result = review_tasks.apply_lines(path, decisions, image=Path(page['image']), revision=task['revision'])
        self.assertEqual(result['completed'], ['p01-l0001'])
        with self.assertRaisesRegex(ValueError, 'reopen'):
            review_tasks.apply_lines(path, decisions, image=Path(page['image']), revision=task['revision'])

    def test_screen_keeps_short_columns_and_filters_only_eligible_repetition(self):
        raw = 'あいうえおかきくけこ' * 4
        path = self.mapped_page(self.sample_columns() + [
            {'text': self.BODY[:36], 'box': [15, 10, 35, 810]},
            {'text': raw, 'box': [40, 10, 60, 810]},
            {'text': ' も' * 6, 'box': [65, 10, 85, 140]},
        ])
        cache = self.root/'screen'
        model_calls = []

        def recognize(image):
            model_calls.append(image.size)
            return {1: raw, 2: raw[:20], 3: raw[20:]}[len(model_calls)]

        with patch.object(source_screen, 'recognizer', return_value=(recognize, {'model': 'fixture'})) as load:
            result = source_screen.screen([path], cache)
        load.assert_called_once()
        self.assertEqual(len(model_calls), 3)
        self.assertEqual(result['summary']['initial_candidates'], 3)
        self.assertEqual(result['summary']['split_results'], 1)
        self.assertEqual([(row['id'], row['reason']) for row in result['review']],
                         [('p01-l0004', 'short_column'), ('p01-l0006', 'repetition')])

        # A stale/missing machine record must block the cache-only check, without invoking the model.
        machine_cache = next((cache/'pages').glob('*.json'))
        with patch.object(source_screen, 'recognizer') as load, patch.object(source_screen, 'candidate') as retry:
            self.assertEqual(source_screen.screen([path], cache)['review'], result['review'])
            self.assertEqual(source_screen.screen([path], cache, cached_only=True)['review'], result['review'])
            machine_cache.write_text('{}', encoding='utf-8')
            self.assertEqual(source_screen.screen([path], cache, cached_only=True)['attention'][0]['reason'],
                             'screening_cache_missing_or_stale')
        load.assert_not_called()
        retry.assert_not_called()

        # If only the screen record is lost, the existing recognition candidate can still be replayed.
        with patch.object(source_screen, 'recognizer', return_value=(recognize, {'model': 'fixture'})):
            self.assertEqual(source_screen.screen([path], cache)['review'], result['review'])
        self.assertEqual(len(model_calls), 3)

    def test_name_hints_are_optional_grouped_and_follow_current_columns(self):
        columns = self.sample_columns()
        columns[0]['text'] = self.BODY[:38] + 'ラピ'
        columns[1]['text'] = 'アは、ラピアと' + self.BODY[:33]
        path = self.mapped_page(columns)
        cache = self.root / 'screen'
        ordinary = source_screen.screen([path], cache)
        self.assertNotIn('name_hints', ordinary)

        def lookup(*names):
            replay = source_screen.screen([path], cache, cached_only=True, watch_names=names)
            self.assertEqual(replay['summary']['cached_pages'], 1)
            self.assertEqual(replay['summary']['ready'], ordinary['summary']['ready'])
            return replay['name_hints']

        with self.assertRaisesRegex(ValueError, 'at least three'):
            lookup('ラビ')
        self.assertEqual(lookup('ラビア', 'ラピア'), [])
        self.assertEqual(lookup('ラビア', 'ラピス'), [])
        hint = {'page': 'p01', 'reading': 'ラピア', 'name': 'ラビア', 'lines': ['p01-l0001', 'p01-l0002']}
        self.assertEqual(lookup('ラビア'), [hint])
        page = inspect_source.evidence(path, full_page=True)
        inspect_source.review_line(path, 'p01-l0001', after=self.BODY[:38] + 'ラビ',
                                   image=Path(page['image']), reason='Confirmed voiced kana')
        self.assertEqual(lookup('ラビア'), [hint | {'lines': ['p01-l0002']}])
        self.assertEqual(source_screen.name_hints([
            {'id': 'a', 'text': 'ラピア', 'status': 'excluded'},
            {'id': 'b', 'text': 'はナコ二の', 'status': 'included'}], {'ラビア', 'ナコニ'}),
            [{'reading': 'ナコ二', 'name': 'ナコニ', 'lines': ['b']}])

    def test_nearly_empty_vertical_columns_get_a_visual_check_even_without_pitch(self):
        path = self.mapped_page([
            {'text': '「」', 'type': 'タイトル本文', 'box': [150, 20, 170, 140]},
            {'text': '係', 'box': [120, 20, 140, 120]},
            {'text': '何', 'box': [90, 20, 110, 43]},
            {'text': '――。', 'box': [60, 20, 80, 130]},
        ])
        cache = self.root / 'screen'
        self.assertEqual(source_screen.screen([path], cache)['review'], [])
        report = source_screen.screen([path], cache, policy='conservative')
        self.assertEqual([(r['id'], r['reason']) for r in report['review']],
                         [('p01-l0001', 'sparse_column'), ('p01-l0002', 'sparse_column')])
        page = inspect_source.evidence(path, full_page=True)
        inspect_source.review_line(path, 'p01-l0001', expected_text='「」', after='「■■■――」',
                                   image=Path(page['image']), reason='Printed symbols')
        replay = source_screen.screen([path], cache, policy='conservative', cached_only=True)
        self.assertEqual(replay['review'], report['review'][1:])
        self.assertEqual(replay['summary']['cached_pages'], 1)
        self.assertTrue(replay['attention'])

    def test_short_column_retry_extends_only_explicit_checks_and_reuses_long_cache(self):
        path = self.mapped_page(self.sample_columns() + [
            {'text': self.BODY[:10], 'box': [80, 20, 100, 380]},
            {'text': self.BODY[:6], 'box': [50, 20, 70, 210]},
        ])
        dest = self.root / 'candidates'
        first, medium, small = ('p01-l0001', 'p01-l0004', 'p01-l0005')
        old = recognition_candidate.candidate(path, first, dest, lambda _: '字', {},
                                              recipe=recognition_candidate.LEGACY_SHORT_RECIPE)

        def retry(key, read):
            return recognition_candidate.candidate(path, key, dest, read, {},
                                                   recipe=recognition_candidate.SHORT_RECIPE)

        self.assertEqual(old, retry(first, self.fail))
        self.assertFalse(recognition_candidate.split_eligible(
            20, 360, recipe=recognition_candidate.REPETITION_RECIPE))
        with self.assertRaisesRegex(ValueError, 'vertical column'):
            retry(small, self.fail)
        suggestion = retry(medium, lambda _: '補')
        self.assertEqual(suggestion['candidate'], '補補')
        self.assertEqual(suggestion['input']['crop'], [78, 18, 102, 382])
        report = source_screen.screen([path], self.root / 'screen', policy='conservative')
        tasks = review_tasks.project(report, candidates=dest)['tasks']
        entry = next(t for t in tasks if t['line'] == medium)['findings'][0]
        self.assertEqual(entry['short_column_candidate'], suggestion)
        self.assertEqual(entry['finding']['text'], self.BODY[:10])

    def test_repetition_requires_five_edits_and_failed_crop_remains_queued(self):
        raw = 'あいうえおかきくけこ' * 4
        path = self.mapped_page(self.sample_columns() + [{'text': raw, 'box': [45, 10, 65, 810]}])
        for edits in (4, 5):
            alternative = '字' * edits + raw[edits:]
            response = {'candidate': alternative, 'segments': [{'text': alternative[:20]}, {'text': alternative[20:]}],
                        'result_digest': 'fixture'}
            with patch.object(source_screen, 'recognizer', return_value=(None, {})), \
                    patch.object(source_screen, 'candidate', return_value=response):
                result = source_screen.screen([path], self.root/f'cache-{edits}')
            self.assertEqual([row['split_distance'] for row in result['review']], [5] if edits == 5 else [])
        for error in (OSError('unreadable crop'), ImportError('recognizer missing')):
            with patch.object(source_screen, 'candidate', side_effect=error), \
                    patch.object(source_screen, 'recognizer', return_value=(None, {})):
                result = source_screen.screen([path], self.root/'retry-error')
            self.assertFalse(result['summary']['ready'])
            self.assertEqual(result['summary']['split_results'], 0)
            self.assertEqual(result['review'][0]['detail'], str(error))
        with patch.object(source_screen, 'recognizer', side_effect=ImportError('NDLOCR unavailable')):
            result = source_screen.screen([path], self.root/'unavailable-model')
        self.assertEqual(result['review'][0]['detail'], 'NDLOCR unavailable')

    def test_screen_falls_back_to_full_page_and_reuses_the_decision(self):
        lines = [{'text': self.BODY[:13], 'box': [20, 10, 130, 24]}]
        path = self.mapped_page(lines)
        cache = self.root/'screen'
        reasons = source_screen.screen([path], cache)['attention'][0]['limits']
        self.assertEqual(reasons, ['unsupported_body_layout', 'insufficient_pitch_samples'])
        narrow = Path(inspect_source.evidence(path, ids=['p01-l0001'])['image'])
        inspect_source.review_line(path, 'p01-l0001', reason='Read crop', image=narrow)
        self.assertFalse(source_screen.screen([path], cache, cached_only=True)['summary']['ready'])
        full = Path(inspect_source.evidence(path, full_page=True)['image'])
        inspect_source.review_line(path, 'p01-l0001', reason='Checked whole page and order', image=full)
        result = source_screen.screen([path], cache, cached_only=True)
        self.assertTrue(result['summary']['ready'])
        self.assertEqual(result['full_page_review_reused'][0]['reasons'], reasons)
        full.write_bytes(b'damaged evidence')
        self.assertFalse(source_screen.screen([path], cache, cached_only=True)['summary']['ready'])

    def test_empty_and_unreadable_source_require_resolution(self):
        path = self.mapped_page([], kind='blank')
        cache = self.root/'screen'
        self.assertFalse(source_screen.screen([path], cache)['summary']['ready'])
        full = Path(inspect_source.evidence(path, full_page=True)['image'])
        inspect_source.review_page(path, kind='blank', reason='Checked blank page', image=full)
        self.assertTrue(source_screen.screen([path], cache, cached_only=True)['summary']['ready'])
        doc = read_json(path)
        del doc['page_review']['evidence_sha256']
        save_json(path, doc)
        self.assertTrue(source_screen.screen([path], cache, cached_only=True)['summary']['ready'])
        capture = self.root/'p01.png'
        capture.write_bytes(b'not an image')
        doc = read_json(path)
        doc['source']['image_sha256'] = file_digest(capture)
        save_json(path, doc)
        result = source_screen.screen([path], cache)
        self.assertEqual(result['attention'][0]['reason'], 'source_unavailable')
        self.assertFalse(result['summary']['ready'])

    def test_changed_raw_key_requires_rescreening_before_cached_clear_check(self):
        path = self.mapped_page(self.sample_columns())
        cache = self.root/'screen'
        self.assertTrue(source_screen.screen([path], cache)['summary']['ready'])
        doc = read_json(path)
        doc['raw_key'] = 'raw-v2'
        save_json(path, doc)
        with patch.object(source_screen, 'recognizer') as load:
            result = source_screen.screen([path], cache, cached_only=True)
        load.assert_not_called()
        self.assertEqual(result['attention'][0]['reason'], 'screening_cache_missing_or_stale')
        self.assertTrue(source_screen.screen([path], cache)['summary']['ready'])

    def test_missing_geometry_blocks_even_with_enough_pitch_samples(self):
        path = self.mapped_page(self.sample_columns() + [{'text': '欠けた座標', 'box': [40, 1, 60, 100]}])
        doc = read_json(path)
        doc['lines'][-1]['bbox'] = None
        save_json(path, doc)
        result = source_screen.screen([path], self.root/'screen')
        self.assertEqual(result['attention'][0]['limits'], ['missing_geometry'])
        self.assertFalse(result['summary']['ready'])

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
