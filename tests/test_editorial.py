"""Regression checks for editorial enforcement at the export boundary."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "document-translation" / "scripts"))
from build_epub import build
from editorial import check_editorial
from source_files import save_json
from validate import read_project, verify_epub


class EditorialTests(unittest.TestCase):
    def setUp(self):
        self.profile = {"schema_version": 1,
                        "glossary": {"entries": [
                            {"source": "境界錠", "target": "界锁", "status": "verified", "forbidden": ["边境锁"]},
                            {"source": "錠", "target": "锁", "status": "provisional"}]},
                        "punctuation": {"ordinary_dialogue": ["「", "」"], "special_dialogue": ["『", "』"],
                                        "forbidden_marks": ["“", "”"], "terminal_before_close": ["、"],
                                        "allow_quotes_across_paragraphs": True}}

    def test_source_alias_coverage_and_edit_invalidates_exception(self):
        block = {"source": ["境界", "錠"], "target": ["用边境锁。"]}
        issues = check_editorial(self.profile, [("ch", [block])])
        self.assertEqual(len(issues), 1)
        self.assertTrue(issues[0]["blocking"])
        self.assertEqual(issues[0]["source"], "境界錠")
        self.profile["glossary"]["exceptions"] = [
            {"source":"境界錠", "reason":"This passage quotes a misleading nickname",
             "block_digest":issues[0]["block_digest"]}]
        self.assertFalse(check_editorial(self.profile, [("ch",[block])]))
        block["target"] = ["请用边境锁。"]
        self.assertTrue(check_editorial(self.profile, [("ch",[block])])[0]["blocking"])

    def test_glossary_split_across_blocks_is_advisory(self):
        from editorial import check_editorial
        profile = {"schema_version": 1, "glossary": {"entries": [
            {"source": "ティナーシャ", "target": "缇娜夏", "forbidden": ["蒂娜夏"], "status": "verified"}
        ]}, "punctuation": {"ordinary_dialogue": ["「", "」"]}}
        left = {"source": ["昨日ティナー"], "target": ["昨天，"]}
        right = {"source": ["シャが来た。"], "target": ["蒂娜夏来了。"]}
        issues = check_editorial(profile, [("chapter", [left, right])])
        self.assertEqual([(i["code"], i["blocking"]) for i in issues], [("glossary_boundary", False)])
        self.assertEqual(check_editorial(profile, [("chapter", [left, {"break": True}, right])]), [])
        self.assertEqual(check_editorial(profile, [("chapter", [left, {**right, "target": ["缇娜夏来了。"]}])]), [])

    def test_configured_nested_and_spanning_dialogue(self):
        block = {"source":["扉"],"target":["「他说过『快回来』。","但他没回来。」"]}
        self.assertFalse(check_editorial(self.profile, [("ch",[block])]))
        block["target"]=["“开门”","「唔、」","『听见了」"]
        codes={i["code"] for i in check_editorial(self.profile, [("ch",[block])])}
        self.assertEqual(codes,{"forbidden_mark","terminal_mark_in_dialogue","unexpected_closing_mark","unclosed_mark"})

    def test_profile_requires_glossary_and_punctuation_checks(self):
        with self.assertRaisesRegex(ValueError, "Glossary entries"):
            check_editorial({"schema_version": 1, "punctuation": self.profile["punctuation"]}, [])
        with self.assertRaisesRegex(ValueError, "Configure punctuation checks"):
            check_editorial({"schema_version": 1, "glossary": {"entries": []}}, [])

    def test_editorial_checks_block_full_and_partial_export(self):
        with TemporaryDirectory() as temp:
            root=Path(temp)
            profile=root/"edit.json"
            batch=root/"batch.json"
            man=root/"manifest.json"
            out=root/"book.epub"
            save_json(profile,self.profile)
            save_json(batch,{"units":[{"id":"u1","blocks":[{"source":["境界錠"],"target":["“边境锁”"]}]}]})
            manifest={"schema_version":1,"document":{"id":"book","title":"书","source_language":"ja",
                      "target_language":"zh-Hans","inventory_complete":True},
                      "units":[{"id":"u1","kind":"text","locator":"p1"}],
                      "batches":[{"id":"b1","section":"ch","title":"章","path":"batch.json"}],
                      "editorial_profile":"edit.json"}
            save_json(man,manifest)
            self.assertTrue(read_project(man).editorial_blocked)
            for allow_partial in (False, True):
                with self.assertRaisesRegex(ValueError,"blocking glossary or punctuation"):
                    build(man,out,allow_partial=allow_partial)
            self.assertFalse(out.exists())
            save_json(batch,{"units":[{"id":"u1","blocks":[{"source":["境界錠"],"target":["「界锁。」"]}]}]})
            self.assertTrue(build(man,out,allow_partial=False).complete)
            manifest.pop("editorial_profile")
            save_json(man,manifest)
            project = read_project(man)
            self.assertFalse(project.complete)
            self.assertEqual(project.checkpoint()["editorial_issues"][0]["code"], "missing_editorial_profile")
            for allow_partial in (False, True):
                with self.assertRaisesRegex(ValueError, "Add an editorial_profile path"):
                    build(man, out, allow_partial=allow_partial)
            with self.assertRaisesRegex(ValueError, "Add an editorial_profile path"):
                verify_epub(out, project)
