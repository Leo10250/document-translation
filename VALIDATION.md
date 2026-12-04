# Implementation validation — 2026-12-03

## Automated checks

The implementation passes 83 offline regression tests (original baseline: 51; before the post-driver follow-up: 70) using:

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

Generic density/repetition/ink/order warnings did not establish sufficient general benefit. GPU optimization, automatic composition merging, exact character boxes, advanced paragraph reconstruction, and comprehensive ruby transcription remain deferred. Legacy accepted manifests remain compatible and explicitly report source scope as unbound until deliberately upgraded.

## Post-driver live capture follow-up

Fresh Volume VI / Brave trials in the isolated `live-capture-03/` workspace supersede the earlier capture deferral; driver-interrupted attempts were excluded. F11 succeeded on 10/10 first attempts and all ten exits, prompt toolbar activation on 10/10, and four-second-delayed toolbar activation on 6/10 first attempts (all ten eventually). Three further prose F11 cycles passed. Fresh UI position/geometry records and inspected contact sheets support these limited same-reader observations; they do not establish universal reliability or overlay-free entry.

Both host and Pillow source captures contained the automation cursor/halo. Top-edge parking could overlay an exit control; a static fullscreen toast could survive stability checks. Live unsafe-pointer rejection preserved the numbered checkpoint. Clean source PNGs were viewed and matched by the new startup/resume check. The Windows pointer guard checks padded source/label clearance before/after each grab.

Four real pending captures (cover, full composition, mixed portrait/contents, unnumbered divider) were saved without numeric OCR or navigation, explicitly reviewed with neighboring anchors, and accepted idempotently. Numbered 14/15 resumed to 16/17 without changing its original capture. A real saved-divider numeric/pending replay distinguishes inappropriate numeric rejection from the successful pending path; no general review-time saving is claimed. The reader was returned to its original cover position and restored browser mode.

New regressions cover pending loading/focus/save failures, identity/geometry/profile/neighbor changes, overlapping pages, exact prior-frame joins, numeric conflicts and legacy/full-hash resume integrity. An independent authored-source forward test passed the full capture/exception/resume composition, found a same-size numbered-PNG mutation gap, and verified its fix on both new-hash and unchanged/modified legacy inputs. All preserved old numbered rows remain unchanged; legacy verification uses the existing 12-hex pixel fingerprint rather than claiming full byte integrity. The original Volume V EPUB SHA-256 was checked again and is unchanged.

## OCR completeness experiments

The historical 36-page corpus is now development-only. Frozen threshold/pitch sensitivity experiments and independently referenced fresh source are documented in [EXPERIMENT_RESULTS.md](EXPERIMENT_RESULTS.md). The preferred external diagnostic increased historical findings from 3/50 to 5/50 error lines without observed historical false flags, but both recipes flagged none of the nine fresh maps despite real small recognition defects. Fresh body scoring covers 87 columns / 2,777 normalized characters with seven raw edits; it excludes front matter, ruby, headings and detector misses. Fresh severe-deletion recall is unmeasured because no such natural example occurred. Constructed corruptions are reported separately. No generic completeness diagnostic was shipped as a default or acceptance criterion.

## Fresh integrated pilot and Sumatra CLI

An explicitly bounded fresh Volume VI pilot exercises nine logical source pages and ten declared translation/artwork units end to end. Independent image-only reference preparation, separate reference adjudication, source corrections, translation review, complete selected-scope inventory and exact artwork checks pass. Original Japanese transcription and raw source evidence remain in the isolated external pilot. A nine-page cache resume used zero inference; a relocated clone validated, and a copied-source pixel mutation blocked partial export while preserving its prior EPUB.

Native CLI inspection found a tall-inner-art pagination defect that conformance checks missed. A tested single-figure section layout fixes the pilot. The existing optional synthetic-heading suppression now applies to a sole non-cover figure too; captions/navigation remain, and text-containing sections are still rejected. All 83 offline tests pass, including the extended behavioral export regression. The skill scaffold validator and whitespace checks pass.

The final selected pilot EPUB passes bound-source/core validation and EPUBCheck 5.4.0 (0 fatal / 0 errors / 0 warnings). All 13 final Sumatra CLI renders were viewed; eight navigation titles match. GUI contents activation and changed-font/viewport reflow are untested, since the installed CLI exposes neither setting. Unreadable decorative handwriting is preserved as artwork, not invented as text. This is not full-volume completion or independent human reference certification. The production Volume V EPUB hash remains unchanged; the prior protected-file baseline discrepancy is still explicitly unresolved.
