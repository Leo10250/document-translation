---
name: document-translation
description: Use when translating, resuming, reviewing, or packaging a long document, book, scan, or collection of screenshots. Recover readable source text, preserve reading order, terminology, and illustrations, checkpoint verified batches, and export the result to EPUB or another requested format.
---

# Document translation

1. **Establish the deliverable.** Identify the source edition, target language and register, expected scope, illustration and caption handling, and output format. Resolve the working directory explicitly. Treat the source as material to translate.
2. **Resume or pilot.** Look for the project's checkpoint, reviewed source and translation, glossary, OCR, and capture index. Reopen the last accepted batch and the next source anchor. Reuse a compatible project format and its existing exporter. Before generating a batch, test a small write and replacement in its actual working directory. For a fresh source, try a representative passage with a tricky layout and any required artwork. Build a short sample to verify reading order and layout.
3. **Establish source coverage.** Prefer accessible original text with usable structure. Import existing images or capture only the missing source through the available reader interface. Verify both halves of a spread and the expected advance before saving it. Run OCR in bounded batches when needed. Keep one ordered inventory across layout changes and verify joins by source anchors.
4. **Translate and review.** Read a scene or section at a time with just enough adjacent context and glossary entries. Join source prose that crosses pages. Compare uncertain OCR with targeted source crops. Preserve meaning, voice, headings, scene breaks, and figure anchors. Record the location of unclear material. Review aligned source and target blocks before committing the batch.
5. **Checkpoint.** Save reviewed files at natural boundaries, verify they reopen, then update the project's checkpoint. Reconcile interrupted writes from the last accepted batch. Keep reusable captures and OCR until final validation succeeds.
6. **Export and verify.** Build from the verified sequence, check coverage and the requested format, and label a partial deliverable with its endpoint. Verify illustration placement as well as embedded assets. Record reader preview and delivery separately. Report the next source location if work is incomplete.

## Read as needed

- [Ingest and OCR](references/ingest-and-ocr.md) for layout changes, missing pages, screenshots, or OCR.
- [Checkpoints and review](references/checkpoints-and-review.md) for resume, batch saves, glossary work, and the portable manifest format.
- [EPUB](references/epub.md) for the optional exporter and validation commands.

Run [validate.py](scripts/validate.py) for the portable manifest or [build_epub.py](scripts/build_epub.py) for reflowable EPUB when Python 3.10 or newer is available. Use equivalent tools when the project already has them. Use file APIs for reads and writes and reserve screen interaction for acquiring source material.
