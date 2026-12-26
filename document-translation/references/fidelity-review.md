# Comprehensive screenshot-backed fidelity review

Draft from the original pages and ordered OCR together, then independently review every translated passage against the original screenshots. Keep the integrated draft as a recoverable checkpoint and publish the reviewed version separately.

Use a separate project copy for a review that changes source maps or a completed translation. Keep the original manifest, accepted files, captures and EPUB available for comparison. Use existing accepted batch boundaries when reviewing a chapter. Establish the exact first and last source anchors before drafting. Keep the glossary and a short context object under project control. Use `chapter`, `volume`, and `glossary` keys as needed and cite source IDs for later evidence. Retain uncertainty and the chapter’s original reveal timing. Pass only the relevant excerpts into each batch. The helper adds neighboring source and target excerpts within the chapter.

Set `document.fidelity_review_required` to `true` when creating a screenshot-backed translation manifest. The validator also infers this requirement from screenshot references, a bound screenshot inventory, or existing review receipts. For older drafts, keep the accepted files and add the setting in a working copy. Publishing a review sets it on the new snapshot. A draft can report progress while receipts are still pending. Any exported text batch needs its own current receipt.

## Review a source-linked draft batch

```text
python -B <skill-dir>/scripts/fidelity_review.py status project/manifest.json chapter-1
python -B <skill-dir>/scripts/fidelity_review.py prepare project/manifest.json ch01b01 project/review/ch01b01 --context project/review/context.json --bundle project/pages --compact-margins
```

Prepare the packet once the writer has finished the draft, including its last checks. If the draft changes, prepare a new packet and recheck the affected passages. Use the [bundle](checkpoints-and-review.md#bundle-a-scene) for ordinary vertical prose. It supplies the review guide, compact Japanese and all ordered logical pages together. Read these before the draft. Use `--show --compact` instead of the two bundle options for text with separate image lookup.

`--show` prints the source side. On resume, use `fidelity_review.py show project/review/ch01b01`. It lists page crops, Japanese by group and stable ID, skips and neighboring context. Extra `OCR` rows show changed, excluded or unlinked readings in page order. Keep the full JSON files on disk. Open the source and all original-resolution logical pages in the batch together. Use `inspect_source.py pages MAP ...` to obtain or reuse full-page crops. Check all print in scope including missed lines, joins, headings and artwork. Before opening the draft, note only consequential readings and uncertainties by ID in a few words each. Skip plot summaries.

For long batches add `--compact` to `prepare --show` or either `show` command. Apply the displayed prefixes when writing decisions. Under `@ groups u1:` and `@ lines p00014-`, the row `[3] l0008 …` means group `u1:3`, passage `p00014-l0008`. Continue the group until the next bracketed heading, even across a page turn. Skips and file references stay in full. Omit `--compact` to see every ID in full.

```text
python -B <skill-dir>/scripts/fidelity_review.py show project/review/ch01b01 --draft --compact
```

The draft view includes the profile's `register` note and matching terms as saved at preparation. A `glossary` in `--context` takes precedence over automatic selection. Keep reader examples in `register`, outside that source-side context. If the requested voice changes, prepare a fresh packet for affected work.

Read the compact Chinese straight through for ordinary fiction. When alignment is hard to follow, add `--paired` to the draft command. Each `原` line joins the current Japanese passages above their Chinese group, including across page turns. Check the earlier source view for exact passage boundaries and skips. This option repeats the Japanese once. Both views require the same independent source reading and review coverage.

The draft shows `!break` before a new scene. Verify the gap against the image. The break occupies a block without a source ID, so split checked ranges at the gap and use the group numbers shown. For example, a break at block 4 gives `["u1:1-3","u1:5-8"]`.

Compare every numbered Chinese paragraph with the source. Check omissions, additions, quantities, negation, subject, time, causality, repeated actions, implications, relationships and voice. At a vertical page turn, read the last column and the next page's first column together. Check who finishes the sentence and where the quotation ends.

Hold unresolved material. Save verified OCR corrections and wholly undetected passages through the [source-review procedure](ingest-and-ocr.md#targeted-evidence-and-persistent-review). Use a fresh numbered ledger for new or reordered source IDs. After a source change prepare a fresh packet directory and recheck affected passages before staging. Reuse unaffected decisions.

For a manual supplement whose original pages are missing from the automatic packet, pass `--source-page MAP` once per page in reading order. When using this option, supply the complete ordered page set for that batch, including pages already linked by OCR.

Follow the [scene review guide](review-scene.md) for prose and source checks. The source bundle includes the guide. Match the reader's examples and the [narrative voice](draft-scene.md). For fidelity-only requests limit prose changes to calques that obscure the action, break character or force a reread. A preference for a synonym alone warrants no edit.

Save a UTF-8 decision object. Record only work actually performed. List `checked` groups and `screenshots` page IDs in packet order. Use inclusive ranges for consecutive checked groups in one unit, e.g. `["u1:1-8","skip:9","u1:9-15"]`. List skips separately. Stage expands ranges and verifies the exact list before saving the full receipt.

Use an empty `edits` array when the translation stands. Record the exact substring being replaced, its replacement and one short reason per edit. Include `paragraph` for a group with multiple target paragraphs. Remove a redundant paragraph by replacing it with an empty string. Use numbered-ledger reconciliation when the edit changes aligned block boundaries.

In a compact draft `[3 ×2 ¶1]` means group 3, two source references, first target paragraph. Cite affected `passages` by ID (or `file#block` for a supplement) or by their one-based positions within that group in source order. For example `[2]` cites the second reference even across a page turn. Stage saves the expanded IDs and full source references. Omit the list only when the group has one reference.

```json
{
  "packet": "copy the id from source.json",
  "checked": ["ch01b01:1"],
  "screenshots": ["p00014", "p00015"],
  "unresolved": [],
  "edits": [
    {"block": "ch01b01:1", "paragraph": 2, "before": "敲了三下铜锣", "after": "在台下敲响铜锣", "passages": ["p00014-l0008"], "reason": "The source specifies the location and leaves the number of strokes open"}
  ],
  "metrics": {}
}
```

`stage --proof` validates the proposed substitutions and prints the resulting Chinese as continuous prose. It writes neither the translated batch nor a receipt. Check the joins and voice in context, amend individual decisions as needed, then stage without `--proof`. For a single ready batch, `stage ... --publish project/manifest.reviewed.json` also runs publication and returns the resume status. For several consecutive batches, stage each and publish the group once.

When a change could affect meaning, use `stage MANIFEST PACKET DECISION --proof --paired` for the same reading. After the continuous Chinese, this prints each edited group's Japanese once, followed by the proposed substitutions in application order. The paragraph number refers to the draft, including paragraphs proposed for removal. Check scope, direction, degree, tense and agency. Revert an edit if it loses a distinction. Omit both flags when staging. Unchanged groups still need the earlier source review.

```text
python -B <skill-dir>/scripts/fidelity_review.py stage project/manifest.json project/review/ch01b01 project/review/ch01b01/decision.json --proof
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
