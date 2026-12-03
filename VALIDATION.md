# Refactor validation — 2026-12-03

## Automated checks

The amended implementation passes 51 synthetic regression tests using:

```text
python -B -m unittest discover -s tests -v
```

The skill-creator frontmatter/scaffold validator passes. Git whitespace validation passes. Ordinary tests do not download models, require a GPU, or use book captures/translations.

Coverage includes the original checkpoint/EPUB regressions, independent left/right/both loading panels, numeric capture isolation, timeout and failed-write recovery, bounded OCR batches, partial-output recovery, crop/model cache invalidation, immutable raw results, corrupted-cache rejection, exact coordinate/pixel lookup, reading order, explicit line dispositions, duplicate/overlap warnings, ruby metadata, artwork fallback/captions, illustration extraction/repair/rejection, manual spread recovery, contact sheets, basic imports, ambiguous filenames, source corrections, and project relocation.

A subprocess walkthrough exercises native-output import → numbered source preparation → Chinese translation commit → EPUB build/validation → verified source correction. It then confirms that the accepted translation and prior EPUB remain unchanged while stale pending acceptance and export are rejected. Passage-level tests show that a correction flags the affected accepted block while an unrelated block remains current.

## Installed upstream inspection

The selected Python environment reports NDLOCR-Lite 2.0.0. The runtime probe resolves its official default model identities and fingerprints installed inference/configuration/reading-order code without downloading weights.

The formatting issue was reproduced with the installed `ndl_parser.convert_to_xml_string3` using synthetic detection records:

| Detection record supplied to XML conversion | Emitted PRED_MARKDOWN |
| --- | --- |
| Six fields, matching the standalone image/directory path | 0 |
| Seven fields, including a supplied formatting prediction of 2 | 2 |

The standalone path omits `pred_markdown_style`, while the internal image-array path supplies it. The implementation therefore uses native order and hierarchy but does not infer paragraphs from the standalone CLI's zero-valued formatting attributes. No upstream patch was made.

The native no-line fallback can create body-text lines from non-text detections. Source preparation reconciles those lines against XML layout blocks and flags overlaps instead of treating nonempty TXT or body-text TYPE as evidence of prose.

## Remaining integration checks

No representative book captures are present in this repository/workspace, and no default ONNX weights were present in the inspected model cache. Real-book inference, live reader capture, and reader-preview/EPUBCheck integration were not performed. No real-world OCR accuracy, throughput, token reduction, or inspection-effort improvement is claimed. Synthetic engine tests mock inference; the installed XML-parser reproduction is not an OCR accuracy test.

For the fresh book project, run a representative pilot before scaling up. Include dense prose, dialogue, headings, ruby, horizontal text, mixed artwork/prose, artwork-only pages, and spread compositions. Use manually verified source text as ground truth, and record:

- Character substitutions/deletions/insertions separately from reading-order/layout errors.
- Missing/extra source lines and zero unexplained omissions/duplications during normalization.
- Correct original-image evidence crops and preserved ruby locations.
- Illustration recall, false positives, boundaries, and story placement.
- Model initialization, steady-state batch duration, cache reuse, and targeted inspection effort.

Compare historical Tesseract results if available; do not add it back as a document fallback. Retain representative visual spot-checks and structurally triggered review even when the Japanese reads naturally. Successful OCR processing, source-line accounting, visual verification, and translation coverage remain separate claims.

## Deliberately deferred

GPU optimization, sophisticated full-spread reconstruction, automatic composition merging, exact character boxes, advanced paragraph reconstruction, and comprehensive ruby transcription remain deferred. CPU, conservative line passages, basic coordinate-filtered import, and page/line evidence lookup are the initial supported path. Legacy accepted manifests remain compatible but gain revision guarantees only when new tracked batches are prepared deliberately.
