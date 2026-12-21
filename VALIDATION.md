# Validation and known limits

Initial integration verification ran on 2026-12-03 with NDLOCR-Lite 2.0.0 on CPU. Real-book inputs, references, model outputs and detailed development records are kept outside this repository.

## Repeatable checks

```text
python -B -m unittest discover -s tests -v
git diff --check
```

The 2026-12-03 run passed 83 regression tests with Pillow installed. Image/capture test modules skip when Pillow is unavailable. Tests use synthetic inputs and require no OCR weights, GPU, network, live reader or book material.

The Workflow E documentation check on 2026-12-06 passed all 91 tests in 10.669 seconds with Pillow 13.0.0 and zero skips. The skill-creator scaffold validator and `git diff --check` also passed.

Coverage includes independent loading checks, pointer clearance, unnumbered identity review, failed saves, numbered resume integrity, bounded OCR batches, partial-output recovery, immutable raw results, cache invalidation, native imports, exact evidence coordinates, source corrections, reading-order replay, artwork recovery, source-inventory reconciliation, stale translation rejection, project relocation, atomic grouped reviews, EPUB content/art/link checks and optional reader discovery.

The fidelity review regressions exercise draft integrity, exact receipt coverage, atomic publication, resume across illustration and blank batches, and reopening stale source references. The CLI test stages an edit, publishes two batches, builds and verifies an EPUB, then checks that a source correction prevents replacing it.

## Integrity implementation verification

The integrity branch was checked on Windows with Python 3.13.5 and Pillow 13.0.0. Each phase ran the full suite and added targeted regression fixtures.

| Phase | Full-suite result | Experiment |
| --- | --- | --- |
| Capture identity and OCR | 111 passed | Changed PNG rejection, native filename collision, trailing stale report row |
| Review evidence and artwork | 113 passed | Moved OCR line and changed spread crop with byte-identical prior asset |
| Fidelity publication | 115 passed | Missing flag, changed target after review, rejected editorial regression |
| Source coverage | 118 passed | Reference alias, swapped skips, two-file preview and relocation |
| OCR recovery | 120 passed | Archived orphaned decision, complete export from a manually transcribed page |
| Reader capture | 125 passed | Simulated document switch, ambiguous versus blank spread, interrupted save and resume |
| EPUB and editorial | 128 passed | Extra visible content, glossary across a block boundary, no Pillow |
| Documentation and performance | 128 passed | Offline OCR, EPUBCheck, Sumatra, and inventory audit benchmark |

The standard-library run reported 43 tests with four optional image modules skipped. The skill frontmatter validator and `git diff --check` also passed.

An authored three-line Japanese page went through official NDLOCR-Lite 2.0.0, strict source preparation, a published fidelity receipt and EPUB export. OCR matched the three expected lines. The first pass took 10.049–12.952 seconds over two local runs and the cached pass took 0.372–0.374 seconds. EPUBCheck 5.4.0 reported zero errors or warnings. The Sumatra render displayed the heading and all three translated paragraphs. Tesseract correctly recognized the authored labels 7, 42 and 108.

On 220 synthetic page maps, 44 batches and 3,512 accepted passages, the corrected inventory audit measured a 2,476.1 ms median without either optimization, 2,089.8 ms with cached membership sets and 501.8 ms with sets and per-audit path reuse. Each variant ran three times in rotated order. All variants agreed on the valid fixture and returned the same findings for the combined source text, coverage, duplicate and order errors. These timings measure only the audit.

A second audit fixture checked 500, 1,750, 3,512 and 7,024 text paragraphs. At 7,024 paragraphs the median was 4,193.6 ms without either optimization and 64.9 ms with both. The variants agreed on omitted, duplicated, reordered and skipped passages. A subsequent edit and a project move were both picked up by fresh audits.

An installed copy of the screenshot example also produced a verified full EPUB from a synthetic native triplet. An independent installed-copy test followed the two-file example, built a preview, relocated the project, and resumed to a complete export. Both EPUBs passed EPUBCheck with zero errors or warnings. Appending a paragraph failed strict validation and a rebuild to the same destination preserved all 16 checked file hashes.

## Final review and live Volume VIII experiment

The final review added three regression tests. The full suite passed **131 tests** in 25.598 seconds. With site packages disabled, 43 tests ran in 13.219 seconds with four optional modules skipped. The skill validator and whitespace checks passed. Synthetic tests cover line IDs missing from an otherwise valid evidence rectangle, overlapping or unprotected logical pages, crops that round to zero pixels, and both transient and persistent Windows directory move failures.

The live test used a purchased Japanese ebook in BookWalker on Brave for Windows. The bundled 2578 × 1398 profile produced 2044 × 1236 frames. A guarded sample confirmed the cover and the test stopped deliberately after the second view. Resuming from that view reached **363/363** with 188 distinct saved frames. A completed resume verified the frame hashes and geometry, stayed at the terminal counter and left the index byte-identical. Contact sheets showed 13 single views and 175 two-page views. No repeated nonblank spread alerts fired. The final single-pass conversion produced a byte-identical 363-page logical index.

NDLOCR-Lite 2.0.0 ran on CPU in batches of up to 32. The initial pass processed 361 pages. Windows denied two staged raw directory moves. Retrying just those pages brought processing to **363/363** and preserved the previous 1,444 raw files and 726 source and evidence files byte-for-byte. A separate replay of all 363 raw directories with the bounded retry encountered one Windows denial, recovered automatically and matched every original file hash.

A full OCR cache replay completed in 22.26 seconds without inference. All 1,452 raw files and 730 source and evidence files matched their pre-replay hashes.

The screen ran after the two-page review below. Across 7,785 detected lines it flagged 202 lines for review and reported 35 additional findings, spanning 81 distinct pages in total. It produced 54 split comparisons. Cached screening reproduced the same findings on all pages. These counts describe the review queue. They do not measure recognition accuracy or prove that all printed content was detected.

The translation and export experiment covered **pages 10–11**. Reading the original spread exposed two OCR character substitutions, question mark normalization and a running header. The corrected ledger contained 42 references across 32 translated groups and one reasoned skip for the title represented by the section heading. An unreviewed preview was rejected. After screenshot review, the Simplified Chinese excerpt passed validation and EPUBCheck with zero errors or warnings. All three Sumatra pages were visually inspected. Binding that excerpt to the whole volume exposed 7,742 uncovered passages and 14 unresolved artwork candidates. Full export was rejected and the existing EPUB retained its original hash.

Only aggregate observations are published. The full-volume run covers capture, OCR and screening. Translation fidelity was checked only for the excerpt. Live results are specific to this edition, layout and session.

## Volume VIII OCR review improvements

The comparison used local `main` at `e98478a` and the conservative policy on `ocr-review-efficiency`. Both arms screened all 363 logical pages with the same original pixels and native OCR. The conservative arm first applied visually verified running-title decisions to copies of the maps. The wider jacket OCR is a separate recovery test. Three warm runs and three cache-only runs followed a cold screening run per arm, using the same CPU and NDLOCR-Lite 2.0.0 installation.

| Volume VIII | Local main | Conservative review |
|---|---:|---:|
| Findings | 237 | 190 |
| Flagged pages | 81 | 51 |
| Known original erroneous lines flagged or accounted for by verified exclusion | 46/46 | 46/46 |
| Additional known below-threshold errors surfaced | 0/5 | 5/5 |
| Cold screen | 31.05 s | 36.59 s |
| Median warm screen | 0.76 s | 0.83 s |
| Median cache-only check | 0.73 s | 0.85 s |
| Evidence preparation | 10.26 s for 237 item views | 3.37 s for 54 grouped views |

The conservative arm used 66 split results, compared with 52 computed by the fresh main run. The archived cache had 54 results because it retained two comparisons for previously reviewed lines. Timings include screen cache population and verification. Header preview and application took a separate 1.44 s and 2.24 s of machine time. Single cold measurements are sensitive to model and filesystem startup. Warm and cache-only output reproduced the findings.

1. **Capture.** Preflight found the jacket as the only lateral warning across 188 frames. Its two outside columns were each 86.812% below the grayscale cutoff. Eleven recognized lines were within five pixels of a physical edge. The 2044 × 1236 original exactly matched the center of the 2560 × 1236 recapture. Reprocessing the wider original under the same page ID recovered the cut biography and design material and produced a new raw OCR identity. The advisory rule detected all nine injected lateral cuts across three prose pages. Full-bleed artwork on the wider capture still produced a warning.
2. **Running titles.** The preview found all 35 strips. Thirty-four new exclusions and one reused decision resolved 29 structural findings and 11 title-only fallbacks. Five titles had been included without warnings. Seven header numeral errors were accounted for by exclusion. Four other full-page checks stayed open with fewer applicable limits.
3. **Repetition.** The 75-case panel produced 15 review alerts, including all seven known errors. Sixteen of the original alerts were deferred. Nine previously quiet cases came into review. Four matching columns stayed in the queue because they fell below the 20:1 guard. The scored ledger accounted for all 237 original rows and kept the 11 known omissions, 21 meaningful layout checks and three invalid blocks visible pending review.
4. **Short columns.** The 108-case rerun compared whole, split, and padded readings. All 12 production suggestions matched the existing visual reference after normalization, reducing 153 edits to zero in that subset. The 53 additional controls still showed 23 edits with padding versus five in the original OCR, including an 18-edit regression on one line. The suggestion leaves the original text and alert intact until an explicit image-backed decision.
5. **Grouped review.** Flattening the 54 tasks reproduced all 190 findings exactly. The tasks comprise 27 full-page views and 27 column views, plus the separate title verification and capture warning. Preparing those views took 3.37 s versus 11.02 s for 190 separate crops on the same findings. On pages 8 and 77, 38 and 21 explicit decisions produced identical source-map results to individual review. Page 8 resumed after a simulated interruption following the first 32 decisions.

These measurements show 19.8% fewer findings and 37.0% fewer flagged pages, plus less evidence preparation in the grouped workflow. They measure software runtime and review workload proxies. The 15% target for total manual review time still needs a timed independent trial. The Volume VIII labels were already known during development, and unflagged text lacks exhaustive ground truth. The conservative screen remains opt-in until review on unseen material. The [implementation plan](OCR_REVIEW_PLAN.md) describes the held-out protocol. The reproducible drivers under `experiments/` take local inputs and write private results. Tracked tests use synthetic images and recognizer doubles.

The test suite passed on both branches, with 108 tests on local main and 140 on the feature branch. The final review added two regression cases. A saved title selection now binds to the source revision and matching patch, and selecting conservative screening for source maps requires a cache. The scorer checks actual image-backed exclusions before attributing cleared findings to running titles. The rebuilt Volume VIII excerpt passed EPUBCheck with zero errors and warnings. The attempted incomplete full-volume export failed and the verified excerpt remained readable.

## Integration evidence

| Area | Observed result |
| --- | --- |
| Capture setup | In one reader/session, verified F11 and prompt toolbar activation each succeeded on 10/10 first attempts; delayed toolbar activation succeeded on 6/10. Unsafe-pointer and changed-setup checks stopped capture before saving/advancing. Four distinct unnumbered layouts passed explicit identity review without numeric OCR. |
| Review persistence and integrity | Text/order reviews survived normalization and relocation. A fresh nine-page cache resume used zero inference and preserved reviewed work. Changing a copied source pixel blocked partial export without replacing its existing EPUB; restoring the copy restored validation. New numbered captures bind full PNG hashes; legacy generated captures use their narrower filename pixel fingerprint. |
| Source-wide accounting | The bound-source audit validated an isolated full-volume copy while preserving 3,512 accepted blocks and all 19 artwork resources. Synthetic omissions, duplicates, changed source text/order and mutated artwork were rejected. |
| Independent workflow check | An independent agent completed an authored four-page source workflow, recovered a lost negation, repaired order/artwork defects, and produced a validated EPUB matching the withheld corrected-source reference. |
| Fresh real-source pilot | Nine selected logical pages exercised capture, OCR, source review, translation and export. All ten declared units and four artwork resources passed validation. All 87 reviewed body columns matched an independently prepared and separately adjudicated reference after documented normalization. Translation review led to three minor fidelity corrections. |
| Native EPUB preview | SumatraPDF 3.7.0.25783 CLI metadata/TOC/render checks succeeded. Visual inspection found a tall-illustration fragment despite clean conformance checks; separating its figure-only section resolved it. All 13 final pilot pages were viewed, and eight navigation titles matched. EPUBCheck 5.4.0 reported 0 fatal errors, errors or warnings. |

## OCR decisions

The default remains official NDLOCR-Lite v2 inference. Long-column splitting is an explicitly invoked recovery candidate with separate provenance and image-backed acceptance. On 24 previously held-out pages / 510 lines, splitting increased character errors from 54 to 68 despite improving selected development failures. It is not a general accuracy upgrade.

Earlier density/repetition/ink experiments used all 36 historical pages as development data. The preferred candidate found 5/50 historical error lines versus 3/50 before tuning. Neither frozen recipe flagged the fresh sample's small real transcription defects. Fresh raw body scoring found seven character edits across 2,777 normalized reference characters, including five glyph or dash conventions. This denominator excludes headings, ruby, front matter and detector misses. No substantial natural deletion occurred in that fresh body sample, so prospective severe-omission recall remains unmeasured.

Native confidence is detector confidence, not a transcription-quality score. The installed standalone v2 CLI does not reliably supply formatting predictions; normalization retains physical lines and uses explicit reviews rather than guessing paragraphs.

## Source screening replay, 2026-12-06

On 327 archived logical prose pages, the implemented screen reproduced the exact 37-column queue across 35 pages after 44 same-engine split retries. It included all 20 documented clause-loss columns. Ordinary structural warnings found none of those 20. Four additional pages had too few pitch samples and required an explicit layout fallback. The replay exposed the archived included lines before suppressing alerts with their existing visual decisions. A separate pass over the original reviewed maps reused all 20 known-case decisions. It kept 17 previously unconfirmed column alerts open.

The local CPU replay took 26.11 seconds from an empty cache, including capture checks, recognition, and cache writes. Repeat screening took 1.92 seconds, and the cache-only clear check took 0.63 seconds. Both reused all 327 machine records without initializing a recognizer or retrying a crop. All 91 repository tests passed.

These results measure detection of known clause losses and the size of a retrospective review queue. Whole-book character accuracy and natural missing-column recall remain unmeasured. The screen missed the omitted `XX` identifier. In the separate quantity example, the original OCR correctly read `一つ`, and historical review changed it to `二つ`. The print is the reference for adjudicating such discrepancies.

In a five-page forward pilot, screen-guided transcription review initially took about 167 seconds versus 262 seconds for exhaustive review. It missed one character substitution and four dash differences. Recovery to match all 93 reference passages took at least 333 seconds and eight image reads, versus six reads for exhaustive review. The pilot included no naturally occurring severe clause deletion.

## Integrated translation trials, 2026-12-06

In one five-page comparison, reading original pages and ordered OCR together while drafting Chinese took 144.3 seconds, five image reads and 158,753 recorded tokens including cached input. The independent assessment identified no material issue in that output. Exhaustive OCR review followed by text translation took 466.0 seconds, six reads and 1,244,258 tokens. Screen-guided review with spot-checks followed by text translation took 312.4 seconds, five reads and 896,301 tokens. Those two outputs were jointly preferred. Replaying the integrated corrections through the source maps reproduced the 93 reference passages in 1.07 seconds.

A 22-page chapter using cached OCR was accepted in five batches of 5/5/4/4/4 pages. The translator opened each original once across two sessions and accepted 455 known references in order, with one illustration at its narrative anchor. Active translator time to saved output was 7 min 29 s, with 807,552 recorded translator tokens including cached input. Preparation to chapter-data validation took 48 min 47 s, including a 38 min 58 s usage pause. Capture, first-time OCR and EPUB rendering were outside those measurements. Independent review covered 13 pages and all four joins, with 19 additional image opens and 1,264,114 evaluation tokens. It identified one material error in the translation of a correctly recognized time expression and no material join, speaker or terminology error.

Use screening as guidance during the integrated reading. It caught consequential omissions in the long trial, and reading the originals also recovered unflagged errors. The short comparison measured processing savings on that chapter. The long trial demonstrated batching and recovery without a matched control or a comparison of reasoning efforts.

## Workflow E smoke test, 2026-12-06

The four-page authored fixture used imported native triplets. Advisory screening took about 0.25 seconds and reported four layout notices with no column retries. The translator opened four originals once each, recovered the missing negation and corrected reading order. Ordinary ledger preparation passed for the horizontal page while strict screening still required full-page clearance. A staged batch was recovered and published once, then the next batch resumed at the deferred line on the same page.

The accepted Japanese matched all three withheld passages from page 2, and the EPUB preserved the negation in Chinese. Two batches covered four known source passages once, in order. The EPUB contained one chapter heading and navigation entry, with two illustrations at their anchors. Both reflowed pages were rendered and visually checked in SumatraPDF. Existing regressions separately confirmed the unresolved-structure gate and later source corrections blocking stale pending work and partial exports.

## Scope and remaining limits

Source-inventory validation accounts for known OCR/manual passages and accepted artwork. Confirm detection coverage, terminal scope and translation fidelity from the printed source. Use representative quality pilots when evaluating a workflow or calibrating a layout.

The evidence covers limited typography and readers and uses agent-prepared references. The fresh real-source pilot used a selected excerpt and preserved unreadable decorative handwriting as artwork.

CLI TOC output and packaged-link checks do not establish interactive link activation. The installed CLI exposes DPI but no font-size/viewport control; interactive contents activation and font-size reflow were not tested. Missing/unsupported CLI support leaves the exporter usable and must be reported as an unavailable native preview.

GPU optimization, automatic composition merging, character-level boxes, advanced paragraph reconstruction and comprehensive ruby transcription are not implemented. Legacy unbound manifests retain their explicitly narrower guarantees. Detailed failed experiments and project-specific preservation findings are retained in the external development archive and Git history.
