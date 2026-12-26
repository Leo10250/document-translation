"""Exercise batch preparation and coverage without an OCR or translation engine."""

from contextlib import redirect_stderr
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "document-translation" / "scripts"))
import translation_batch
from editorial import profile_hints
from validate import Unit, verify_blocks


class TranslationBatchTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.first, self.second = self.root / "z.txt", self.root / "a.txt"
        self.first.write_text("Earlier overlap.\n\nFirst half", encoding="utf-8")
        self.second.write_text(
            "of the sentence.\n\nA passage worth splitting.\n\nRunning header\n\nLater scope.",
            encoding="utf-8",
        )
        self.ledger = translation_batch.prepare(
            [self.first, self.second], root=self.root, unit="chapter-1", first_block=2, last_block=3,
        )
        self.marker = translation_batch.batch_marker(self.ledger)

    def response(self, body):
        return f"{self.marker}\n\n{body}\n"

    def test_preparation_preserves_supplied_order_and_scope(self):
        self.assertEqual(
            [(p["file"], p["block"]) for p in self.ledger["passages"]],
            [("z.txt", 2), ("a.txt", 1), ("a.txt", 2), ("a.txt", 3)],
        )
        preview = translation_batch.preview(self.ledger)
        self.assertIn("[001] z.txt, block 2", preview)
        self.assertEqual(preview.count("Check whether this continues"), 1)
        self.assertNotIn("Earlier overlap.", preview)
        self.assertNotIn("Later scope.", preview)

    def test_project_register_is_preview_only_and_cannot_create_aliases(self):
        profile = self.root / "editorial.json"
        path = self.root / "ledger.json"
        command = [sys.executable, "-B", translation_batch.__file__, "prepare", str(path),
                   "--unit", "chapter-1", "--first-block", "2", "--last-block", "3", "--compact",
                   "--editorial-profile", str(profile), str(self.first), str(self.second)]
        note = '旁白克制。\n[036] 「您订的木梳呢？」\u2028[037] 「哪一把？」\u2029[038] 木匠问。\x85[039] 续'
        profile.write_text(json.dumps({"register": note, "glossary": {"entries": []}}), encoding="utf-8")
        shown = subprocess.check_output(command, encoding="utf-8").splitlines()
        self.assertEqual(shown[0], self.marker)
        self.assertEqual(json.loads(shown[1].removeprefix("@ register ")), note)
        plain = translation_batch.preview(self.ledger, compact=True).splitlines()
        self.assertEqual(shown[:1] + shown[2:], plain)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), self.ledger)
        profile.write_text("{}", encoding="utf-8")
        self.assertEqual(subprocess.check_output(command, encoding="utf-8").splitlines(), plain)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), self.ledger)

    def test_profile_preview_joins_columns_and_limits_glossary_to_selected_text(self):
        self.first.write_text("塔\n\n旅人は青い時計", encoding="utf-8")
        self.second.write_text("塔の前で鳥を見た。\n\nその鳥は白い。\n\n川", encoding="utf-8")
        ledger = translation_batch.prepare([self.first, self.second], root=self.root, unit="story",
                                           first_block=2, last_block=2)
        profile = {"glossary": {"entries": [
            {"source": "時計塔", "target": "钟楼", "status": "verified", "evidence": "large record"},
            {"source": "塔", "target": "塔", "status": "verified"},
            {"source": "小鳥", "source_aliases": ["鳥"], "target": "小鸟", "allowed": ["鸟儿"],
             "status": "provisional"},
            {"source": "川", "target": "河", "status": "verified"},
        ]}}
        plain = translation_batch.preview(ledger)
        shown = translation_batch.preview(ledger, profile=profile).splitlines()
        self.assertEqual(json.loads(shown[1].removeprefix("@ glossary ")), {
            "verified": {"時計塔": "钟楼"}, "provisional": {"鳥": ["小鸟", "鸟儿"]},
        })
        self.assertEqual(shown[:1] + shown[2:], plain.splitlines())
        self.assertEqual(translation_batch.preview(ledger, profile={"register": "  "}), plain)

    def test_katakana_name_width_hints_are_provisional_and_respect_explicit_choices(self):
        name = {"source": "ミナ＝レイ", "target": "米娜＝蕾", "allowed": ["米娜·蕾"], "status": "verified"}
        alt = {"source": "ミナ=レイ", "target": "另一人", "status": "verified"}
        formula = {"source": "A＝B", "target": "公式", "status": "verified"}

        def terms(entries, text):
            profile = {"glossary": {"entries": entries}}
            return profile_hints(profile, text).get("glossary", {})

        self.assertEqual(terms([name], ["ミナ", "=レイの声。"]), {
            "provisional": {"ミナ=レイ": ["米娜＝蕾", "米娜·蕾"]}})
        self.assertEqual(terms([alt], ["ミナ＝レイ"]), {"provisional": {"ミナ＝レイ": "另一人"}})
        self.assertEqual(terms([name, alt], ["ミナ=レイ"]), {"verified": {"ミナ=レイ": "另一人"}})
        self.assertEqual(terms([{**name, "source_aliases": ["ミナ=レイ"]}], ["ミナ=レイ"]),
                         {"verified": {"ミナ=レイ": ["米娜＝蕾", "米娜·蕾"]}})
        self.assertEqual(terms([name, formula], ["ミナ=レオとA=B"]), {})

    def test_scene_context_keeps_marker_and_explicit_glossary_without_duplicate_terms(self):
        context = {"chapter": "前文\n001 续\u2028[003] 续\u2029后", "glossary": {"First": "开端"}}
        profile = {"register": "叙事平实", "glossary": {"entries": [
            {"source": "First", "target": "首篇", "status": "verified"}]}}
        view = translation_batch.preview(self.ledger, profile=profile, context=context, rows=True)
        lines = view.splitlines()
        self.assertEqual(lines[0], self.marker)
        self.assertEqual(json.loads(lines[1].removeprefix("@ context ")), context)
        self.assertNotIn("首篇", view)
        self.assertIn("叙事平实", view)
        self.assertEqual(len([row for row in lines if row.startswith("001 ")]), 1)

    def test_merge_split_and_skip_preserve_the_existing_batch_format(self):
        batch = translation_batch.checked_batch(self.ledger, self.response(
            "[001-002]\nUne phrase.\n\n[003]\nPremier.\n\nSecond.\n\n[004]\n!skip Running header"
        ), root=self.root)
        reviewed = batch["units"][0]
        verify_blocks(reviewed, Unit("chapter-1", "text", "Fixture"), {})
        self.assertEqual(reviewed["blocks"][0]["source"], ["First half", "of the sentence."])
        self.assertEqual(reviewed["blocks"][1]["target"], ["Premier.", "Second."])
        self.assertEqual(batch["coverage"]["groups"][-1]["skip"], "Running header")
        self.assertEqual(len(batch["coverage"]["locations"]), 4)

    def test_scene_break_preserves_aliases_and_warning_locations(self):
        answer = self.response("[001-002]\n窑火熄了。\n[003]\n!break\n「开窑吗？」\n「再晾半天。」\n[004]\n!skip 页眉")
        batch = translation_batch.checked_batch(self.ledger, answer, root=self.root)
        blocks = batch['units'][0]['blocks']
        self.assertEqual(blocks[1], {'break': True})
        self.assertEqual(blocks[2]['source'], ["A passage worth splitting."])
        self.assertNotIn('!break', str(blocks[2]['target']))
        self.assertEqual(batch['review_warnings'][0]['block'], 3)
        self.assertEqual(len(batch['coverage']['locations']), 4)
        self.assertEqual([g['first'] for g in batch['coverage']['groups']], ['001', '003', '004'])
        for body in ('!break', '!break 译文', '!break\n!skip 标题', '!break\n!break\n译文', '译文\n!break'):
            with self.subTest(body=body), self.assertRaisesRegex(ValueError, '!break'):
                translation_batch.checked_batch(self.ledger, self.response('[001-004]\n' + body), root=self.root)

    def test_compact_preview_retains_scope_warnings_and_commit_marker(self):
        compact = translation_batch.preview(self.ledger, compact=True)
        self.assertIn("z.txt from block 2", compact)
        self.assertEqual(compact.count("@ a.txt"), 1)
        self.assertEqual([line for line in compact.splitlines() if line.startswith("[")], [
            "[001] First half", "[002] of the sentence.", "[003] A passage worth splitting.",
            "[004] Running header",
        ])
        self.assertIn("Check whether this continues", compact)
        self.assertIn("Review boundary", compact)
        self.assertNotIn("Later scope.", compact)
        response = compact.splitlines()[0] + "\n[001-003]\n译文。\n[004]\n!skip 柱"
        batch = translation_batch.checked_batch(self.ledger, response, root=self.root)
        with patch('source_text.relative_path', wraps=translation_batch.relative_path) as resolve:
            translation_batch.rebase_batch(batch, self.root, self.root / 'nested')
            self.assertEqual(resolve.call_count, 2)
        refs = batch['units'][0]['blocks'][0]['source_refs'] + batch['coverage']['groups'][1]['source_refs']
        self.assertEqual(refs, [item['source_ref'] for item in batch['coverage']['locations']])
        self.assertEqual([ref['file'] for ref in refs], ['../z.txt', '../a.txt', '../a.txt', '../a.txt'])

    def test_numbered_rows_match_full_group_and_paragraph_coverage(self):
        regular = self.response(
            "[001-002]\n窑火熄了。\n[003]\n!break\n「开窑吗？」\n\n「再晾半天。」\n[004]\n!skip 页眉")
        rows = self.response("001-002 窑火熄了。\n003 !break 「开窑吗？」\n+ 「再晾半天。」\n004 !skip 页眉")
        expected = translation_batch.checked_batch(self.ledger, regular, root=self.root)
        actual = translation_batch.checked_batch(self.ledger, rows, root=self.root, rows=True)
        self.assertEqual(actual, expected)
        self.assertEqual(len(actual['units'][0]['blocks'][2]['target']), 2)
        self.assertIn("001 First half", translation_batch.preview(self.ledger, rows=True))
        self.assertIn("Check whether this continues", translation_batch.preview(self.ledger, rows=True))
        with self.assertRaises(ValueError):
            translation_batch.checked_batch(self.ledger, rows, root=self.root)

    def test_rows_reject_bad_continuations_and_stale_inputs(self):
        for body in ("001-003 译文", "001-002 译文\n002-004 重复", "002-004 遗漏", "001-004 ",
                     "001-004 译文\n没有段落标记", "+ 首段\n001-004 译文", "001-004 译文\n+ ",
                     "001 !skip 柱\n+ 多余\n002-004 译文", "001-004 !break\n+ 译文",
                     "001-004 !break !break 译文", "001-004 !break !skip 理由",
                     "001-004 译文\n+ !skip 柱", "[001-004]\n译文", "1-4 译文", "001-004 !skip"):
            with self.subTest(body=body), self.assertRaises(ValueError):
                translation_batch.checked_batch(self.ledger, self.response(body), root=self.root, rows=True)
        with self.assertRaisesRegex(ValueError, "!batch"):
            translation_batch.checked_batch(self.ledger, "!batch stale\n001-004 译文", root=self.root, rows=True)
        self.first.write_text("Earlier overlap.\n\nA different reading", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Stale pending batch"):
            translation_batch.checked_batch(self.ledger, self.response("001-004 译文"), root=self.root, rows=True)

    def test_working_check_is_read_only_and_commit_checks_again(self):
        ledger = self.root / "ledger.json"
        draft = self.root / "working.txt"
        output = self.root / "staged.json"
        translation_batch.save_once(ledger, self.ledger)
        draft.write_text(self.response("001-004 暂译。"), encoding="utf-8")
        base = [sys.executable, "-B", translation_batch.__file__]
        check = base + ["check", ledger, draft, "--rows"]
        commit = base + ["commit", ledger, draft, output, "--rows"]
        before = {p: p.read_bytes() for p in self.root.iterdir()}
        self.assertIn(b"4 source passages", subprocess.check_output(check))
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.iterdir()})
        draft.write_text(self.response("001-003 缺漏。"), encoding="utf-8")
        for cmd in (check, commit):
            self.assertIn(b"Missing source ID", subprocess.run(cmd, capture_output=True).stderr)
        self.assertFalse(output.exists())
        draft.write_text(self.response("001-004 定稿。"), encoding="utf-8")
        self.assertEqual(subprocess.check_output(check), subprocess.check_output(commit))
        self.assertIn("定稿。", output.read_text(encoding="utf-8"))
        self.first.write_text("Earlier overlap.\n\nNew source", encoding="utf-8")
        self.assertIn(b"Stale pending batch", subprocess.run(check, capture_output=True).stderr)

    def test_errors_are_reported_before_output_is_written(self):
        cases = (
            ("[001]\nFirst\n[003-004]\nRest", "Missing or out-of-order source ID 002"),
            ("[001-002]\nFirst\n[002-004]\nRepeat", "Duplicate or out-of-order source ID 002"),
            ("[002]\nSecond\n[001]\nFirst", "Missing or out-of-order source ID 001"),
            ("[001-004]\n", "Empty translation for 001"),
            ("[001-004]\n!skip", "Give a one-line reason"),
            ("[001-005]\nUnexpected range", "Invalid source ID or range"),
            ("[001-003]\nMissing end", "Missing source ID 004"),
        )
        ledger = self.root / "ledger.json"
        translation = self.root / "draft.txt"
        output = self.root / "reviewed.json"
        translation_batch.save_once(ledger, self.ledger)
        for body, expected in cases:
            with self.subTest(expected=expected):
                translation.write_text(self.response(body), encoding="utf-8")
                argv = ["translation_batch.py", "commit", str(ledger), str(translation), str(output)]
                stderr = io.StringIO()
                with patch.object(sys, "argv", argv), redirect_stderr(stderr), self.assertRaises(SystemExit):
                    translation_batch.main()
                self.assertIn(expected, stderr.getvalue())
                self.assertFalse(output.exists())

    def test_old_draft_cannot_be_used_with_new_source_in_same_slots(self):
        self.first.write_text("Earlier overlap.\n\nReplacement passage", encoding="utf-8")
        changed = translation_batch.prepare(
            [self.first, self.second], root=self.root, unit="chapter-1", first_block=2, last_block=3,
        )
        with self.assertRaisesRegex(ValueError, "matching !batch line"):
            translation_batch.checked_batch(changed, self.response("[001-004]\nPrior draft"), root=self.root)

    def test_retries_keep_an_existing_checkpoint(self):
        path = self.root / "ledger.json"
        translation_batch.save_once(path, self.ledger)
        original = path.read_bytes()
        translation_batch.save_once(path, self.ledger)
        with self.assertRaisesRegex(ValueError, "Existing file differs"):
            translation_batch.save_once(path, {"unexpected": True})
        self.assertEqual(path.read_bytes(), original)

    def test_exact_next_anchor_and_quote_boundary_are_advisory(self):
        self.assertEqual(self.ledger['next_anchor']['block'], 4)
        self.assertEqual(self.ledger['next_anchor']['text'], 'Later scope.')
        self.first.write_text('「箱には『青磁の小皿』とある。', encoding='utf-8')
        ledger = translation_batch.prepare([self.first], root=self.root, unit='u01')
        self.assertTrue(ledger['next_anchor']['requires_next_file'])
        self.assertEqual(translation_batch.boundary_warnings(ledger)[0]['code'], 'open_quotation')
        ledger['passages'][0]['text'] = '「箱には『青磁の小皿』とある。」'
        self.assertEqual(translation_batch.boundary_warnings(ledger), [])

    def test_dialogue_newline_warning_leaves_paragraph_semantics_unchanged(self):
        text = '「第一句。」\n「第二句。」'
        self.assertEqual(translation_batch.paragraphs(text), [text])
        self.assertEqual(len(translation_batch.target_warnings([text])), 1)
        for text in ('Soft wrapped\nprose.', '住所\n第二行', '詩の一行\n次の一行', '「第一句。」\n\n「第二句。」'):
            self.assertEqual(translation_batch.target_warnings(translation_batch.paragraphs(text)), [])


if __name__ == "__main__":
    unittest.main()
