# Comprehensive screenshot-backed fidelity review

Draft from the original pages and ordered OCR together, then independently review every translated passage against the original screenshots. Keep the integrated draft as a recoverable checkpoint and publish the reviewed version separately.

Use a separate project copy for a review that changes source maps or a completed translation. Keep the original manifest, accepted files, captures and EPUB available for comparison. Use existing accepted batch boundaries when reviewing a chapter. Establish the exact first and last source anchors before drafting. Keep the glossary and a short context object under project control. Use `chapter`, `volume`, and `glossary` keys as needed and cite source IDs for later evidence. Retain uncertainty and the chapter’s original reveal timing. Pass only the relevant excerpts into each batch. The helper adds neighboring source and target excerpts within the chapter.

Set `document.fidelity_review_required` to `true` when creating a screenshot-backed translation manifest. The validator also infers this requirement from screenshot references, a bound screenshot inventory, or existing review receipts. For older drafts, keep the accepted files and add the setting in a working copy. Publishing a review sets it on the new snapshot. A draft can report progress while receipts are still pending. Any exported text batch needs its own current receipt.

## Review a source-linked draft batch

```text
python -B <skill-dir>/scripts/fidelity_review.py status project/manifest.json chapter-1
python -B <skill-dir>/scripts/fidelity_review.py prepare project/manifest.json ch01b01 project/review/ch01b01 --context project/review/context.json
```

Read `source.json` first. It contains page/crop locators for the original screenshots, ordered OCR columns and current source-linked Japanese. Open each logical page at original resolution. `inspect_source.py show MAP --full-page --output DIR` exports a crop and evidence record when needed. Read all printed passages in scope, including text that has no OCR column. Check adjacent page joins and distinguish headings and artwork from prose. Save concise source-first notes and any OCR uncertainties before opening `draft.json`. Then compare every group to the original meaning. Check omissions, additions, quantities, negation, subject, time, causality, repeated actions, implications, relationships, and voice. Hold a batch with unresolved material. Save visually verified OCR corrections and wholly undetected passages through the [source-review procedure](ingest-and-ocr.md#targeted-evidence-and-persistent-review). Use a fresh numbered ledger to reconcile new or reordered source IDs, then prepare a new packet. If an in-place source correction changes a prepared packet, prepare a fresh directory and recheck the affected passages before staging. Keep the previously inspected evidence and reuse the other decisions.

For a manual supplement whose original pages are missing from the automatic packet, pass `--source-page MAP` once per page in reading order. When using this option, supply the complete ordered page set for that batch, including pages already linked by OCR.

Review comprehensively and edit conservatively. Preserve faithful Chinese verbatim, including its atmosphere, cadence, vocabulary, imagery, paragraphing and character voice. Correct a demonstrable source-grounded defect with the smallest natural replacement. Keep implied subjects and uncertainty open when the Japanese does. Revise a larger span only when the source misunderstanding or a significant reading defect requires it. A smoother synonym, more conversational phrasing, shorter sentences or added explanation alone warrants leaving the original in place.

Save a UTF-8 decision object. `checked` copies the packet's `group_order` list and `screenshots` lists every required page ID in packet order. These are records of work actually performed. Use an empty `edits` array when the translation stands. Each edit replaces one exact substring in one existing paragraph. Cite the affected `passages` inside that group by passage ID or `file#block` for a supplement. A single-reference group can omit this list. Omit an entire redundant paragraph by replacing it with an empty string. Use numbered-ledger reconciliation when the edit changes aligned block boundaries.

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
