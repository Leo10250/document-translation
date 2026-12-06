# Validation and known limits

Verified on 2026-12-03 with NDLOCR-Lite 2.0.0 on CPU. Real-book inputs, references, model outputs and detailed development records remain outside this repository; they are not required to install the skill.

## Repeatable checks

```text
python -B -m unittest discover -s tests -v
git diff --check
```

All 83 regression tests pass with Pillow installed. Image/capture test modules skip when Pillow is unavailable, so check the skip count. Tests use synthetic inputs and require no OCR weights, GPU, network, live reader or book material. The skill-creator scaffold validator also passes.

Coverage includes independent loading checks, pointer clearance, unnumbered identity review, failed saves, numbered resume integrity, bounded OCR batches, partial-output recovery, immutable raw results, cache invalidation, native imports, exact evidence coordinates, source corrections, reading-order replay, artwork recovery, source-inventory reconciliation, stale translation rejection, project relocation, atomic grouped reviews, EPUB content/art/link checks and optional reader discovery.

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

On 327 archived logical prose pages, the implemented screen reproduced the exact 37-column queue across 35 pages after 44 same-engine split retries. It included all 20 documented clause-loss columns. Four additional pages had too few pitch samples and required an explicit layout fallback. The replay exposed the archived included lines before suppressing alerts with their existing visual decisions. A separate pass over the original reviewed maps reused all 20 known-case decisions. It kept 17 previously unconfirmed column alerts open.

The local CPU replay took 26.11 seconds from an empty cache, including capture checks, recognition, and cache writes. Repeat screening took 1.92 seconds, and the cache-only clear check took 0.63 seconds. Both reused all 327 machine records without initializing a recognizer or retrying a crop. All 91 repository tests passed.

These results measure detection of known clause losses and the size of a retrospective review queue. They leave whole-book character accuracy, natural missing-column recall, forward review effort, and token savings unmeasured. The archived screen missed the omitted `XX` identifier and a one-to-two quantity substitution. Retain independent spot-checks before relying on the screen for a different layout or fidelity requirement.

## Scope and remaining limits

Source-inventory validation accounts for known OCR/manual passages and accepted artwork. It does not prove that every printed character was detected, that a declared terminal scope is correct, or that the translation is faithful. Preserve source-image review and representative quality pilots.

The evidence covers limited typography/readers and agent-prepared references, not independent human certification or a measured review-time saving. The fresh real-source pilot is a selected excerpt, not a full-volume translation; unreadable decorative handwriting was preserved as artwork without invented transcription.

CLI TOC output and packaged-link checks do not establish interactive link activation. The installed CLI exposes DPI but no font-size/viewport control; interactive contents activation and font-size reflow were not tested. Missing/unsupported CLI support leaves the exporter usable and must be reported as an unavailable native preview.

GPU optimization, automatic composition merging, character-level boxes, advanced paragraph reconstruction and comprehensive ruby transcription are not implemented. Legacy unbound manifests retain their explicitly narrower guarantees. Detailed failed experiments and project-specific preservation findings are retained in the external development archive and Git history.
