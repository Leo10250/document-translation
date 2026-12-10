# Optional comprehensive fidelity review

| Configuration | Draft | Acceptance |
| --- | --- | --- |
| Integrated (default) | Read original pages and ordered OCR together | Use the existing numbered ledger, checkpoint, and export |
| Integrated with fidelity review | Same integrated draft | Review all selected passages against the pixels before publishing the reviewed checkpoint |
| Raw OCR with fidelity review | Draft from the frozen native OCR packet and supplied context | Review all selected passages against the pixels, reconcile Japanese and Chinese, then accept |

Use a separate project copy for a review that changes source maps or a completed translation. Keep the original manifest, accepted files, captures and EPUB available for comparison. Use existing accepted batch boundaries when reviewing a chapter. For new work start around four to five pages, adjust for density and layout, and end at a complete thought or exchange. Establish the exact first and last source anchors before drafting. Keep the glossary and a short context object under project control. Use `chapter`, `volume`, and `glossary` keys as needed and cite source IDs for later evidence. Retain uncertainty and the chapter’s original reveal timing. Pass only the relevant excerpts into each batch. The helper adds neighboring source and target excerpts within the chapter.

## Raw draft and source reconciliation

```text
python -B scripts/fidelity_review.py raw project/review/raw.json project/ocr/source/p00014.json project/ocr/source/p00015.json --first p00014-l0002 --last p00015-l0018 --context project/review/context.json
```

Supply maps in intended page order. `raw` checks the native TXT/JSON/XML triplet and preserves its emitted order, text and immutable checksums. Draft from this packet with the supplied glossary and narrative context. Attach no screenshots or corrected Japanese to this drafting call. Keep the draft pending with the native line IDs and its exact scope. Per-column labels are alignment anchors. Translate across a continuing sentence or exchange. Leave missing or doubtful Japanese unresolved for the visual review. Save the draft and stage telemetry beside its raw packet. Restart from those saved files after an interruption.

During visual review establish Japanese from the screenshots before opening the draft. Compare the full logical pages to the native OCR, including the space between recognized columns. Save complete corrected columns using `inspect_source.py review-lines` or `correct` with evidence. Use the [existing source-review procedure](ingest-and-ocr.md#targeted-evidence-and-persistent-review) for exclusions, order, and visually verified supplements. An entirely undetected passage needs its own supplement with an exact insertion anchor. Reconcile the final grouping with a fresh [numbered ledger](checkpoints-and-review.md#prepare-and-validate-numbered-prose) after source decisions. In the raw arm this is the first acceptance. Use the same sparse-edit principle below when comparing with the pending draft, and keep source-linked before/after records with that draft. Publish only the reconciled, coverage-checked batch with the project’s existing atomic manifest flow. If a staged integrated draft needs new or reordered source IDs, use this same numbered reconciliation. The optional helper below handles existing stable groups and revised text at the same IDs.

## Review an existing source-linked batch

```text
python -B scripts/fidelity_review.py status project/manifest.json chapter-1
python -B scripts/fidelity_review.py prepare project/manifest.json ch01b01 project/review/ch01b01 --context project/review/context.json
```

Read `source.json` first. It contains page/crop locators for the original screenshots, ordered OCR columns and current source-linked Japanese. Open each logical page at original resolution. `inspect_source.py show MAP --full-page --output DIR` exports a crop and evidence record when needed. Read all printed passages in scope, including text that has no OCR column. Check adjacent page joins and distinguish headings and artwork from prose. Save concise source-first notes and any OCR uncertainties before opening `draft.json`. Then compare every group to the original meaning. Check omissions, additions, quantities, negation, subject, time, causality, repeated actions, implications, relationships, and voice. Hold a batch with unresolved material. If an in-place source correction changes a prepared packet, prepare a fresh directory and reconcile the affected passages before staging. Keep the previously inspected evidence and reuse the other decisions.

Review comprehensively and edit conservatively. Preserve faithful Chinese verbatim, including its atmosphere, cadence, vocabulary, imagery, paragraphing and character voice. Correct a demonstrable source-grounded defect with the smallest natural replacement. Keep implied subjects and uncertainty open when the Japanese does. Revise a larger span only when the source misunderstanding or a significant reading defect requires it. A smoother synonym, more conversational phrasing, shorter sentences or added explanation alone warrants leaving the original in place.

Save a UTF-8 decision object. `checked` lists every source group key in packet order and `screenshots` lists every required page ID in packet order. These are records of work actually performed. Use an empty `edits` array when the translation stands. Each edit replaces one exact substring in one existing paragraph. Cite the affected `passages` inside that group by passage ID or `file#block` for a supplement. A single-reference group can omit this list. Omit an entire redundant paragraph by replacing it with an empty string. Use numbered-ledger reconciliation when the edit changes aligned block boundaries.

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

`metrics` accepts `model`, `reasoning_effort`, `cached_input_tokens`, `uncached_input_tokens`, `output_tokens`, `reasoning_tokens`, `model_calls`, `screenshot_reads` and `elapsed_seconds`. Use counts from the calling runtime. Use `null` for unavailable measurements. Reasoning is a subset of output. Report cached input separately. Record logical image opens, including rereads, and stage elapsed wall time. For a controlled comparison freeze raw and integrated draft metrics separately from review and assessment. Prefer one bounded packet per model context. When packaging it for a model, send ordered passages, distinct OCR readings, page locators and necessary context. Keep hashes and duplicate readings in the durable packet for validation. Report setup, source processing and export time separately. The skill takes model settings from the caller.

```text
python -B scripts/fidelity_review.py stage project/manifest.json project/review/ch01b01 project/review/ch01b01/decision.json
python -B scripts/fidelity_review.py publish project/manifest.json project/manifest.reviewed.json project/review/ch01b01
python -B scripts/fidelity_review.py status project/manifest.reviewed.json chapter-1
```

Stage saves an immutable receipt and an accepted-format replacement when needed. The receipt records exact substitutions, source references, refreshed source revisions and measurements. Stage successive batches, then supply their packet directories in order to publish them together. Publish validates the candidate and atomically saves a distinct manifest in the same project directory. The base manifest remains available. A source change affecting another batch blocks publication until its affected translation has been reconciled. Reopen staged receipts and the published manifest to resume. `status` reports the next batch and first source reference. Use `--from-batch ID` for a deliberate mid-chapter start. Resume from the latest published manifest and retain its receipt paths. Staged work can be retried against the same input. If a receipt or accepted source changes, recheck the affected work against the current source and stage a fresh packet.

## Export and evaluate

Use [the existing EPUB build and validation](epub.md) once the intended review scope is complete. Give the reviewed EPUB a distinct filename. Confirm exact coverage and source revisions, chapter joins, figures and navigation. Run EPUBCheck and inspect representative renders when available. Report reviewed scope separately from the exported volume’s completeness.

The helper validates structure, exact replacement anchors, and declared checks. A reviewer still needs to read the actual pixels and judge whether a change improves fidelity. The raw packet holds native OCR and can omit text or contain incorrect layout order. A complete run needs the retained captures and maps. Tests cover the deterministic workflow independently of model judgment.

For a controlled comparison, use a fresh continuous span with a verified OCR omission and a page join. Hold the source scope, narrative context, glossary, and model settings constant. Draft once per drafting method and reuse the integrated draft for the integrated review. Seal both drafts and give fresh reviewers only the original images, OCR, shared context, and their assigned draft. Blind the evaluator to the workflow used for each final output. Score missing content, surviving errors, review regressions, prose, and voice separately. Preserve the default until final quality and measured total cost support a change.
