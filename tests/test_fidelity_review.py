"""Exercise screenshot-backed review against native and source-linked synthetic fixtures."""

from copy import deepcopy
import json
import subprocess
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'document-translation' / 'scripts'))
from ndl_fixtures import native
from test_workflow import PNG
from build_epub import build
import fidelity_review as review
import source_text
from source_files import file_digest, read_json, save_json
from source_text import parse_source, raw_outputs, refresh
from translation_batch import batch_marker, checked_batch, prepare, rebase_batch
from validate import read_project, verify_epub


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
            response = batch_marker(ledger) + '\n[001]\n柱子裂了三道缝。\n[002]\n风声静谧。'
            reviewed = checked_batch(ledger, response, root=self.root)
            save_json(path, rebase_batch(reviewed, self.root, path.parent))
            units.append({'id': unit, 'kind': 'text', 'locator': m.stem})
            batches.append({'id': f'b{i}', 'section': 'chapter', 'title': '章',
                            'path': path.relative_to(self.root).as_posix()})
        self.manifest = self.root / 'manifest.json'
        save_json(self.root / 'editorial.json', {'schema_version': 1, 'glossary': {'entries': []},
                  'punctuation': {'ordinary_dialogue': ['「', '」']}})
        save_json(self.manifest, {'schema_version': 1, 'editorial_profile': 'editorial.json',
                  'document': {'id': 'fixture', 'title': '书', 'source_language': 'ja',
                               'target_language': 'zh-Hans', 'inventory_complete': True},
                  'units': units, 'batches': batches,
                  'source_inventory': {'index': index.name, 'maps': [m.name for m in self.maps], 'complete': True}})
        self.output = self.root / 'reviewed-manifest.json'

    def prepare(self, batch='b1', manifest=None, *, folder=None, source_pages=()):
        path = self.root / 'review' / (folder or batch)
        review.prepare(manifest or self.manifest, batch, path, context={'volume': '风声是贯穿意象。'},
                       source_pages=source_pages)
        packet = read_json(path / 'source.json')
        decision = {'packet': packet['id'], 'checked': packet['group_order'],
                    'screenshots': [p['id'] for p in packet['pages']], 'unresolved': [], 'edits': []}
        return path, packet, decision

    def correct_source(self, *, line_index=0):
        path = self.maps[0]
        document = read_json(path)
        line = document['lines'][line_index]
        evidence = self.root / 'source-crop.png'
        evidence.write_bytes(b'fixture evidence')
        save_json(evidence.with_suffix('.json'), {'page_id': document['page_id'],
                  'lines': [item['id'] for item in document['lines']],
                  'bbox': document['source']['crop_box'], 'source_sha256': document['source']['image_sha256'],
                  'pixel_digest': document['source']['pixel_digest'], 'evidence_sha256': file_digest(evidence)})
        document['reviews'][line['id']] = {
            'pixel_digest': document['source']['pixel_digest'], 'raw_key': document['raw_key'],
            'before': line['raw_text'], 'after': '柱が中央から割れていた。', 'bbox': line['bbox'],
            'decision': 'included', 'reason': 'Recovered 中央から in the print', 'evidence': evidence.name,
            'evidence_sha256': file_digest(evidence),
        }
        save_json(path, refresh(document))

    def test_screenshot_policy_is_inferred_and_published(self):
        for partial in (False, True):
            with self.assertRaisesRegex(ValueError, "published fidelity review missing"):
                build(self.manifest, self.root / 'draft.epub', allow_partial=partial)
        path, _, decision = self.prepare()
        review.stage(self.manifest, path, decision)
        review.publish(self.manifest, self.output, [path])
        published = read_json(self.output)
        self.assertTrue(published['document']['fidelity_review_required'])
        del published['document']['fidelity_review_required']
        save_json(self.output, published)
        batch = read_json(self.batch_paths[0])
        batch["units"][0]["blocks"][0]["target"] = ["审后擅改的译文。"]
        save_json(self.batch_paths[0], batch)
        with self.assertRaisesRegex(ValueError, "published review checkpoint changed"):
            build(self.output, self.root / 'draft.epub', allow_partial=True)
        published['document']['fidelity_review_required'] = False
        save_json(self.output, published)
        self.assertTrue(any("Set fidelity_review_required" in issue
                            for issue in read_project(self.output).fidelity_issues))
        with self.assertRaisesRegex(ValueError, "Set fidelity_review_required"):
            review.status(self.output, 'chapter')

    def test_proof_checks_edits_without_persisting_or_mutating_anything(self):
        original = read_json(self.batch_paths[0])
        blocks = original['units'][0]['blocks']
        blocks.insert(1, {'break': True})
        blocks[2]['target'].append("无人应答。")
        save_json(self.batch_paths[0], original)
        path, packet, decision = self.prepare()
        decision["edits"] = [
            {"block": "u1:1", "before": "裂了三道缝", "after": "出现裂纹", "reason": "No count"},
            {"block": "u1:3", "paragraph": 2, "before": "无人应答。", "after": "", "reason": "Addition"}]
        choice = path / "decision.json"
        save_json(choice, decision)
        command = [sys.executable, "-B", review.__file__, "stage", self.manifest, path, choice, "--proof"]
        before = {p: file_digest(p) for p in self.root.rglob("*") if p.is_file()}
        text = subprocess.check_output(command, encoding="utf-8")
        self.assertEqual(text, "柱子出现裂纹。\n\n风声静谧。\n")
        paired = subprocess.check_output(command + ["--paired"], encoding="utf-8")
        self.assertEqual(paired, text + '\n[u1:1] 柱が割れていた。\n¶1 "裂了三道缝" → "出现裂纹"\n'
                          '[u1:3] 風は静かだった。\n¶2 "无人应答。" → ""\n')
        self.assertNotEqual(subprocess.run(command[:-1] + ["--paired"], capture_output=True).returncode, 0)
        self.assertNotEqual(subprocess.run(command + ["--publish", self.output], capture_output=True).returncode, 0)
        for bad in (dict(checked=["u1:1"]), dict(screenshots=[]), dict(unresolved=["missing"]),
                    dict(packet="stale"), dict(edits=[{**decision["edits"][0], "before": "absent"}])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                review.stage(self.manifest, path, {**decision, **bad}, proof=True)
        self.assertEqual({p: file_digest(p) for p in self.root.rglob("*") if p.is_file()}, before)
        receipt = review.stage(self.manifest, path, decision)
        self.assertEqual(receipt['checked'], packet['group_order'])
        self.assertEqual(review.proof_text(read_json(self.root / receipt['result'])), text.rstrip())

    def test_paired_proof_limits_comparison_to_changed_groups_in_current_order(self):
        self.correct_source()
        path, _, decision = self.prepare()
        proof = review.stage(self.manifest, path, decision, proof=True)
        self.assertEqual(review.stage(self.manifest, path, decision, paired=True, proof=True), proof)
        decision["edits"] = [
            {"block": "u1:1", "before": "裂了三道缝", "after": "中间出现裂纹", "reason": "Recovered phrase"},
            {"block": "u1:1", "before": "柱子", "after": "石柱", "reason": "Context"}]
        text = review.stage(self.manifest, path, decision, paired=True, proof=True)
        self.assertEqual(text.count("柱が中央から割れていた。"), 1)
        self.assertNotIn("風は静かだった。", text)
        self.assertIn("石柱中间出现裂纹。\n风声静谧。", text)
        self.assertEqual(text.count(" → "), 2)
        decision["edits"].append({"block": "u1:2", "before": "风声", "after": "风", "reason": "Context"})
        decision["edits"].reverse()
        text = review.stage(self.manifest, path, decision, paired=True, proof=True)
        self.assertLess(text.index("[u1:1]"), text.index("[u1:2]"))
        self.assertFalse((path / "review.json").exists())

    def test_stage_and_publish_cli_preserves_checks_retry_and_resume(self):
        path, packet, decision = self.prepare()
        choice = path / "decision.json"
        command = [sys.executable, "-B", review.__file__, "stage", self.manifest, path, choice,
                   "--publish", self.output]
        save_json(choice, {**decision, "checked": ["u1:1"]})
        self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
        self.assertFalse(self.output.exists())
        self.assertFalse((path / "review.json").exists())
        decision.update(checked=["u1:1-2"], edits=[{"block": "u1:1", "before": "裂了三道缝",
                                                   "after": "出现裂纹", "reason": "No count given"}])
        save_json(choice, decision)
        result = json.loads(subprocess.check_output(command))
        self.assertEqual(result["edits"], 1)
        self.assertEqual(result["resume"]["next_batch"], "b2")
        self.assertEqual(read_json(path / "review.json")["checked"], packet["group_order"])
        self.assertEqual(read_json(self.output)["batches"][0]["path"], result["staged"])
        self.assertEqual(json.loads(subprocess.check_output(command)), result)
        self.assertNotEqual(read_json(self.manifest)["batches"][0]["path"], result["staged"])

    def test_publish_rejects_new_editorial_blocker(self):
        path, _, decision = self.prepare()
        decision["edits"] = [{"block": "u1:1", "paragraph": 1, "before": "柱子",
                              "after": "「柱子", "reason": "Synthetic unmatched quote"}]
        review.stage(self.manifest, path, decision)
        with self.assertRaisesRegex(ValueError, "blocking editorial findings"):
            review.publish(self.manifest, self.output, [path])
        self.assertFalse(self.output.exists())
        self.assertTrue((path / 'review.json').exists())

    def test_epub_requires_published_reviews_for_every_exported_text_batch(self):
        manifest = read_json(self.manifest)
        manifest['document']['fidelity_review_required'] = True
        save_json(self.manifest, manifest)
        epub = self.root / 'book.epub'
        self.assertFalse(read_project(self.manifest).complete)
        for allow_partial in (False, True):
            with self.assertRaisesRegex(ValueError, 'b1: published fidelity review missing'):
                build(self.manifest, epub, allow_partial=allow_partial)
        self.assertFalse(epub.exists())

        first, _, decision = self.prepare()
        review.stage(self.manifest, first, decision)
        review.publish(self.manifest, self.output, [first])
        with self.assertRaisesRegex(ValueError, 'b2: published fidelity review missing'):
            build(self.output, epub, allow_partial=True)

        second, _, decision = self.prepare('b2', self.output)
        review.stage(self.output, second, decision)
        done = self.root / 'done.json'
        review.publish(self.output, done, [second])
        self.assertTrue(build(done, epub, allow_partial=False).complete)
        original_epub = epub.read_bytes()
        (first / 'review.json').write_text('{}', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'published review checkpoint changed'):
            build(done, epub, allow_partial=False)
        with self.assertRaisesRegex(ValueError, 'published review checkpoint changed'):
            verify_epub(epub, read_project(done))
        self.assertEqual(epub.read_bytes(), original_epub)

    def test_supplement_only_batch_requires_explicit_original_pages(self):
        source = self.root / 'supplement.txt'
        source.write_text('木が折れた。', encoding='utf-8')
        ledger = prepare([source], root=self.root, unit='u1')
        batch = checked_batch(ledger, batch_marker(ledger) + '\n[001]\n树折断了。', root=self.root)
        save_json(self.batch_paths[0], rebase_batch(batch, self.root, self.batch_paths[0].parent))
        path = self.root / 'review' / 'supplement'
        with self.assertRaisesRegex(ValueError, 'original screenshot references'):
            review.prepare(self.manifest, 'b1', path)
        review.prepare(self.manifest, 'b1', path, source_pages=self.maps)
        packet = read_json(path / 'source.json')
        self.assertEqual([page['id'] for page in packet['pages']], [p.stem for p in self.maps])
        self.assertIn(self.image.name, packet['dependencies'])
        source_view = review.preview(path)
        self.assertIn('../supplement.txt#1 木が折れた。', source_view)
        self.assertIn('[1] ../supplement.txt#1 木が折れた。', review.preview(path, compact=True))
        self.assertIn('p00002-l0001', source_view)
        self.assertIn('柱が割れていた。', source_view)
        decision = {'packet': packet['id'], 'checked': ['u1:1'],
                    'screenshots': [p.stem for p in self.maps], 'unresolved': []}
        self.assertEqual(review.stage(self.manifest, path, decision)['result'], 'reviewed/1.json')

    def test_source_view_stands_alone_and_draft_view_verifies_integrity(self):
        self.correct_source()
        path, packet, _ = self.prepare()
        draft = read_json(path / 'draft.json')
        (path / 'draft.json').unlink()
        source = review.preview(path)
        for item in (packet['id'], self.image.name, str(packet['pages'][0]['crop_box']),
                     packet['context']['volume'], '柱が割れていた。', '柱が中央から割れていた。'):
            self.assertIn(item, source)
        self.assertIn('p00001-l0002 風は静かだった。', source)
        self.assertEqual(source.count('風は静かだった。'), 1 + packet['neighbors']['after'].count('風は静かだった。'))
        self.assertNotIn('风声静谧', source)
        self.assertNotIn('裂了三道缝', source)
        self.assertNotIn('revision', source)
        save_json(path / 'draft.json', draft)
        target = review.preview(path, draft=True)
        self.assertIn('[u1:1] 柱子裂了三道缝。', target)
        self.assertIn('after', target)
        self.assertNotIn('柱が', target)
        draft['targets']['u1:2'][0] = '篡改'
        save_json(path / 'draft.json', draft)
        with self.assertRaisesRegex(ValueError, 'Prepared draft changed'):
            review.preview(path, draft=True)
        packet['sources']['u1:1'][0]['text'] = '変更'
        save_json(path / 'source.json', packet)
        for show_draft in (False, True):
            with self.assertRaisesRegex(ValueError, 'Prepared source packet changed'):
                review.preview(path, draft=show_draft)

    def test_compact_cli_preserves_group_order_and_split_paragraphs(self):
        ledger = prepare([self.maps[0]], root=self.root, unit='u1')
        response = batch_marker(ledger) + '\n[001]\n!skip Printed header\n[002]\n风声。\n\n静了。'
        batch = checked_batch(ledger, response, root=self.root)
        save_json(self.batch_paths[0], rebase_batch(batch, self.root, self.batch_paths[0].parent))
        path = self.root / 'review' / 'b1'
        immediate = subprocess.check_output([sys.executable, '-B', review.__file__, 'prepare',
                                             str(self.manifest), 'b1', str(path), '--show'], encoding='utf-8')
        command = [sys.executable, '-B', review.__file__, 'show', str(path)]
        source = subprocess.check_output(command, encoding='utf-8')
        self.assertEqual(immediate, source)
        self.assertLess(source.index('[skip:1] skipped: Printed header'), source.index('[u1:1]'))
        draft = subprocess.check_output(command + ['--draft'], encoding='utf-8')
        self.assertIn('[u1:1 ¶1] 风声。\n[u1:1 ¶2] 静了。', draft)
        compact = subprocess.check_output(command + ['--compact'], encoding='utf-8')
        self.assertIn('@ groups u1:', compact)
        self.assertIn('[skip:1] skipped: Printed header\n@ lines p00001-\nl0001 柱が割れていた。', compact)
        self.assertIn('[1] l0002 風は静かだった。', compact)
        shorter = subprocess.check_output(command + ['--compact', '--draft'], encoding='utf-8')
        self.assertIn('@ groups u1:\n[1 ¶1] 风声。\n[1 ¶2] 静了。', shorter)
        paired = subprocess.check_output(command + ['--compact', '--draft', '--paired'], encoding='utf-8')
        self.assertIn('原 風は静かだった。\n[1 ¶1] 风声。\n[1 ¶2] 静了。', paired)
        self.assertEqual(paired.replace('原 風は静かだった。\n', ''), shorter)
        invalid = subprocess.run(command + ['--paired'], capture_output=True)
        self.assertNotEqual(invalid.returncode, 0)
        self.assertFalse(invalid.stdout)
        packet = read_json(path / 'source.json')
        decision = dict(packet=packet['id'], checked=packet['group_order'], screenshots=[self.maps[0].stem],
                        unresolved=[], edits=[dict(block='u1:1', before='静了', after='很静', reason='State')])
        with self.assertRaisesRegex(ValueError, 'paragraph number'):
            review.stage(self.manifest, path, decision)
        decision['edits'][0]['paragraph'] = 2
        self.assertEqual(review.stage(self.manifest, path, decision)['edits'][0]['paragraph'], 2)

    def test_compact_preview_keeps_cross_page_group_and_exact_locator_for_decisions(self):
        ledger = prepare(self.maps, root=self.root, unit='u1')
        response = batch_marker(ledger) + '\n[001]\n甲\n[002-003]\n乙\n[004]\n丙'
        batch = checked_batch(ledger, response, root=self.root)
        save_json(self.batch_paths[0], rebase_batch(batch, self.root, self.batch_paths[0].parent))
        path = self.root / 'review' / 'b1'
        command = [sys.executable, '-B', review.__file__, 'prepare', str(self.manifest), 'b1', str(path)]
        printed = subprocess.check_output(command + ['--show', '--compact'], encoding='utf-8')
        self.assertEqual(printed.rstrip(), review.preview(path, compact=True))
        self.assertEqual(subprocess.check_output(command + ['--compact'], encoding='utf-8'), printed)
        self.assertIn('@ lines p00001-\n[1] l0001 柱が割れていた。\n[2] l0002 風は静かだった。\n'
                      '@ lines p00002-\nl0001 柱が割れていた。\n[3] l0002 風は静かだった。', printed)
        packet = read_json(path / 'source.json')
        self.assertIn('[u1:2]\np00001-l0002 風は静かだった。\np00002-l0001 柱が割れていた。', review.preview(path))
        change = dict(block='u1:2', before='乙', after='柱子出现裂纹。', reason='Restore the subject')
        decision = dict(packet=packet['id'], checked=['u1:1-3'], screenshots=[m.stem for m in self.maps],
                        unresolved=[], edits=[change])
        change['passages'] = ['l0001']
        with self.assertRaisesRegex(ValueError, 'cite the affected source passages'):
            review.stage(self.manifest, path, decision)
        self.assertIn('[2 ×2] 乙', review.preview(path, draft=True, compact=True))
        self.assertIn('原 風は静かだった。柱が割れていた。\n[2 ×2] 乙',
                      review.preview(path, draft=True, compact=True, paired=True))
        self.assertIn('[u1:2] 乙', review.preview(path, draft=True))
        for invalid in ([], [0], [-1], [3], [True], [1.0], [2, 2], [1, 'p00002-l0001'], [[]]):
            change['passages'] = invalid
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, 'cite the affected'):
                review.stage(self.manifest, path, decision)
        self.assertFalse((path / 'review.json').exists())
        change['passages'] = [2]
        by_position = review.stage(self.manifest, path, decision)
        self.assertEqual(change['passages'], [2])
        self.assertEqual(by_position['edits'][0]['passages'], ['p00002-l0001'])
        change['passages'] = ['p00002-l0001']
        receipt = review.stage(self.manifest, path, decision)
        self.assertEqual(receipt, by_position)
        self.assertEqual(receipt['edits'][0]['source_refs'], [packet['sources']['u1:2'][1]['ref']])

    def test_paired_view_follows_current_source_and_preserves_breaks(self):
        original = read_json(self.batch_paths[0])
        original['units'][0]['blocks'].insert(1, {'break': True})
        save_json(self.batch_paths[0], original)
        self.correct_source()
        path, _, _ = self.prepare()
        paired = review.preview(path, draft=True, paired=True)
        self.assertIn('原 柱が中央から割れていた。\n[u1:1] 柱子裂了三道缝。', paired)
        self.assertIn('!break\n原 風は静かだった。\n[u1:3] 风声静谧。', paired)
        self.assertNotIn('柱が割れていた。', paired)
        self.assertNotIn('裂了三道缝', review.preview(path))
        self.assertEqual(read_json(self.batch_paths[0]), original)

    def test_compact_preview_keeps_distinct_units_in_full(self):
        batch = read_json(self.batch_paths[0])
        batch['units'].append({'id': 'another-unit', 'blocks': [batch['units'][0]['blocks'].pop()]})
        save_json(self.batch_paths[0], batch)
        path, _, _ = self.prepare()
        for side in (False, True):
            printed = review.preview(path, draft=side, compact=True)
            self.assertNotIn('@ groups', printed)
            self.assertIn('[u1:1]', printed)
            self.assertIn('[another-unit:1]', printed)

    def test_register_examples_are_bound_to_the_draft_and_hidden_from_source(self):
        profile = self.root / 'editorial.json'
        note = '第三人称旁白。译例「塔影逐渐隐没在暮色之中。」'
        save_json(profile, read_json(profile) | {'register': note})
        path, packet, decision = self.prepare()
        self.assertNotIn(note, review.preview(path))
        self.assertNotIn(note, json.dumps(packet, ensure_ascii=False))
        self.assertEqual(review.preview(path, draft=True).count(note), 1)
        draft_path = path / 'draft.json'
        draft = read_json(draft_path)
        self.assertEqual(draft['register'], note)
        save_json(draft_path, draft | {'register': '改用另一种语气'})
        with self.assertRaisesRegex(ValueError, 'Prepared draft changed'):
            review.preview(path, draft=True)
        with self.assertRaisesRegex(ValueError, 'Prepared draft changed'):
            review.stage(self.manifest, path, decision)
        save_json(draft_path, draft)
        self.assertEqual(review.stage(self.manifest, path, decision)['edits'], [])
        review.publish(self.manifest, self.output, [path])
        self.assertNotIn(note, self.output.read_text(encoding='utf-8'))
        self.assertFalse(read_project(self.output, strict_receipts=True).source_issues)

    def test_scene_break_survives_review_and_export_without_a_phantom_source_group(self):
        ledger = prepare(self.maps[:1], root=self.root, unit='u1')
        response = batch_marker(ledger) + '\n[001]\n柱子出现裂纹。\n[002]\n!break\n风很静。'
        draft = checked_batch(ledger, response, root=self.root)
        save_json(self.batch_paths[0], rebase_batch(draft, self.root, self.batch_paths[0].parent))
        first, packet, decision = self.prepare()
        self.assertEqual(packet['group_order'], ['u1:1', 'u1:3'])
        self.assertNotIn('!break', review.preview(first))
        self.assertIn('!break\n[u1:3] 风很静。', review.preview(first, draft=True))
        self.assertIn('!break\n[3] 风很静。', review.preview(first, draft=True, compact=True))
        decision['edits'] = [{'block': 'u1:3', 'before': '风很静。', 'after': '风声很轻。',
                              'reason': 'Retain the quiet after the break'}]
        review.stage(self.manifest, first, decision)
        second, _, decision = self.prepare('b2')
        review.stage(self.manifest, second, decision)
        review.publish(self.manifest, self.output, [first, second])
        project = read_project(self.output, strict_receipts=True)
        self.assertTrue(project.complete)
        book = self.root / 'scene.epub'
        build(self.output, book, allow_partial=False)
        verify_epub(book, project)
        with ZipFile(book) as archive:
            text = ''.join(archive.read(p).decode('utf-8') for p in archive.namelist() if p.endswith('.xhtml'))
        self.assertEqual(text.count('<hr/>'), 1)
        self.assertLess(text.index('柱子出现裂纹。'), text.index('<hr/>'))
        self.assertLess(text.index('<hr/>'), text.index('风声很轻。'))
        self.assertNotIn('!break', text)

    def test_register_is_optional_and_new_packets_adopt_current_profile(self):
        old, packet, _ = self.prepare()
        self.assertNotIn('register', read_json(old / 'draft.json'))
        profile = self.root / 'editorial.json'
        save_json(profile, read_json(profile) | {'register': '  口吻随叙述者而变。 '})
        new, revised, _ = self.prepare(folder='revised')
        self.assertNotEqual(revised['id'], packet['id'])
        self.assertEqual(packet['sources'], revised['sources'])
        self.assertNotIn('口吻随叙述者而变。', review.preview(old, draft=True))
        self.assertEqual(read_json(new / 'draft.json')['register'], '口吻随叙述者而变。')

    def test_invalid_register_is_reported_before_writing_a_packet(self):
        profile = self.root / 'editorial.json'
        save_json(profile, read_json(profile) | {'register': ['旁白平实']})
        with self.assertRaisesRegex(ValueError, 'register note'):
            read_project(self.manifest)
        with self.assertRaisesRegex(ValueError, 'register note'):
            self.prepare()
        self.assertFalse((self.root / 'review' / 'b1' / 'source.json').exists())

    def test_review_selects_terms_from_current_source_and_respects_manual_glossary(self):
        profile = self.root / 'editorial.json'
        terms = [
            {'source': '柱', 'target': '立柱', 'status': 'provisional'},
            {'source': '雨', 'target': '雨滴', 'status': 'verified'},
        ]
        save_json(profile, read_json(profile) | {'glossary': {'entries': terms}, 'register': '旁白平实'})
        path, _, _ = self.prepare()
        self.assertNotIn('立柱', review.preview(path))
        self.assertEqual(read_json(path / 'draft.json')['glossary'], {'provisional': {'柱': '立柱'}})
        self.assertEqual(review.preview(path, draft=True).count('立柱'), 1)
        manual = self.root / 'manual'
        context = {'glossary': {'柱': '廊柱'}, 'chapter': '引文\u2028[3] 续\u2029后'}
        review.prepare(self.manifest, 'b1', manual, context=context)
        for compact in (True, False):
            view = review.preview(manual, compact=compact)
            line = next(line for line in view.splitlines() if line.startswith('context '))
            self.assertEqual(json.loads(line.removeprefix('context ')), context)
        self.assertIn('廊柱', review.preview(manual))
        self.assertNotIn('glossary', read_json(manual / 'draft.json'))
        self.assertIn('旁白平实', review.preview(manual, draft=True))

    def test_validation_reuses_reads_only_inside_one_snapshot(self):
        with patch.object(source_text, 'source_document', wraps=source_text.source_document) as read_map, \
                patch('source_inventory.source_document', side_effect=AssertionError('reopened map')), \
                patch('source_inventory.file_digest', side_effect=AssertionError('reopened image')):
            project = read_project(self.manifest)
            self.assertEqual(project.source_scope, 'complete')
            self.assertEqual(read_map.call_count, 2)
        self.correct_source()
        self.assertTrue(read_project(self.manifest).source_issues)
        self.image.write_bytes(b'changed')
        changed = read_project(self.manifest)
        self.assertTrue(changed.scope_issues)
        self.assertTrue(any('capture changed' in issue['reason'] for issue in changed.source_issues))

    def test_benchmark_replays_both_checkouts_without_changing_project(self):
        packets = []
        for batch in ('b1', 'b2'):
            path, _, decision = self.prepare(batch)
            review.stage(self.manifest, path, decision)
            packets.append(path)
        review.publish(self.manifest, self.output, packets)
        ledger = self.root / 'ledger.json'
        save_json(ledger, prepare(self.maps, root=self.root, unit='measurement'))
        script = Path(__file__).resolve().parents[1] / 'experiments' / 'benchmark_translation.py'

        def inventory():
            return {p: file_digest(p) for p in self.root.rglob('*') if p.is_file()}

        before = inventory()
        data = json.loads(subprocess.check_output([
            sys.executable, '-B', script, self.output, '--runs', '2', '--baseline', Path(review.__file__).parent,
            '--ledgers', ledger], cwd=self.root))
        self.assertEqual(before, inventory())
        self.assertEqual(data['text_unit'], 'characters')
        self.assertEqual(data['views']['packets'], 2)
        self.assertEqual(data['views']['ledgers'], 1)
        self.assertLess(data['views']['source_view'], data['views']['source_json'])
        self.assertGreater(data['views']['draft_paired'], data['views']['draft_compact'])
        self.assertLess(data['views']['numbered_compact'], data['views']['numbered'])
        self.assertLess(data['views']['numbered_rows'], data['views']['numbered_compact'])
        for key in ('current', 'baseline'):
            self.assertEqual(len(data['validation'][key]['seconds']), 2)

    def test_source_refresh_and_minimal_edit_publish_without_mutating_baseline(self):
        original_manifest = self.manifest.read_bytes()
        original_batch = self.batch_paths[0].read_bytes()
        self.correct_source()
        self.assertFalse(read_project(self.manifest).complete)
        path, packet, decision = self.prepare()
        self.assertNotIn('裂了三道缝', str(packet))
        self.assertEqual(packet['sources']['u1:1'][0]['text'], '柱が中央から割れていた。')
        self.assertEqual(packet['pages'][0]['raw'][0]['raw_text'], '柱が割れていた。')
        self.assertIn('after', read_json(path / 'draft.json')['neighbors'])
        decision['edits'] = [{'block': 'u1:1', 'before': '裂了三道缝',
                              'after': '中部有裂纹', 'reason': '中央から gives position and no crack count'}]
        receipt = review.stage(self.manifest, path, decision)
        self.assertEqual(receipt['edits'][0]['paragraph'], 1)
        self.assertNotIn('paragraph', decision['edits'][0])
        self.assertEqual(review.stage(self.manifest, path, decision), receipt)
        self.assertEqual(len(receipt['source_updates']), 1)
        result = review.publish(self.manifest, self.output, [path])
        self.assertEqual(result['next_batch'], 'b2')
        self.assertEqual(result['first_anchor']['passage'], 'p00002-l0001')
        self.assertFalse(read_project(self.output).complete)
        second_path, _, second_decision = self.prepare('b2', self.output)
        review.stage(self.output, second_path, second_decision)
        done = self.root / 'both-reviewed.json'
        review.publish(self.output, done, [second_path])
        self.assertTrue(read_project(done).complete)
        self.assertEqual(self.manifest.read_bytes(), original_manifest)
        self.assertEqual(self.batch_paths[0].read_bytes(), original_batch)
        targets = review.text_blocks(read_json(self.root / receipt['result']))
        self.assertEqual([b['target'] for b in targets.values()], [['柱子中部有裂纹。'], ['风声静谧。']])
        self.assertEqual(read_json(self.output)['batches'][1], read_json(self.manifest)['batches'][1])
        self.assertEqual(review.publish(self.manifest, self.output, [path]), result)

    def test_checked_ranges_are_explicit_and_expand_only_at_stage(self):
        self.assertEqual(review.expand_checked(['01-a:1-2'], 2), ['01-a:1', '01-a:2'])
        path, packet, decision = self.prepare()
        for invalid in (['u1:1-3'], ['u1:1-2', 'u1:2'], ['u1:2-1'], ['u1:2'], ['skip:1-2'],
                        ['u1:1-9999999999'], ['u1:1-u2:2'], ['u1:01-2'], [None], 'all'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                review.stage(self.manifest, path, decision | {'checked': invalid})
            self.assertFalse((path / 'review.json').exists())
        decision['checked'] = ['u1:1-2']
        record = review.stage(self.manifest, path, decision)
        self.assertEqual(record['checked'], packet['group_order'])
        self.assertEqual(decision['checked'], ['u1:1-2'])
        # A compact declaration cannot stand in for the expanded audit trail.
        from review_checks import verify_coverage
        with self.assertRaisesRegex(ValueError, 'every packet group'):
            verify_coverage(packet, decision)

    def test_checked_range_cannot_cover_intervening_skip(self):
        ledger = prepare(self.maps, root=self.root, unit='u1')
        response = batch_marker(ledger) + '\n[001]\n甲\n[002]\n!skip Header\n[003]\n乙\n[004]\n丙'
        batch = checked_batch(ledger, response, root=self.root)
        save_json(self.batch_paths[0], rebase_batch(batch, self.root, self.batch_paths[0].parent))
        path, packet, decision = self.prepare()
        with self.assertRaisesRegex(ValueError, 'every packet group'):
            review.stage(self.manifest, path, decision | {'checked': ['u1:1-3']})
        decision['checked'] = ['u1:1', 'skip:2', 'u1:2-3']
        self.assertEqual(review.stage(self.manifest, path, decision)['checked'], packet['group_order'])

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

    def enable_required_review(self):
        manifest = read_json(self.manifest)
        manifest['document']['fidelity_review_required'] = True
        save_json(self.manifest, manifest)

    def test_stage_binds_the_entire_draft_and_rejects_old_packets(self):
        path, packet, decision = self.prepare()
        draft_path = path / 'draft.json'
        original = read_json(draft_path)
        changes = {
            'targets': original['targets'] | {'u1:1': ['不是同一份译文。']},
            'neighbors': {'after': ['改写相邻段落。']},
            'id': 'another packet',
        }
        for key, value in changes.items():
            with self.subTest(key=key):
                save_json(draft_path, original | {key: value})
                with self.assertRaisesRegex(ValueError, 'Prepared draft changed'):
                    review.stage(self.manifest, path, decision)
                self.assertFalse((path / 'review.json').exists())
                self.assertEqual(list(self.batch_paths[0].parent.glob('*-fidelity-*.json')), [])
        draft_path.unlink()
        with self.assertRaisesRegex(ValueError, 'Cannot read the prepared draft'):
            review.stage(self.manifest, path, decision)
        draft_path.write_text(json.dumps(original, sort_keys=True), encoding='utf-8')
        source_path = path / 'source.json'
        save_json(source_path, packet | {'schema_version': 1})
        with self.assertRaisesRegex(ValueError, 'Unsupported fidelity packet version'):
            review.stage(self.manifest, path, decision)
        source_path.write_text(json.dumps(packet, sort_keys=True), encoding='utf-8')
        self.assertEqual(review.stage(self.manifest, path, decision)['result'], 'reviewed/1.json')

    def test_publish_rejects_inexact_coverage_before_writing_a_manifest(self):
        first, _, decision = self.prepare()
        review.stage(self.manifest, first, decision)
        second, _, decision = self.prepare('b2', source_pages=self.maps)
        receipt = review.stage(self.manifest, second, decision)
        receipt_path = second / 'review.json'
        for key in ('checked', 'screenshots'):
            values = receipt[key]
            for replacement in ([], values[:1], values[::-1], values + values, values + ['unexpected']):
                with self.subTest(key=key, replacement=replacement):
                    save_json(receipt_path, receipt | {key: replacement})
                    with self.assertRaisesRegex(ValueError, 'every packet group and screenshot'):
                        review.publish(self.manifest, self.output, [first, second])
                    self.assertFalse(self.output.exists())

    def test_export_and_later_publication_reject_truncated_published_receipt_even_with_new_hash(self):
        self.enable_required_review()
        first, _, decision = self.prepare()
        receipt = review.stage(self.manifest, first, decision)
        second, _, decision = self.prepare('b2')
        review.stage(self.manifest, second, decision)
        review.publish(self.manifest, self.output, [first, second])
        epub_path = self.root / 'book.epub'
        self.assertTrue(build(self.output, epub_path, allow_partial=False).complete)
        before = epub_path.read_bytes()
        receipt_path = first / 'review.json'
        save_json(receipt_path, receipt | {'checked': receipt['checked'][:1]})
        manifest = read_json(self.output)
        manifest['fidelity_review']['b1']['sha256'] = file_digest(receipt_path)
        save_json(self.output, manifest)
        for partial in (False, True):
            with self.assertRaisesRegex(ValueError, 'every packet group and screenshot'):
                build(self.output, epub_path, allow_partial=partial)
        with self.assertRaisesRegex(ValueError, 'every packet group and screenshot'):
            verify_epub(epub_path, read_project(self.output))
        successor = self.root / 'successor.json'
        with self.assertRaisesRegex(ValueError, 'every packet group and screenshot'):
            review.publish(self.output, successor, [second])
        self.assertFalse(successor.exists())
        self.assertEqual(epub_path.read_bytes(), before)

    def add_nontext_batches(self):
        manifest = read_json(self.manifest)
        manifest['document']['fidelity_review_required'] = True
        # This fixture tests manifest unit kinds independently of the source-inventory artwork audit.
        del manifest['source_inventory']
        figure = self.root / 'figure.png'
        figure.write_bytes(PNG)
        manifest['figures'] = [{'id': 'art', 'unit': 'illustration', 'path': figure.name, 'alt': '插图'}]
        for position, kind in ((0, 'blank'), (2, 'illustration')):
            path = self.root / f'{kind}.json'
            blocks = [{'figure': 'art'}] if kind == 'illustration' else []
            save_json(path, {'units': [{'id': kind, 'blocks': blocks}]})
            manifest['units'].insert(position, {'id': kind, 'kind': kind, 'locator': kind})
            manifest['batches'].insert(position, {'id': kind, 'section': 'chapter', 'title': '章', 'path': path.name})
        save_json(self.manifest, manifest)

    def test_status_and_publish_skip_blank_and_illustration_batches(self):
        self.add_nontext_batches()
        self.assertEqual(review.status(self.manifest, 'chapter')['next_batch'], 'b1')
        self.assertEqual(review.status(self.manifest, 'chapter', start='illustration')['next_batch'], 'b2')
        first, _, decision = self.prepare()
        review.stage(self.manifest, first, decision)
        second, _, decision = self.prepare('b2')
        review.stage(self.manifest, second, decision)
        for directories in ([second, first], [first, first]):
            with self.assertRaisesRegex(ValueError, 'consecutive text review packets'):
                review.publish(self.manifest, self.output, directories)
        self.assertIsNone(review.publish(self.manifest, self.output, [first, second])['next_batch'])
        self.assertIsNone(review.status(self.output, 'chapter', start='blank')['next_batch'])
        self.assertTrue(read_project(self.output).complete)

    def test_status_returns_the_first_changed_source_including_skipped_groups(self):
        self.enable_required_review()
        ledger = prepare([self.maps[0]], root=self.root, unit='u1')
        response = batch_marker(ledger) + '\n[001]\n柱子裂开。\n[002]\n!skip Decorative text'
        batch = checked_batch(ledger, response, root=self.root)
        save_json(self.batch_paths[0], rebase_batch(batch, self.root, self.batch_paths[0].parent))
        first, _, decision = self.prepare()
        review.stage(self.manifest, first, decision)
        second, _, decision = self.prepare('b2')
        review.stage(self.manifest, second, decision)
        review.publish(self.manifest, self.output, [first, second])
        self.correct_source(line_index=1)
        status = review.status(self.output, 'chapter')
        self.assertEqual(status['next_batch'], 'b1')
        self.assertEqual(status['first_anchor']['passage'], 'p00001-l0002')
        self.assertEqual(status['reason'], 'source_changed')
        self.assertIsNone(review.status(self.output, 'chapter', start='b2')['next_batch'])
        with self.assertRaisesRegex(ValueError, 'Source review required'):
            build(self.output, self.root / 'blocked.epub', allow_partial=True)
        fresh, _, decision = self.prepare(manifest=self.output, folder='b1-corrected')
        review.stage(self.output, fresh, decision)
        done = self.root / 'corrected.json'
        self.assertIsNone(review.publish(self.output, done, [fresh])['next_batch'])
        self.assertTrue(read_project(done).complete)

    def test_cli_review_publish_and_epub_round_trip(self):
        self.add_nontext_batches()
        scripts = Path(review.__file__).parent

        def cli(script, *args):
            result = subprocess.run([sys.executable, '-B', str(scripts / script), *map(str, args)],
                                    cwd=self.root, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout if script == 'build_epub.py' else json.loads(result.stdout)

        current = self.manifest
        for batch, unit in (('b1', 'u1'), ('b2', 'u2')):
            path = self.root / 'cli' / batch
            receipt = cli('fidelity_review.py', 'prepare', current, batch, path)
            packet = read_json(path / 'source.json')
            decision = {'packet': receipt['packet'], 'checked': packet['group_order'],
                        'screenshots': [page['id'] for page in packet['pages']], 'unresolved': []}
            if batch == 'b1':
                decision['edits'] = [{'block': f'{unit}:1', 'paragraph': 1, 'before': '裂了三道缝',
                                      'after': '出现裂纹', 'reason': 'The source gives no crack count'}]
            save_json(path / 'decision.json', decision)
            cli('fidelity_review.py', 'stage', current, path, path / 'decision.json')
            successor = self.root / f'{batch}-cli.json'
            cli('fidelity_review.py', 'publish', current, successor, path)
            current = successor
        self.assertIsNone(cli('fidelity_review.py', 'status', current, 'chapter')['next_batch'])
        epub = self.root / 'cli.epub'
        cli('build_epub.py', current, epub)
        self.assertTrue(cli('validate.py', current, '--epub', epub)['epub_verified'])
        original = epub.read_bytes()
        self.correct_source()
        status = cli('fidelity_review.py', 'status', current, 'chapter')
        self.assertEqual((status['next_batch'], status['reason']), ('b1', 'source_changed'))
        with self.assertRaisesRegex(ValueError, 'Source review required'):
            build(current, epub, allow_partial=True)
        self.assertEqual(epub.read_bytes(), original)

    def test_telemetry_rejects_double_counted_reasoning(self):
        with self.assertRaisesRegex(ValueError, 'included in output'):
            review.metrics({'output_tokens': 7, 'reasoning_tokens': 8})
        self.assertIsNone(review.metrics({'screenshot_reads': 1})['uncached_input_tokens'])
