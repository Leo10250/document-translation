# Ingest, NDLOCR, and source review

## Acquire and index

Prefer accessible Japanese text or a permitted export. Retain exact edition, logical reading order, requested scope, blanks, figures, and terminal anchor. Use stable IDs rather than treating printed labels as unique identities across editions/layout changes. Follow [capture.md](capture.md) for live reader acquisition. Never replace original images with OCR visualizations or resized inputs.

Existing single-page files can be indexed in the supplied order:

```text
python -B <skill-dir>/scripts/capture_pages.py import <capture-index.json> --layout scan --first 12 <page12.png> <page13.png>
```

Spreads use the same index with configured normalized crops, in reading order. For example:

```json
{
  "schema_version": 1,
  "pages": [
    {"id": "p00012", "image": "spread.png", "crop": [0.5, 0, 1, 1]},
    {"id": "p00013", "image": "spread.png", "crop": [0, 0, 0.5, 1]}
  ]
}
```

Paths are index-relative or explicit originals. Omit crop for a single page. Deliberately verified non-text pages may have kind `blank` or `illustration`; mixed pages remain text. OCR still processes non-text pages to retain layout/illustration evidence. Do not split every wide image at its midpoint.

Keep the source index and original captures outside the managed OCR output directory. Imported images with EXIF rotation require an explicit oriented-input workflow; the helper rejects ambiguous native coordinate mappings rather than guessing.

## Batch OCR

Install Pillow and official NDLOCR-Lite v2.0.0 in an isolated Python 3.11+ environment. Missing default weights are downloaded by the official CLI on first execution; pre-provision its model cache for offline work. Use CPU. GPU optimization is deferred. Tesseract is only the capture subsystem's digit-label utility.

```text
python -B <skill-dir>/scripts/ocr_images.py <capture-index.json> <ocr-directory> --python <ocr-python>
python -B <skill-dir>/scripts/ocr_images.py <capture-index.json> <ocr-directory> --only p00012
python -B <skill-dir>/scripts/inspect_source.py status <ocr-directory>/ocr-results.json --summary
```

Use the same --python environment when resuming. OCR defaults to sequential batches of 16 pages and a 600-second batch timeout, independent of the translator's working batch. Models load once per batch and inference runs only for uncached or invalid raw results. --enable-tcy is opt-in for a representative pilot. Default detector thresholds and weights come from the installed upstream v2 CLI. Do not expose an engine registry, run dual OCR, or assume a longer recognition model is more accurate.

The runner stages temporary indexed crops and retains their offsets into the EXIF-oriented original. It checks the complete native TXT/JSON/XML triplet, matching dimensions and text, before caching it. Complete page outputs survive partial subprocess failure. On Windows the runner retries a denied move of a staged raw directory up to three times. If a page still fails, check the recorded error and retry that page with `--only` after resolving the cause. Missing/invalid pages remain failed for targeted retry. A zero exit code or nonempty TXT is insufficient.

Raw cache identity includes effective source pixels/crop, installed code and class/character configuration, model identities, and relevant options. Raw files are immutable. Normalization is rebuilt from cached evidence without inference. Illustration extraction and reviewed decisions do not invalidate raw recognition. The ordered report includes all indexed pages even after --only.

## Outputs and conservative normalization

- `raw/<page-and-key>/`: native TXT/JSON/XML plus compact provenance and file hashes.
- `source/<page>.json`: authoritative current source map with line order/hierarchy, original-pixel boxes, dispositions, passage revisions, ruby regions, illustrations, and reviewed corrections.
- `source/<page>.txt`: disposable normalized text projection. Use the JSON source map when preparing a translation ledger so revisions and review flags remain enforced.
- `illustrations/`: lossless original-resolution candidates.
- `ocr-results.json`: ordered processing/coverage summary. Inspection status reads current maps, including corrections made after this report was written. For whole books, save the per-page OCR log locally, check the exit code and read any capture warnings on stderr. `status --summary` shows totals and the first item in each pending category. Use `status MAP` for detail or omit `--summary` to save the full report.

For each translation batch, read the map's current `passages` in order, including each passage's `id`, `text`, and `status`, alongside the corresponding original-resolution logical pages. Include structural issues and illustration candidates. Keep the raw triplets for provenance and replay.

Every recognized line is included, excluded with a reason, or flagged for review; mappings cannot silently drop or duplicate lines. Use finite, unique upstream ORDER when available; otherwise retain native XML order and report the limitation. Keep text-block membership. Never globally sort columns by X, rewrite awkward prose, infer missing text, or silently deduplicate repetition.

Native line `confidence`/XML `CONF` is detector confidence. Normalized v2 maps label it `confidence_kind: detection` and leave `recognition_confidence` unknown. High values do not rule out omitted phrases, duplicated wording, small-kana errors, or incorrect names.

**V2.0.0 standalone CLI limitation:** its detection-to-XML records omit pred_markdown_style, so emitted PRED_MARKDOWN can be default zero. The internal array path supplies the field. The current runner uses the official directory CLI and does not trust these formatting predictions. It retains physical lines as conservative passages; the existing batch helper can merge/split them. No upstream patch or elaborate paragraph reconstruction is required.

Repeated/overlapping regions, cross-page lines, empty expected text pages, invalid coordinates, and text overlapping non-text layout blocks remain reviewable. Body-text TYPE is not proof of narrative content: upstream's no-line fallback can recognize artwork detections and label them as body text. Captions/embedded text are retained for review, not silently discarded.

Ruby blocks retain candidate associations to nearby body lines and original coordinates. They are not claimed as transcribed. Recover their readings selectively when aliases, special terminology, or literary effects affect interpretation.

## Basic native-output import

```text
python -B <skill-dir>/scripts/ocr_images.py <capture-index.json> <ocr-directory> --import-dir <native-output-directory>
```

No NDLOCR installation is needed merely to import complete native triplets. Name outputs by logical page ID for cropped inputs, or the original image stem for full-image inputs. Exact names and matching JSON/XML dimensions are required. Keep using --import-dir when resuming that imported cache. Native outputs do not prove the original configuration or image digest; the map records that limitation.

Full-spread imports filter lines by indexed page coordinates without attempting sophisticated reading-order reconstruction. Crossing regions require review. Spread artwork retains its full detected composition. If metadata is inadequate, rerun just the affected indexed pages. Originals and prior raw outputs remain intact.

## Targeted evidence and persistent review

Screen upcoming source maps and reuse the project cache across batches and sessions. Use the NDLOCR environment for any same-engine split retries. Prepare the full-resolution reading images together in page order. `pages` prints the image paths and retains evidence sidecars on disk. It verifies existing crops before reuse.

```text
python -B <skill-dir>/scripts/inspect_source.py screen <first-source-map.json> <second-source-map.json> --cache <screen-cache>
python -B <skill-dir>/scripts/inspect_source.py pages <first-source-map.json> <second-source-map.json>
```

Read both `review` and `attention` and carry relevant warnings into translation. The screen estimates character pitch on regular vertical prose and flags short text and repetition. A short-text warning survives split agreement. Ineligible or failed repetition retries remain queued. Compare candidate readings with the print when establishing the wording.

For vertical novels, add `--policy conservative` to inspect disagreements and almost empty columns, including dialogue detected as title text. A `sparse_column` is at least five times as tall as it is wide with at most two recognized characters. Look for missing speech, symbols and Latin text. Preserve deliberately obscured print such as black squares. Check adjacent columns and the next page before completing a sentence. Check short headings, elongated vowels, small っ and ellipses against the print. See [the screening options](#trial-repetition-screening) for cache and retry behavior.

For recurring names with uncertain OCR, add `--watch-name ミレーナ` to `screen`, repeating the option for a few relevant glossary spellings. Check `name_hints` against the page and ruby. It groups readings that differ by one character from a single watched name, including names split across columns on one page. It checks whole runs of at least three katakana or kanji, so adjacent titles, alternate spellings and page breaks can cause misses or false alarms. Hints follow current text even on cache hits and never change readiness or spelling.

Read the original page and its OCR together while drafting. Pay particular attention to visible layout when pitch samples are insufficient or the layout is unsupported. A successful screen can still report `source_unavailable` or `full_page_review_required`. Hold affected material if an image is unavailable or unreadable, text is missing and unresolved, or reading order or meaning is materially ambiguous.

On horizontal Japanese pages, `short_rows` in a full-page alert points to lines with less text than their width suggests. Compare the middle as well as the ends with the print. Spacing can trigger a false alarm. These hints use the current reading even on cache hits. Check the entire page regardless.

For a difficult horizontal line at least ten times as wide as it is tall, try `recognition_candidate.py MAP CANDIDATES LINE --short-row --compact` with the OCR environment. Supply up to eight IDs together to reuse the recognizer. It reads two unpadded halves, left to right. Verify the join and both halves against the original before using `correct`. The full candidate stays on disk. A retry never changes the map or clears a warning.

The screen cache stores derived signals and split readings keyed to source identity and recipe. Reuse it after corrections, pauses, and cache-resumed normalization. Verification records remain in the source maps.

```text
python -B <skill-dir>/scripts/inspect_source.py show <source-map.json> --id p00012-l0002
python -B <skill-dir>/scripts/inspect_source.py show <source-map.json> --text "suspected OCR substring" --context 1
python -B <skill-dir>/scripts/inspect_source.py show <ledger.json> --block 002 --zoom 3
python -B <skill-dir>/scripts/inspect_source.py show <source-map.json> --full-page
```

Open the returned images. `show --full-page` returns an original-resolution logical page and evidence sidecar. Read the ordered passage text from the map. Reuse viewed full-page evidence when it supports the decision. Use `--context 1` for uncertain joins. `--id` accepts several lines/passages on one page, and substring lookup can span physical lines. Use `--full-image` when the original spread is needed.

For small kana, ruby or diacritics, add `--zoom 2`, `--zoom 3` or `--zoom 4` to a targeted `--block`, `--id` or `--text` selection. Open the returned `zoom` file to see enlarged pixels. Cite the native `image` for corrections. The display copy carries no evidence coordinates.

After actually viewing the evidence:

```text
python -B <skill-dir>/scripts/inspect_source.py correct <source-map.json> p00012-l0002 --expect-text "exact current Japanese line" --text "complete verified Japanese line" --reason "Visual correction" --evidence <crop.png>
python -B <skill-dir>/scripts/inspect_source.py correct <source-map.json> p00012-l0003 --decision excluded --reason "Verified running header" --evidence <crop.png>
```

Omit `--text` to accept an uncertain line unchanged. For a correction, pass the exact current line with `--expect-text` and the complete visually verified Japanese line with `--text`, including any recovered clause. Read back the affected passage and its neighbors. Evidence must match the capture and contain the line. Corrections retain before/after text, source identity, location, evidence, and reason. Changes to the source, recognition, or saved evidence reopen the affected screening decisions.

For an entirely undetected passage, save a verified UTF-8 supplement with the original-image locator, evidence, and exact narrative anchor. Bind the file in the source inventory and include it in ledger order. If the anchor falls between two passages in the same map, use separate ledgers at that boundary. Verify placement in the assembled chapter.

If OCR missed an entire text page, view the original and save its complete transcription. Run `inspect_source.py page MAP --kind text --supplement FILE --evidence PAGE --reason TEXT` and bind that file in `source_inventory.supplements`. Include its original page in the ordered `--source-page` list for fidelity review. A changed transcript, changed evidence, or newly recognized material reopens reconciliation.

If a previously reviewed OCR line disappears on reprocessing, use `inspect_source.py retire-review MAP LINE_ID --evidence PAGE --reason TEXT` after checking the original page. This archives the old decision. Reconcile affected translations and recover any still-present text under its current ID or in a verified supplement.

For a verified reading-order repair, use full-page evidence and list **every raw line ID exactly once**, including excluded IDs:

```text
python -B <skill-dir>/scripts/inspect_source.py order <source-map.json> p00012-l0002 p00012-l0001 --reason "Sequence verified against original page" --evidence <page-crop.png>
```

This stores a supported `order_review`, applies it before neighbor-sensitive passage revisions, and replays it on cached normalization. Changed pixels, raw identity, line IDs, or missing/changed evidence block reuse. Older project-specific order metadata is not automatically upgraded; reverify it through this command.

After individually reading several lines in the same evidence image, `inspect_source.py review-lines <source-map.json> <decisions.json> --evidence <crop.png>` saves up to 32 explicit decisions atomically. The JSON object contains `decisions`, each with `id`, `reason`, and optional `after`, `expected_text`, and `decision` (`included` by default). Use one disposition per group. Each line retains its own evidence and decision. Any invalid decision prevents the whole save.

For an already suspicious long vertical column, an opt-in same-engine experiment is available:

```text
python -B <skill-dir>/scripts/recognition_candidate.py <source-map.json> <candidate-directory> p00012-l0002
```

Run in the NDLOCR v2 environment with existing weights. It retains a separate, fingerprinted full-column repeat and two-segment candidate in original-pixel coordinates. Inspect the original line and split boundary, then accept only verified wording with `inspect_source.py correct`. Splitting fixed severe development omissions and increased held-out errors from 54 to 68 across 24 pages. Use split readings for triage and recovery candidates.

An invalid line without usable coordinates can be explicitly excluded using full-page evidence. For a visually confirmed out-of-bounds layout false positive, use `inspect_source.py exclude-block <source-map.json> <reported-block-id> --reason "Verified false detection" --evidence <page-crop.png>`. These are recorded review decisions, not silent normalization omissions.

An empty OCR page is not automatically blank. Inspect its full page, then explicitly classify it when justified:

```text
python -B <skill-dir>/scripts/inspect_source.py page <source-map.json> --kind blank --reason "Verified empty verso" --evidence <page-crop.png>
```

Use illustration instead of blank for verified artwork-only content. Resolve any recognized lines before accepting an empty non-text page. Update the project's expected unit kind accordingly.

### Optional strict transcription audit

For work that requires clearance, explicitly confirm queued lines and use full-page evidence with `review-lines` to confirm every remaining recognized line on layout-fallback pages. Run `screen <maps> --cache <screen-cache> --check` to test clearance from cached results and current evidence without running OCR. Missing or stale records, pending warnings and unresolved layout fallbacks fail the check. `translation_batch.py prepare --screen-cache <screen-cache>` enforces the same clearance on every supplied map, including maps used only in part, and can reject an otherwise translatable page.

### Repeated running titles

Use `inspect_source.py titles MAP ... --exemplar MAP --id LINE --output NEW_DIRECTORY` with a visually verified title strip. If the exemplar contains a leading folio, supply the verified width of the title text alone with `--title-width`. Open every returned sheet at native resolution and check the entire strip. Then pass the preview and a JSON selection with `members` and `reason` to `inspect_source.py exclude-titles TITLES.json SELECTION.json`. The selection uses the full member keys from the manifest. Keep headings, dividers and ambiguous strips for individual review. Rescreen after applying the per-line decisions. A partial run reports completed and pending keys.

### Trial repetition screening

Use `screen MAP ... --cache CACHE --policy conservative` for the opt-in trial. It runs the split on shorter columns that meet the 20:1 aspect ratio. It keeps every disagreement, incompatible closing quotes, failed retries and unsupported geometry. Exact agreement can defer a repetition alert. The JSON `deferred` entries retain the original reading, comparison and digest for audit. Read the originals during translation and use the same policy with `screen --check` and `translation_batch.py prepare --screen-policy conservative --screen-cache CACHE`. Use the legacy default to reproduce earlier queues.

### Short-column suggestions

For a suspect column at least ten times as tall as it is wide, run `recognition_candidate.py MAP CANDIDATES LINE --short-column --compact`. Give several line IDs on the same page together. This explicit retry uses a two-pixel margin where clear of page edges, neighbors and ruby. The original 20:1 limit still applies to automatic repetition retries. Inspect the print with `show MAP --id LINE --context 1` and verify the whole line, split point and neighbors. The full suggestion and crop coordinates stay on disk. Use `correct --expect-text` to record the verified reading. A retry never clears the alert.

### Grouped page review

Add `--tasks` to the screen command for a page-oriented view of structural and layout findings and individual column tasks. Supply `--candidates DIRECTORY` to include current short-column suggestions and `--frames PREFLIGHT.json` to link physical capture concerns. Each grouped item points back to its original finding. The full page, reading order and drawing coordinates are available for inspection. Open clean full-resolution evidence with `show MAP --full-page`.

To save a larger set of individually reviewed lines, pass the task revision and explicit line decisions to `review-task-lines MAP SELECTION.json --evidence PAGE.png`. Include each line’s current `expected_text`. The command saves groups of up to 32 with the same disposition and returns completed and pending IDs. Reopen the task before continuing a partial save. Use the existing order, figure, page and block commands for separate decisions. Rescreen after reviewing a page.

## Illustration coverage and placement

During the same reading, compare candidate bounds with the original, check for missed illustrations, and retain captions and prose on mixed pages. Native XML 図版 blocks supply candidates. Extract from original-resolution pixels and validate bounds and decoding.

Use a contact sheet for an inventory or spread question and full-resolution evidence for detailed lettering or composition decisions.

```text
python -B <skill-dir>/scripts/inspect_source.py contact-sheets <capture-index.json> <overview-directory>
python -B <skill-dir>/scripts/inspect_source.py show <source-map.json> --full-image
python -B <skill-dir>/scripts/inspect_source.py figure <source-map.json> <figure-id> --reason "Composition and bounds verified" --evidence <spread-crop.png>
```

Supply --bbox left top right bottom in original-image pixels to adjust a candidate. Use figure ID new plus --bbox to recover a missed illustration manually. A crop touching a page edge may belong to a spread composition: review the full source, retain the composition, and avoid automatic nearby-box merging. Thumbnails are coverage overviews, not transcription evidence.

Add --reject when reviewing an illustration false positive. Manually recovered candidates persist on cache reuse; changed source pixels require their review again.

Accepted candidates remain distinct from final story placement. Reuse the existing manifest's figure blocks, captions, cover setting, and inline positions. Place each accepted illustration once at its narrative anchor; do not duplicate a spread candidate present in two page maps.

## Review triggers and quality pilot

While drafting, follow all printed columns and transitions, including unflagged text. Check names, quantities, units, dates, negation, qualifiers, speakers and actors against the page when wording is uncertain. Look for plausible substitutions, repeated wording and lost clauses, which can survive as fluent Chinese. Preserve punctuation and ruby when they convey interruption, emphasis, aliases or other literary effects. If a consequential miss or layout issue warrants further work, inspect the affected material.

Keep separate claims for capture scope, OCR processing, normalization line coverage, visual review, and translation coverage. Line accounting proves what happened to recognized text; it cannot prove that the detector saw every source character.

For layout calibration or an independent evaluation, compare representative authorized pages with manually verified references. Measure transcription, order and layout, missing or extra lines, paragraph handling, locators, artwork coverage and inspection effort. Record initialization, batch and cache durations separately from translation and evaluation. Existing Tesseract results may serve as a historical baseline. Record unavailable checks.
