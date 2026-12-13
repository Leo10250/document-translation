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
