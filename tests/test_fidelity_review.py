"""Exercise opt-in review against native and source-linked synthetic fixtures."""

from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'document-translation' / 'scripts'))
from ndl_fixtures import native
import fidelity_review as review
from source_files import file_digest, read_json, save_json
from source_text import parse_source, raw_outputs, refresh
from translation_batch import batch_marker, checked_batch, prepare, rebase_batch
from validate import read_project


class FidelityReviewTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.image = self.root / 'capture.png'
        self.image.write_bytes(b'synthetic capture identity')
        self.maps = [self.root / f'p{i:05}.json' for i in (1, 2)]
        image_sha = file_digest(self.image)
        for path in self.maps:
            stem = native(self.root / 'raw' / path.stem, lines=[
                {'text': '柱が割れていた。', 'box': [75, 10, 90, 105], 'order': 0},
                {'text': '風は静かだった。', 'box': [52, 10, 67, 105], 'order': 1},
            ])
            xml, _, _ = raw_outputs(stem)
            identity = {'image': self.image.name, 'image_sha256': image_sha,
                        'pixel_digest': image_sha, 'image_size': [100, 120], 'crop_box': [0, 0, 100, 120]}
            document = parse_source(path.stem, identity, xml, raw_key=path.stem,
                                    input_box=identity['crop_box'], provenance={})
            document['raw'] = f'raw/{path.stem}'
            save_json(path, document)
        index = self.root / 'index.json'
        save_json(index, {'schema_version': 1, 'pages': [
            {'id': m.stem, 'image': self.image.name} for m in self.maps]})
        self.batch_paths = [self.root / 'reviewed' / f'{i}.json' for i in (1, 2)]
        units, batches = [], []
        for i, (path, m) in enumerate(zip(self.batch_paths, self.maps), 1):
            unit = f'u{i}'
            ledger = prepare([m], root=self.root, unit=unit)
            response = batch_marker(ledger) + '\n[001]\n柱子断成了两截。\n[002]\n风声静谧。'
            reviewed = checked_batch(ledger, response, root=self.root)
            save_json(path, rebase_batch(reviewed, self.root, path.parent))
            units.append({'id': unit, 'kind': 'text', 'locator': m.stem})
            batches.append({'id': f'b{i}', 'section': 'chapter', 'title': '章',
                            'path': path.relative_to(self.root).as_posix()})
        self.manifest = self.root / 'manifest.json'
        save_json(self.manifest, {'schema_version': 1,
                  'document': {'id': 'fixture', 'title': '书', 'source_language': 'ja',
                               'target_language': 'zh-Hans', 'inventory_complete': True},
                  'units': units, 'batches': batches,
                  'source_inventory': {'index': index.name, 'maps': [m.name for m in self.maps], 'complete': True}})
        self.output = self.root / 'reviewed-manifest.json'

    def prepare(self, batch='b1', manifest=None):
        path = self.root / 'review' / batch
        review.prepare(manifest or self.manifest, batch, path, context={'volume': '风声是贯穿意象。'})
        packet = read_json(path / 'source.json')
        decision = {'packet': packet['id'], 'checked': list(packet['sources']),
                    'screenshots': [p['id'] for p in packet['pages']], 'unresolved': [], 'edits': []}
        return path, packet, decision

    def correct_source(self):
        path = self.maps[0]
        document = read_json(path)
        line = document['lines'][0]
        evidence = self.root / 'source-crop.png'
        evidence.write_bytes(b'fixture evidence')
        document['reviews'][line['id']] = {
            'pixel_digest': document['source']['pixel_digest'], 'raw_key': document['raw_key'],
            'before': line['raw_text'], 'after': '柱が中央から割れていた。', 'bbox': line['bbox'],
            'decision': 'included', 'reason': 'Recovered 中央から in the print', 'evidence': evidence.name,
            'evidence_sha256': file_digest(evidence),
        }
        save_json(path, refresh(document))

    def test_raw_packet_freezes_native_text_and_uses_exact_anchors(self):
        self.correct_source()
        self.image.unlink()  # Drafting has no screenshot dependency.
        packet = review.raw_packet(self.maps, first='p00001-l0001', last='p00002-l0001')
        self.assertEqual([c['text'] for c in packet['columns']],
                         ['柱が割れていた。', '風は静かだった。', '柱が割れていた。'])
        self.assertEqual(packet['next_anchor'], 'p00002-l0002')
        self.assertNotIn('image', str(packet))
        with self.assertRaisesRegex(ValueError, 'does not exist'):
            review.raw_packet(self.maps, first='p00001-l9999')

    def test_source_refresh_and_minimal_edit_publish_without_mutating_baseline(self):
        original_manifest = self.manifest.read_bytes()
        original_batch = self.batch_paths[0].read_bytes()
        self.correct_source()
        self.assertFalse(read_project(self.manifest).complete)
        path, packet, decision = self.prepare()
        self.assertNotIn('断成了两截', str(packet))
        self.assertEqual(packet['sources']['u1:1'][0]['text'], '柱が中央から割れていた。')
        self.assertEqual(packet['pages'][0]['raw'][0]['raw_text'], '柱が割れていた。')
        self.assertIn('after', read_json(path / 'draft.json')['neighbors'])
        decision['edits'] = [{'block': 'u1:1', 'paragraph': 1, 'before': '断成了两截',
                              'after': '从中段裂开', 'reason': '中央から gives position and no piece count'}]
        receipt = review.stage(self.manifest, path, decision)
        self.assertEqual(review.stage(self.manifest, path, decision), receipt)
        self.assertEqual(len(receipt['source_updates']), 1)
        result = review.publish(self.manifest, self.output, [path])
        self.assertEqual(result['next_batch'], 'b2')
        self.assertEqual(result['first_anchor']['passage'], 'p00002-l0001')
        self.assertTrue(read_project(self.output).complete)
        self.assertEqual(self.manifest.read_bytes(), original_manifest)
        self.assertEqual(self.batch_paths[0].read_bytes(), original_batch)
        targets = review.text_blocks(read_json(self.root / receipt['result']))
        self.assertEqual([b['target'] for b in targets.values()], [['柱子从中段裂开。'], ['风声静谧。']])
        self.assertEqual(read_json(self.output)['batches'][1], read_json(self.manifest)['batches'][1])
        self.assertEqual(review.publish(self.manifest, self.output, [path]), result)

    def test_unreviewed_stale_and_ambiguous_decisions_do_not_stage(self):
        path, _, decision = self.prepare()
        cases = [({'checked': ['u1:1']}, 'every packet group'), ({'screenshots': []}, 'every packet group'),
                 ({'unresolved': ['subject']}, 'Resolve'), ({'packet': 'stale'}, 'does not match'),
                 ({'edits': [{'block': 'u1:1', 'paragraph': 1, 'before': '不存在', 'after': '文字',
                              'reason': 'source'}]}, 'match exactly once')]
        for change, error in cases:
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, error):
                review.stage(self.manifest, path, decision | change)
        self.assertFalse((path / 'review.json').exists())
        self.correct_source()
        with self.assertRaisesRegex(ValueError, 'changed'):
            review.stage(self.manifest, path, decision)

    def test_resuming_no_edit_batches_and_detecting_changed_checkpoint(self):
        path, _, decision = self.prepare()
        receipt = review.stage(self.manifest, path, decision)
        self.assertEqual(receipt['result'], 'reviewed/1.json')
        self.assertEqual(review.publish(self.manifest, self.output, [path])['next_batch'], 'b2')
        second_path, _, next_decision = self.prepare('b2', self.output)
        review.stage(self.output, second_path, next_decision)
        done = self.root / 'done.json'
        self.assertIsNone(review.publish(self.output, done, [second_path])['next_batch'])
        self.assertTrue(read_project(done).complete)
        updated = deepcopy(receipt)
        updated['checked'] = []
        save_json(path / 'review.json', updated)
        with self.assertRaisesRegex(ValueError, 'checkpoint changed'):
            review.status(done, 'chapter')

    def test_atomic_publish_rejects_stale_source_or_existing_output(self):
        path, _, decision = self.prepare()
        review.stage(self.manifest, path, decision)
        self.correct_source()
        with self.assertRaisesRegex(ValueError, 'Cannot publish review'):
            review.publish(self.manifest, self.output, [path])
        self.assertFalse(self.output.exists())
        self.output.write_text('{}', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'already exists'):
            review.publish(self.manifest, self.output, [path])
        self.assertEqual(self.output.read_text(encoding='utf-8'), '{}')

    def test_telemetry_rejects_double_counted_reasoning(self):
        with self.assertRaisesRegex(ValueError, 'included in output'):
            review.metrics({'output_tokens': 7, 'reasoning_tokens': 8})
        self.assertIsNone(review.metrics({'screenshot_reads': 1})['uncached_input_tokens'])
