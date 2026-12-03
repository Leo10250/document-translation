---
name: document-translation
description: Capture or import Japanese book pages, transcribe them with NDLOCR-Lite v2, translate into Chinese, and resume, review, or export a source-linked EPUB. Honor individual capture, OCR, translation, and export requests.
---

# Japanese-to-Chinese document translation

1. **Set scope.** Establish the Japanese edition/span, project directory, Chinese writing convention (Simplified or Traditional), register, artwork handling, and requested stop point. Keep book-specific material and terminology in the project.
2. **Resume the first unfinished stage.** Inspect the latest verified checkpoint and its next anchor. Reuse captures, raw OCR, reviewed corrections, glossary, and accepted translations. Preserve an existing project's compatible manifest and tools. Probe the actual write destination before a fresh run or after a host/permission change.
3. **Obtain source.** Prefer accessible digital text and permitted exports. Otherwise inventory existing images or capture missing pages using [capture.md](references/capture.md). Retain page identity, independent loading checks, stable final frames, and durable saves. Never bypass reader restrictions.
4. **Prepare Japanese text.** Follow [ingest-and-ocr.md](references/ingest-and-ocr.md). Use NDLOCR-Lite v2 exclusively for document OCR, in bounded batches over indexed crops. Tesseract serves only live numeric page verification. Reuse validated raw results; normalize without rewriting. Normally consume source-linked normalized passages, not raw XML/JSON or screenshots.
5. **Translate numbered passages.** Use [checkpoints-and-review.md](references/checkpoints-and-review.md) to prepare a ledger from source maps or accessible text. Read only the relevant glossary and adjacent narrative context. Preserve meaning, ambiguity, character voice, negation, quantities, names, headings, and scene breaks. Merge/split passages where appropriate; no abridgment or invented prose.
6. **Resolve source uncertainty.** Review suspicious wording and machine-reported omissions, overlaps, empty pages, exclusions, or uncertain joins. Retrieve targeted original-image crops by passage, substring, or batch alias. Include ruby when it affects terminology or interpretation; detected ruby is not necessarily transcribed. Persist verified corrections. Use representative visual spot-checks at pilot/layout boundaries, not full-resolution inspection of every page.
7. **Review artwork.** Check extracted candidates and a compact source overview for missed illustrations. Preserve prose on mixed pages and complete spread compositions. Accept original-resolution crops and place figures at narrative anchors using the existing manifest.
8. **Accept durable work.** Check capture scope, OCR processing, every source line's disposition, and translation coverage separately. Successful OCR is not visual verification. Reject stale pending batches. Retain accepted translations after source changes, but review affected blocks before export. Reopen validated files before advancing the checkpoint.
9. **Export when requested.** Follow [epub.md](references/epub.md). Build from current reviewed text and figure placements, label partial scope, and distinguish local validation, reader preview, and delivery.

Use optional scripts or equivalent available tools while preserving source locators, revision checks, and coverage. Do not automatically translate an OCR-only request or rebuild finished stages.
