---
name: document-translation
description: Use to capture a paged reader, run OCR on saved screenshots, or translate, resume, review, and package a long document or book. Start at the first unfinished stage, preserve reading order and illustrations, and build EPUB from reviewed translations.
---

# Document translation

1. **Set scope and stop point.** Resolve the working directory, source edition and span, target language and register, artwork handling, and deliverable. Honor requests for individual stages such as “capture only,” “OCR these screenshots,” and “build from reviewed translation.”
2. **Find the first unfinished stage.** Inspect the latest verified checkpoint and reopen the next source anchor. Prefer accessible text, then checked OCR, then indexed images, then uncaptured pages. If the required scope is already translated and reviewed, go straight to export. Start from existing files and use the project's compatible checkpoint format and tools. Test a small write and replacement in the actual working directory before a new batch.
3. **Capture missing pages.** For live capture, use [the capture reference](references/capture.md). Pilot a page turn, both halves of a spread, and a save. Continue with verified batches between stable layout boundaries. For screenshots already on disk, index the existing files and obtain only missing or unusable source.
4. **Recover source text.** Screen a short OCR sample for reading order and paragraph breaks. Batch the remaining pages, reuse valid cached results, and target failed pages or suspect regions for review. Verify joins by the actual text or artwork.
5. **Translate and checkpoint.** Work a scene or section at a time. For cached text, the [batch helper](references/checkpoints-and-review.md#prepare-and-validate-numbered-prose) can prepare short IDs and check coverage before saving. Consult the glossary and adjacent context. Preserve meaning, headings, scene breaks, and the position of figures. Reopen the accepted source and translation files before advancing the checkpoint. Retain reusable captures and OCR through final validation.
6. **Export and verify.** Build from the verified sequence. Check coverage, reading order, embedded images and placement, and navigation. Label a partial export with its endpoint. Record local verification, reader preview, and delivery separately.

## Read as needed

- [Live capture](references/capture.md) for pilot, controls, layout profiles, and resume.
- [Ingest and OCR](references/ingest-and-ocr.md) for existing screenshots, layout changes, and OCR.
- [Checkpoints and review](references/checkpoints-and-review.md) for resume, batch saves, glossary work, and the portable manifest format.
- [EPUB](references/epub.md) for the optional exporter and validation commands.

Use the optional scripts or equivalent tools available in the session. Use file APIs for reads and writes and reserve screen interaction for acquiring source material.
