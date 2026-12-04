"""Test capture and OCR checkpoints with synthetic numbered reader frames."""

from collections import deque
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

try:
    from PIL import Image
except ImportError as exc:
    raise unittest.SkipTest("Pillow is required for optional image-stage tests") from exc

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "document-translation" / "scripts"))
import capture_pages
import capture_exceptions
import ocr_images
from ndl_fixtures import native


PROFILE = {
    "layout": "example",
    "window_title": "Example Reader",
    "region": [0, 0, 1, 1],
    "pages": [
        {"crop": [0.5, 0, 1, 1], "label": [0.8, 0, 0.9, 0.1]},
        {"crop": [0, 0, 0.5, 1], "label": [0.1, 0, 0.2, 0.1]},
    ],
    "loading_gray": [150, 170],
}


def spread(right, left, *, loading=False):
    image = Image.new("RGB", (60, 40), "white")
    if right is not None:
        image.paste((right, 20, 30), (48, 0, 54, 4))
    if loading:
        image.paste((160, 160, 160), (0, 0, 30, 40))
    elif left is not None:
        image.paste((left, 20, 30), (6, 0, 12, 4))
    return image


def label(image):
    value, green, _ = image.getpixel((0, 0))
    return value if green == 20 else None


class Reader:
    def __init__(self, frames, after_turn=None):
        self.frames = deque(frames)
        self.after_turn = after_turn
        self.turns = 0

    def grab(self):
        return self.frames.popleft() if len(self.frames) > 1 else self.frames[0]

    def advance(self):
        self.turns += 1
        if self.after_turn is not None:
            self.frames = deque([self.after_turn])


class SourceStageTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.index = self.root / "capture-index.json"
        self.fast_wait = capture_pages.wait_for_frame
        watcher = patch.object(capture_pages, "wait_for_frame", side_effect=self.poll_quickly)
        watcher.start()
        self.addCleanup(watcher.stop)
        pending_watcher = patch.object(capture_exceptions, 'wait_for_frame', side_effect=self.poll_quickly)
        pending_watcher.start()
        self.addCleanup(pending_watcher.stop)

    def poll_quickly(self, *args, **kwargs):
        return self.fast_wait(*args, **kwargs, poll=0.001)

    def index_data(self):
        return json.loads(self.index.read_text(encoding="utf-8"))

    def test_wait_rejects_loading_and_wrong_labels_before_accepting_spread(self):
        loading, wrong, complete = spread(12, 13, loading=True), spread(10, 11), spread(12, 13)
        reader = Reader([loading, loading, wrong, wrong, complete])
        next_page = capture_pages.capture(reader, PROFILE, self.index, 12, 13, label, timeout=0.2)
        self.assertEqual(next_page, 14)
        self.assertEqual(reader.turns, 0)
        pages = self.index_data()["pages"]
        self.assertEqual([page["label"] for page in pages], [12, 13])
        self.assertEqual(pages[0]["image"], pages[1]["image"])
        with Image.open(self.root / pages[0]["image"]) as image:
            self.assertEqual(image.tobytes(), complete.tobytes())

    def test_a_timeout_preserves_the_index_for_resuming_at_previous_spread(self):
        before = spread(12, 13)
        reader = Reader([before])
        with self.assertRaisesRegex(RuntimeError, "Timed out waiting for pages"):
            capture_pages.capture(reader, PROFILE, self.index, 12, 14, label, timeout=0.08)
        self.assertEqual(reader.turns, 1)
        self.assertEqual([p["label"] for p in self.index_data()["pages"]], [12, 13])
        restart = Reader([before], spread(14, 15))
        next_page = capture_pages.capture(
            restart, PROFILE, self.index, 12, 14, label, timeout=0.2, advance_from_last=True,
        )
        self.assertEqual(next_page, 16)
        self.assertEqual(restart.turns, 1)
        self.assertEqual([p["label"] for p in self.index_data()["pages"]], [12, 13, 14, 15])

    def test_failed_index_write_stops_before_advancing(self):
        reader = Reader([spread(12, 13)], spread(14, 15))
        with patch.object(capture_pages, "save_json", side_effect=PermissionError("cannot replace index")):
            with self.assertRaisesRegex(PermissionError, "cannot replace index"):
                capture_pages.capture(reader, PROFILE, self.index, 12, 15, label, timeout=0.2)
        self.assertFalse(self.index.exists())
        self.assertEqual(reader.turns, 0)

    def test_numbered_resume_rejects_same_size_capture_mutation(self):
        for legacy in (False,True):
            with self.subTest(legacy=legacy):
                index=self.root/('legacy' if legacy else 'hashed')/'index.json'
                capture_pages.capture(Reader([spread(12,13)]),PROFILE,index,12,13,label,timeout=.02)
                data=json.loads(index.read_text())
                if legacy:
                    for row in data['pages']:row.pop('image_sha256')
                    index.write_text(json.dumps(data))
                saved=index.read_bytes();image=index.parent/data['pages'][0]['image']
                with Image.open(image) as original:replacement=Image.new('RGB',original.size,'black')
                replacement.save(image)
                reader=Reader([spread(14,15)])
                with self.assertRaisesRegex(ValueError,'capture bytes changed|capture pixels changed'):
                    capture_pages.capture(reader,PROFILE,index,12,15,label,timeout=.02)
                self.assertEqual(reader.turns,0);self.assertEqual(index.read_bytes(),saved)

    def test_legacy_resume_preserves_prior_rows_and_adds_full_hashes(self):
        capture_pages.capture(Reader([spread(12,13)]),PROFILE,self.index,12,13,label,timeout=.02)
        data=self.index_data()
        for row in data['pages']:row.pop('image_sha256')
        self.index.write_text(json.dumps(data));prior=data['pages'][:]
        self.assertEqual(capture_pages.capture(Reader([spread(14,15)]),PROFILE,self.index,12,15,label,timeout=.02),16)
        result=self.index_data();self.assertEqual(result['pages'][:2],prior)
        self.assertEqual(len(result['pages'][2]['image_sha256']),64)

    def test_pointer_clearance_blocks_before_save_including_overlay_padding(self):
        profile={**PROFILE,'pointer_guard':True,'pointer_padding':3,'pages':[
            {'crop':[.2,0,.8,1],'label':[.4,0,.5,.1]}]}
        frame=spread(12,13)
        for point in ((30,20),(10,20)):
            reader=Reader([frame]);reader.pointer_position=lambda:point
            with self.assertRaisesRegex(RuntimeError,'Pointer/overlay'):
                capture_pages.wait_for_frame(reader,profile,{0:12},label,timeout=.01)
            self.assertEqual(reader.turns,0);self.assertFalse(self.index.exists())
        reader=Reader([frame]);reader.pointer_position=lambda:(0,20)
        self.assertEqual(capture_pages.guarded_grab(reader,profile).size,frame.size)
        positions=iter([(0,20),(30,20)]);reader.pointer_position=lambda:next(positions)
        with self.assertRaisesRegex(RuntimeError,'Pointer/overlay'):
            capture_pages.guarded_grab(reader,profile)
        with self.assertRaisesRegex(RuntimeError,'cannot verify'):
            capture_pages.guarded_grab(Reader([frame]),profile)

    def test_reviewed_setup_blocks_static_overlay_without_losing_checkpoint(self):
        clean=spread(12,13);evidence=self.root/'setup.png';clean.save(evidence)
        altered=clean.copy();altered.paste('black',(25,15,35,20))
        reader=Reader([altered])
        with self.assertRaisesRegex(RuntimeError,'reviewed setup'):
            capture_pages.capture(reader,PROFILE,self.index,12,15,label,timeout=.02,setup_evidence=evidence)
        self.assertFalse(self.index.exists());self.assertEqual(reader.turns,0)
        capture_pages.capture(Reader([clean]),PROFILE,self.index,12,13,label,timeout=.02,setup_evidence=evidence)
        saved=self.index.read_bytes()
        with self.assertRaisesRegex(RuntimeError,'reviewed setup'):
            capture_pages.capture(Reader([altered]),PROFILE,self.index,12,15,label,timeout=.02,
                                  advance_from_last=True,setup_evidence=evidence)
        self.assertEqual(self.index.read_bytes(),saved)

    def staged_exception(self, frame=None, position='3/20', name='pending'):
        frame=frame or spread(None,None)
        setup=self.root/(name+'-setup.png');frame.save(setup)
        reader=Reader([frame]);path=self.root/(name+'.json')
        previous=self.index.read_bytes() if self.index.exists() else None
        capture_exceptions.stage(reader,PROFILE,path,reader_position=position,setup_evidence=setup,timeout=.02)
        self.assertEqual(reader.turns,0)
        self.assertEqual(self.index.read_bytes() if self.index.exists() else None,previous)
        return path

    def exception_review(self):
        before,after=self.root/'before.png',self.root/'after.png'
        spread(2,1).save(before);spread(4,5).save(after)
        return {'reader_position':'3/20','reason':'Actually viewed current page and both neighboring anchors',
                'before':{'image':str(before),'position':'2/20','anchor':'Earlier page'},
                'after':{'image':str(after),'position':'4/20','anchor':'Following page'},
                'pages':[{'id':'plate','kind':'illustration','printed_label':None,'crop':[0,0,1,1],'anchor':'Complete spread composition'}]}

    def test_pending_identity_requires_explicit_review_then_accepts_idempotently(self):
        pending=self.staged_exception();review=self.exception_review()
        result=capture_exceptions.accept(pending,self.index,review)
        self.assertIsNone(result['pages'][0]['printed_label'])
        self.assertEqual(result['pages'][0]['kind'],'illustration')
        before=self.index.read_bytes();capture_exceptions.accept(pending,self.index,review)
        self.assertEqual(self.index.read_bytes(),before)

    def test_pending_missing_numbers_never_infer_blank_or_art(self):
        pending=self.staged_exception();review=self.exception_review()
        review['pages'][0]['kind']='text'
        result=capture_exceptions.accept(pending,self.index,review)
        self.assertEqual(result['pages'][0]['kind'],'text')

    def test_pending_rejects_stalled_anchors_missing_labels_ids_and_changed_pixels(self):
        from copy import deepcopy
        pending=self.staged_exception();original=self.exception_review()
        for fault in ('missing_neighbor','stalled','label','duplicate','crop','geometry'):
            review=deepcopy(original)
            if fault=='missing_neighbor':review.pop('after')
            elif fault=='stalled':review['after']['position']='3/20'
            elif fault=='label':review['pages'][0].pop('printed_label')
            elif fault=='duplicate':review['pages']*=2
            elif fault=='crop':review['pages'][0]['crop']=[0,0,1.1,1]
            else:
                Image.new('RGB',(20,20),'white').save(self.root/'wrong-size.png');review['after']['image']='wrong-size.png'
            with self.assertRaises(ValueError):capture_exceptions.accept(pending,self.index,review)
            self.assertFalse(self.index.exists())
        record=json.loads(pending.read_text());(pending.parent/record['image']).write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'bytes changed'):
            capture_exceptions.accept(pending,self.index,original)

    def test_pending_identical_blanks_require_distinct_navigation_proof(self):
        pending=self.staged_exception();review=self.exception_review()
        Image.new('RGB',(60,40),'white').save(self.root/'after.png')
        with self.assertRaisesRegex(ValueError,'Identical frames'):
            capture_exceptions.accept(pending,self.index,review)
        review['identical_frames_reason']='Distinct public reader positions independently observed on two genuinely blank pages'
        capture_exceptions.accept(pending,self.index,review)

    def test_pending_keeps_loading_focus_and_failed_write_safeguards(self):
        frame=spread(12,13,loading=True);setup=self.root/'setup.png';frame.save(setup)
        with self.assertRaisesRegex(RuntimeError,'loading panel'):
            capture_exceptions.stage(Reader([frame]),PROFILE,self.root/'draft.json',reader_position='3/20',setup_evidence=setup,timeout=.01)
        pending=self.staged_exception();review=self.exception_review()
        with patch.object(capture_exceptions,'save_json',side_effect=OSError('index write failed')):
            with self.assertRaises(OSError):capture_exceptions.accept(pending,self.index,review)
        self.assertFalse(self.index.exists());self.assertTrue(pending.exists())

    def test_pending_blocks_loading_in_each_slot_and_capture_failures(self):
        setup=self.root/'setup.png'
        for slot in (0,1):
            frame=spread(None,None)
            frame.paste((160,160,160),(30,0,60,40) if slot==0 else (0,0,30,40));frame.save(setup)
            reader=Reader([frame])
            with self.assertRaisesRegex(RuntimeError,'loading panel'):
                capture_exceptions.stage(reader,PROFILE,self.root/'draft.json',reader_position='3/20',setup_evidence=setup,timeout=.01)
            self.assertFalse((self.root/'draft.json').exists());self.assertEqual(reader.turns,0)
        frame=spread(None,None);frame.save(setup)
        for failure in ('focus','image','record'):
            reader=Reader([frame])
            if failure=='focus':reader.grab=lambda:(_ for _ in ()).throw(RuntimeError('focus changed'))
            target='save_once' if failure=='record' else 'write_png'
            with patch.object(capture_exceptions,target,side_effect=OSError('write failed')), self.assertRaises((RuntimeError,OSError)):
                capture_exceptions.stage(reader,PROFILE,self.root/'draft.json',reader_position='3/20',setup_evidence=setup,timeout=.02)
            self.assertFalse((self.root/'draft.json').exists());self.assertEqual(reader.turns,0)

    def test_pending_acceptance_detects_changed_profile_or_neighbor_evidence(self):
        pending=self.staged_exception();review=self.exception_review()
        capture_exceptions.accept(pending,self.index,review);saved=self.index.read_bytes()
        changed=self.staged_exception(position='5/20',name='next')
        record=json.loads(changed.read_text());record['profile']['layout']='another-layout'
        record['profile_digest']=capture_pages.digest(record['profile']);changed.write_text(json.dumps(record))
        review['reader_position']='5/20';review['after']['position']='6/20'
        with self.assertRaisesRegex(ValueError,'profile or geometry'):
            capture_exceptions.accept(changed,self.index,review)
        spread(6,7).save(self.root/'after.png')
        with self.assertRaisesRegex(ValueError,'neighbor evidence changed'):
            capture_exceptions.accept(pending,self.index,self.exception_review_without_replacing_images())
        self.assertEqual(self.index.read_bytes(),saved)

    def exception_review_without_replacing_images(self):
        return {'reader_position':'3/20','reason':'Reviewed anchors',
                'before':{'image':'before.png','position':'2/20','anchor':'Earlier page'},
                'after':{'image':'after.png','position':'4/20','anchor':'Following page'},
                'pages':[{'id':'plate','kind':'illustration','printed_label':None,'crop':[0,0,1,1],'anchor':'Full composition'}]}

    def test_pending_join_matches_actual_prior_frame_and_rejects_overlapping_pages(self):
        pending=self.staged_exception();review=self.exception_review()
        from copy import deepcopy
        duplicate=deepcopy(review);duplicate['pages'].append({**duplicate['pages'][0],'id':'another'})
        with self.assertRaisesRegex(ValueError,'overlap'):
            capture_exceptions.accept(pending,self.index,duplicate)
        capture_exceptions.accept(pending,self.index,review)
        next_pending=self.staged_exception(spread(6,7),position='5/20',name='next')
        next_review=deepcopy(review);next_review['reader_position']='5/20';next_review['after']['position']='6/20'
        next_review['before']['position']='3/20';next_review['pages'][0]['id']='next-plate'
        with self.assertRaisesRegex(ValueError,'does not match'):
            capture_exceptions.accept(next_pending,self.index,next_review)
        next_review['before']['image']=json.loads(pending.read_text())['image']
        accepted=capture_exceptions.accept(next_pending,self.index,next_review)
        self.assertEqual([p['id'] for p in accepted['pages']],['plate','next-plate'])
        saved=self.index.read_bytes();capture_exceptions.accept(next_pending,self.index,next_review)
        self.assertEqual(self.index.read_bytes(),saved)

    def test_pending_numeric_probe_conflict_needs_image_review(self):
        frame=spread(12,13);setup=self.root/'setup.png';frame.save(setup);pending=self.root/'pending.json'
        capture_exceptions.stage(Reader([frame]),PROFILE,pending,reader_position='3/20',setup_evidence=setup,timeout=.02,read_label=label)
        review=self.exception_review()
        with self.assertRaisesRegex(ValueError,'recognition discrepancy'):
            capture_exceptions.accept(pending,self.index,review)
        review['pages'][0]['label_review_reason']='Original image confirms this explicit logical identity; numeric probe concerns unrelated folios'
        capture_exceptions.accept(pending,self.index,review)

    def test_single_page_requires_verified_blank_side(self):
        profile = {**PROFILE, "single_pages": {"12": 0}}
        wrong, correct = spread(12, 13), spread(12, None)
        reader = Reader([wrong, wrong, correct])
        next_page = capture_pages.capture(reader, profile, self.index, 12, 12, label, timeout=0.2)
        self.assertEqual(next_page, 13)
        self.assertEqual([p["label"] for p in self.index_data()["pages"]], [12])

    def test_ocr_reuses_unchanged_region_and_retries_only_failed_page(self):
        image = self.root / "spread.png"
        spread(12, 13).save(image)
        index = {
            "schema_version": 1,
            "pages": [
                {"id": "first", "image": image.name, "crop": [0.5, 0, 1, 1]},
                {"id": "second", "image": image.name, "crop": [0, 0, 0.5, 1]},
                {"id": "plate", "image": image.name, "kind": "illustration"},
            ],
        }
        self.index.write_text(json.dumps(index), encoding="utf-8")
        output = self.root / "ocr"

        def run(fail_second=False, model="model-v1"):
            def recognize(_python, inputs, results, **_kwargs):
                for file in inputs.glob("*.png"):
                    if fail_second and file.stem == "second":
                        continue
                    with Image.open(file) as page:
                        native(results / file.stem, page.size, lines=[{"text": "朝だった。", "box": [10, 10, 15, 30]}])
                return {"returncode": 1 if fail_second else 0, "detail": "synthetic failure"}

            with patch.object(ocr_images, "runtime_fingerprint", return_value={"model": model}), patch.object(
                ocr_images, "run_engine", side_effect=recognize,
            ):
                return [row["status"] for row in ocr_images.batch(
                    self.index, output, "engine", batch_size=3, timeout=5, only=None,
                )]

        self.assertEqual(run(True), ["recognized", "failed", "recognized"])
        self.assertEqual(run(), ["cached", "recognized", "cached"])
        spread(12, 14).save(image)
        self.assertEqual(run(), ["cached", "recognized", "recognized"])
        self.assertEqual(run(model="model-v2"), ["recognized", "recognized", "recognized"])

    def test_loading_is_checked_independently_for_each_slot(self):
        for slots in ((0,), (1,), (0, 1)):
            with self.subTest(slots=slots):
                frame = spread(12, 13)
                for slot in slots:
                    frame.paste((160, 160, 160), (30, 0, 60, 40) if slot == 0 else (0, 0, 30, 40))
                reader = Reader([frame])
                with self.assertRaisesRegex(RuntimeError, "loading panel"):
                    capture_pages.capture(reader, PROFILE, self.index, 12, 13, label, timeout=0.015)
                self.assertFalse(self.index.exists())
                self.assertEqual(reader.turns, 0)

    def test_grayscale_art_with_a_large_gray_region_is_not_a_loading_panel(self):
        art = Image.new("RGB", (100, 100), (160, 160, 160))
        art.paste("black", (0, 0, 25, 100))
        art.paste("white", (75, 0, 100, 100))
        self.assertFalse(capture_pages.loading_panel(art, [150, 170]))

    def test_focus_and_image_write_failures_do_not_advance_or_index(self):
        for failure in ('focus', 'write'):
            reader = Reader([spread(12,13)])
            if failure == 'focus':
                reader.grab = lambda: (_ for _ in ()).throw(RuntimeError('focus changed'))
                context = patch.object(capture_pages, 'write_png', wraps=capture_pages.write_png)
            else:
                context = patch.object(capture_pages, 'write_png', side_effect=OSError('write failed'))
            with context, self.assertRaises((RuntimeError,OSError)):
                capture_pages.capture(reader, PROFILE, self.index, 12, 15, label, timeout=.02)
            self.assertFalse(self.index.exists())
            self.assertEqual(reader.turns, 0)

    def test_unnumbered_or_identical_blank_pages_remain_explicit_ambiguities(self):
        for image in (Image.new('RGB',(60,40),'white'), Image.new('RGB',(60,40),'black')):
            reader = Reader([image,image])
            with self.assertRaisesRegex(RuntimeError, 'expected page'):
                capture_pages.capture(reader, PROFILE, self.index, 12, 13, label, timeout=.01)
            self.assertFalse(self.index.exists())
            self.assertEqual(reader.turns,0)

    def test_import_keeps_input_order_and_validates_decode(self):
        first, second = self.root / "z.png", self.root / "a.png"
        spread(12, None).save(first)
        spread(13, None).save(second)
        self.assertEqual(capture_pages.import_pages(self.index, "scan", 12, [first, second]), 2)
        self.assertEqual([(p["id"], p["image"]) for p in self.index_data()["pages"]],
                         [("p00012", "z.png"), ("p00013", "a.png")])
        broken = self.root / "broken.png"
        broken.write_bytes(b"incomplete")
        with self.assertRaises(OSError):
            capture_pages.import_pages(self.root / "second-index.json", "scan", 12, [broken])
        self.assertFalse((self.root / "second-index.json").exists())


if __name__ == "__main__":
    unittest.main()
