# Ingest and OCR

## Choose the quickest adequate source route

| Source available | First pass |
| --- | --- |
| Text or structured document | Extract through its supported interface, preserving section order, breaks, footnotes, and figure locations. Spot-check reading order against the visual source. |
| Saved images or scans | Inventory and decode existing files. Inspect progress and obtain only missing or unusable units. |
| Visible reader pages | Test normal text selection or export. If the page is available as an image, try existing capture tools or manual captures. Pilot before committing to a method. |

Use an explicit project directory for writes. Record the edition, layout, and expected end of the work. Keep the URL, filename, printed label, or reader position needed to find a source unit again. Treat those labels as observations. Use stable IDs in the logical reading sequence.

## Capture reliably

- Keep a consistent layout through a run. Prefer a named window or content region. When driving the reader, confirm focus and identity before each navigation action.
- If automated, use one deterministic loop for verify, save, and advance. Wait for the expected new page and stable rendered content. Check each displayed page region for loading, error, or incomplete rendering. Use the best signals available in the pilot. A timer or a stable image alone can accept a stale or loading frame.
- Verify each saved image can be reopened. Record every page actually covered by a spread. Verify a single-page gap visually before classifying it as a genuine blank. Preserve foldout artwork as one image when practical. Treat blank pages, illustrations, and failed captures separately.
- Stop navigation on timeouts, focus changes, repeated frames with unchanged identity, unexpected advances, or layout uncertainty. Reopen the reader if needed and compare the visible page with the last verified capture. Keep the good files. Resume from the first uncovered content.
- At a pagination change, match the actual text or artwork on both sides. Record where to stop using the first layout and where to start using the second. If there is a gap, capture just enough overlap to prove both joins. Review near-duplicate candidates before excluding them. Repeated headers, words, and artwork can be intentional.

## OCR and source review

- Pilot representative dense text, dialogue, columns or marginalia, and any vertical or right-to-left text. Verify column order, paragraph boundaries, punctuation, annotations, and names. Choose the available extractor or OCR model and crop that actually perform well on the source. A local engine is convenient when it can run a whole batch. Vision can resolve difficult units or short regions.
- Retain raw captures and raw OCR, with normalized and checked text in separate files. Cache recognized text by source identity or image digest, crop/orientation, model/version, language, and options. If one capture changes, invalidate its affected cached entries. Limit concurrency, set per-unit timeouts, and record failed units for a targeted retry.
- Use contact sheets to locate art and small crops to review suspect lines. Review names, negation, quantities, speaker changes, page joins, and garbled or low-confidence text. Record unresolved passages at a stable locator. Never infer missing prose from surrounding context.
- Measure capture or extraction, OCR, and translation/review separately on long runs. Optimize the slowest stage once the pilot establishes quality.

## Existing images and batch OCR

Use the existing project's verified OCR when present. The optional image tools require Python 3.10+ and Pillow. The OCR runner also requires Tesseract and the selected trained models.

```text
python -B <skill-dir>/scripts/capture_pages.py import <capture-index.json> --layout scan --first 12 <page12.png> <page13.png>
python -B <skill-dir>/scripts/ocr_images.py <capture-index.json> <ocr-directory> --lang jpn_vert --psm 5 --jobs 4
```

The import command accepts existing single-page images in the supplied order and verifies that each decodes. For spreads, use an index emitted by live capture or map the regions yourself. This example has a right-to-left spread.

```json
{
  "schema_version": 1,
  "layout": "spread-a",
  "pages": [
    {"id": "p00012", "image": "images/spread.png", "crop": [0.5, 0, 1, 1]},
    {"id": "p00013", "image": "images/spread.png", "crop": [0, 0, 0.5, 1], "kind": "illustration"}
  ]
}
```

Use index-relative file paths where possible. An absolute path can reference an existing original. List units in reading order with unique IDs. Omit `crop` for a full image and use `kind` of `illustration` or `blank` for intentional non-text units. Reconcile repeated page labels across layouts in the source inventory before translation.

Choose the OCR language and segmentation mode for the source. The Japanese example above uses the vertical model. Tesseract can also use combined models such as `eng+fra`. Pass `--tesseract` or `--tessdata-dir` if needed. Try `--only p00012` for a pilot or targeted retry. The runner stores one text file per page and cache key and emits an ordered report for the invocation as `ocr-results.json`. It reuses text when the selected model, options, and effective image region match. Check failed and empty-text results before marking source coverage. Use the report and source images to build reviewed text.
