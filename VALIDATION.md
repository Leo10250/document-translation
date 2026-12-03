# Implementation validation — 2026-12-03

## Automated checks

The implementation passes 70 offline regression tests (baseline: 51) using:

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

## Real-model and export integration

The authorized external experiment now contains a frozen 36-page/734-line benchmark, real-model candidates, 12 controlled typography layouts, an isolated full-volume source-inventory audit, and a separately built EPUB. Real book data and model weights remain outside this repository. Full results, negative findings, adoption decisions and limitations are recorded in [EXPERIMENT_RESULTS.md](EXPERIMENT_RESULTS.md). Ordinary tests remain offline and use synthetic native output.

Long-column splitting failed its held-out adoption gate: 54 to 68 character errors across 24 pages. It remains opt-in, evidence-reviewed recovery. Source/order persistence, stale-evidence rejection, global inventory reconciliation, atomic grouped reviews, advisory boundaries, optional reader discovery and cover-only rendering have behavioral regression coverage.

The full-volume confirmation copy passed the bound-source audit and built-in EPUB verifier. Its 3,512 accepted blocks retained their exact sequence/content, and all 19 artwork resources matched the original packaged bytes. Official EPUBCheck 5.4.0 reported 0 fatal / 0 errors / 0 warnings. Sumatra CLI renders were inspected at 96 and 144 DPI. No GUI font-size/reflow or interactive contents check is claimed.

An independent four-page authored-book forward test found and resolved text/order/art defects using the revised skill, preserved its reviewed state across a zero-inference cache resume, and produced a source-complete, EPUBCheck-clean Chinese/Japanese test EPUB. Parent verification checked its corrected source against withheld references and reran source/core-EPUB validation. A pixel-change fault in the full-volume copy blocked export without changing accepted batches or the prior EPUB; restoring that copied input returned validation to complete.

The original EPUB hash is unchanged. The protected-file audit has one unresolved initial-baseline discrepancy in a pre-existing evidence PNG; current pixels and unchanged source review/sidecar hashes agree. See the results report; do not describe preservation as a clean 2,877-file hash match.

For the fresh book project, run a representative pilot before scaling up. Include dense prose, dialogue, headings, ruby, horizontal text, mixed artwork/prose, artwork-only pages, and spread compositions. Use manually verified source text as ground truth, and record:

- Character substitutions/deletions/insertions separately from reading-order/layout errors.
- Missing/extra source lines and zero unexplained omissions/duplications during normalization.
- Correct original-image evidence crops and preserved ruby locations.
- Illustration recall, false positives, boundaries, and story placement.
- Model initialization, steady-state batch duration, cache reuse, and targeted inspection effort.

Compare historical Tesseract results if available; do not add it back as a document fallback. Retain representative visual spot-checks and structurally triggered review even when the Japanese reads naturally. Successful OCR processing, source-line accounting, visual verification, and translation coverage remain separate claims.

## Deliberately deferred

The planned comparative live capture trials and pending unnumbered-frame automation remain unvalidated; existing identity/loading/focus/write guards remain enforced. Generic density/repetition/ink/order warnings did not establish sufficient general benefit. GPU optimization, automatic composition merging, exact character boxes, advanced paragraph reconstruction, and comprehensive ruby transcription remain deferred. Legacy accepted manifests remain compatible and explicitly report source scope as unbound until deliberately upgraded.
