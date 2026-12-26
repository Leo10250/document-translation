# Comprehensive screenshot-backed fidelity review

Draft from the original pages and ordered OCR together, then independently review every translated passage against the original screenshots. Keep the integrated draft as a recoverable checkpoint and publish the reviewed version separately.

Use a separate project copy for a review that changes source maps or a completed translation. Keep the original manifest, accepted files, captures and EPUB available for comparison. Use existing accepted batch boundaries when reviewing a chapter. Establish the exact first and last source anchors before drafting. Keep the glossary and a short context object under project control. Use `chapter`, `volume`, and `glossary` keys as needed and cite source IDs for later evidence. Retain uncertainty and the chapter’s original reveal timing. Pass only the relevant excerpts into each batch. The helper adds neighboring source and target excerpts within the chapter.

Set `document.fidelity_review_required` to `true` when creating a screenshot-backed translation manifest. The validator also infers this requirement from screenshot references, a bound screenshot inventory, or existing review receipts. For older drafts, keep the accepted files and add the setting in a working copy. Publishing a review sets it on the new snapshot. A draft can report progress while receipts are still pending. Any exported text batch needs its own current receipt.

## Review a source-linked draft batch

```text
python -B <skill-dir>/scripts/fidelity_review.py status project/manifest.json chapter-1
python -B <skill-dir>/scripts/fidelity_review.py prepare project/manifest.json ch01b01 project/review/ch01b01 --context project/review/context.json --show
```

`--show` prints the source side. On resume, use `fidelity_review.py show project/review/ch01b01`. It lists page crops, Japanese by group and stable ID, skips and neighboring context. Extra `OCR` rows show changed, excluded or unlinked readings in page order. Keep the full JSON files on disk. Open the source and all original-resolution logical pages in the batch together. Use `inspect_source.py pages MAP ...` to obtain or reuse full-page crops. Check all print in scope including missed lines, joins, headings and artwork. Before opening the draft, note only consequential readings and uncertainties by ID in a few words each. Skip plot summaries.

For long batches add `--compact` to `prepare --show` or either `show` command. Apply the displayed prefixes when writing decisions. Under `@ groups u1:` and `@ lines p00014-`, the row `[3] l0008 …` means group `u1:3`, passage `p00014-l0008`. Continue the group until the next bracketed heading, even across a page turn. Skips and file references stay in full. Omit `--compact` to see every ID in full.

```text
python -B <skill-dir>/scripts/fidelity_review.py show project/review/ch01b01 --draft
```

The draft view includes the profile's `register` note and matching terms as saved at preparation. A `glossary` in `--context` takes precedence over automatic selection. Keep reader examples in `register`, outside that source-side context. If the requested voice changes, prepare a fresh packet for affected work.

The draft shows `!break` before a new scene. Verify the gap against the image. The break occupies a block without a source ID, so split checked ranges at the gap and use the group numbers shown. For example, a break at block 4 gives `["u1:1-3","u1:5-8"]`.

Compare every numbered Chinese paragraph with the source. Check omissions, additions, quantities, negation, subject, time, causality, repeated actions, implications, relationships and voice. At a vertical page turn, read the last column and the next page's first column together. Check who finishes the sentence and where the quotation ends.

Hold unresolved material. Save verified OCR corrections and wholly undetected passages through the [source-review procedure](ingest-and-ocr.md#targeted-evidence-and-persistent-review). Use a fresh numbered ledger for new or reordered source IDs. After a source change prepare a fresh packet directory and recheck affected passages before staging. Reuse unaffected decisions.

For a manual supplement whose original pages are missing from the automatic packet, pass `--source-page MAP` once per page in reading order. When using this option, supply the complete ordered page set for that batch, including pages already linked by OCR.

For fiction, read across group markers during this comparison. Match the reader's examples and the [narrative voice](checkpoints-and-review.md#review-language-and-layout).

连读前后几句，先辨认是谁的声音。

- 旁白若像口头转述，找回原句里的视角和细节。「她将视线移向窗外」写的是视线的转移，改成「她往外瞧了瞧」还添了随意的口吻。
- 日文略去主语时，读到下一句再决定中文是否要补。譬如原文有意让读者猜测来的是谁，一句「来了」就够了。尤其留意同一称号先后指的是谁。
- 场面一快，连读几句，看能否跟上动作。换手、分合、转身前后，人物和物件的位置要接得上。拆开碍事的长定语，删去拖慢动作的套语。譬如「他做出了拔刀的动作」若确已拔刀，写「他拔出了刀」就好。
- 对白要接得住上下句。听一听人物的称呼、停顿和话外音。情急时的一声反问、熟人间的打趣，别润成郑重的说明。

对照原句再看一眼。问的还是同一件事吗？原有的条件还在吗？「追える」若只表示还能追过去，就不能断定「追得上」。「手滑了出去」和「她抽回了手」交代的动作也不同。别把人物的推断写成定局，别替原文补上未交代的人数或动机。

If the user prioritizes speed or requests fidelity alone, limit prose fixes to calques that obscure the action, break character or force a reread. In either case keep faithful, readable Chinese verbatim. Fix the smallest natural span. Check the change against the original for agency, cause, degree, uncertainty and timing. A preferred synonym alone warrants no edit. Do this within the fidelity review.

Save a UTF-8 decision object. Record only work actually performed. List `checked` groups and `screenshots` page IDs in packet order. Use inclusive ranges for consecutive checked groups in one unit, e.g. `["u1:1-8","skip:9","u1:9-15"]`. List skips separately. Stage expands ranges and verifies the exact list before saving the full receipt.

Use an empty `edits` array when the translation stands. Record the exact substring being replaced, its replacement and one short reason per edit. Include `paragraph` for a group with multiple target paragraphs. Cite affected `passages` by ID or `file#block` for a supplement. Omit the list when the group has just one reference. Remove a redundant paragraph by replacing it with an empty string. Use numbered-ledger reconciliation when the edit changes aligned block boundaries.

```json
{
  "packet": "copy the id from source.json",
  "checked": ["ch01b01:1"],
  "screenshots": ["p00014", "p00015"],
  "unresolved": [],
  "edits": [
    {"block": "ch01b01:1", "paragraph": 2, "before": "从中间断成两截", "after": "从中段裂开", "passages": ["p00014-l0008"], "reason": "Japanese locates the split and gives no piece count"}
  ],
  "metrics": {}
}
```

```text
python -B <skill-dir>/scripts/fidelity_review.py stage project/manifest.json project/review/ch01b01 project/review/ch01b01/decision.json
python -B <skill-dir>/scripts/fidelity_review.py publish project/manifest.json project/manifest.reviewed.json project/review/ch01b01
python -B <skill-dir>/scripts/fidelity_review.py status project/manifest.reviewed.json chapter-1
```

Stage checks that `draft.json` matches the packet and the accepted translation, then saves an immutable receipt and an accepted-format replacement when needed. The receipt records exact substitutions, source references, refreshed source revisions and measurements. Retain `source.json` alongside every published `review.json`. Publish checks the exact group and screenshot lists against the retained packet before atomically saving a distinct manifest in the same project directory.

Supply consecutive text batches in section order. Blank and illustration-only batches need no receipt and may appear between those text batches. A source change affecting another batch blocks publication until its translation has been reconciled. Use the latest published manifest to resume. `status` reports the next accepted text batch that needs review. If the source has changed, it returns `reason: source_changed` and the first affected source reference when available. Combine status with the inventory checkpoint to find pending drafts. Use `--from-batch ID` for a deliberate mid-chapter start.

Version 1 experimental review packets lack the draft digest and explicit group order. To resume from a manifest with version 1 receipts, make a working copy of the manifest in the same project directory and remove its version 1 receipt entries. Keep the accepted batch paths and the previous snapshot. Prepare fresh version 2 packets in new directories, review the batches again and publish the new receipts. Use a fresh packet directory whenever a previously prepared packet has changed.

## Export and evaluate

Use [the existing EPUB build and validation](epub.md) from the last published reviewed manifest. Every translated batch in the export must have a valid published review receipt, even for a preview. Give the reviewed EPUB a distinct filename. Confirm exact coverage and source revisions, chapter joins, figures and navigation. Run EPUBCheck and inspect representative renders when available. Report reviewed scope separately from the exported volume’s completeness.

The helper validates structure, exact replacement anchors, and declared checks. A reviewer still needs to read the actual pixels and judge whether a change improves fidelity. A complete run needs the retained captures and maps. Tests cover the deterministic workflow independently of model judgment.

### Optional evaluation metrics

`metrics` accepts `model`, `reasoning_effort`, `cached_input_tokens`, `uncached_input_tokens`, `output_tokens`, `reasoning_tokens`, `model_calls`, `screenshot_reads` and `elapsed_seconds`. Use counts from the calling runtime. Use `null` for unavailable measurements. Reasoning is a subset of output. Report cached input separately. Record logical image opens, including rereads, and stage elapsed wall time. Record draft, review, and any external assessment metrics separately. Prefer one bounded packet per model context. When packaging it for a model, send ordered passages, distinct OCR readings, page locators and necessary context. Keep hashes and duplicate readings in the durable packet for validation. Report setup, source processing and export time separately. The skill takes model settings from the caller.
