# Experiment decisions — 2026-12-03

This implements the evidence gates in [IMPROVEMENT_PLAN.md](IMPROVEMENT_PLAN.md). Reusable code and synthetic tests live here; all real-book references, model outputs, source copies, previews, and reports remain in the isolated external experiment workspace `C:/Users/Leo/Documents/Translations/Skill Experiments/document-translation-20261203-01`.

## Recognition experiment (E1)

The corpus was frozen by page before inference: 12 development pages and 24 held-out pages, covering prose, dialogue, mixed headings/art, and front/back matter. All 734 included detected-line references were checked against original-resolution images before candidate inference. Thirteen additional reference corrections were recorded only in the experiment; the completed book was not retranscribed. Five visibly missed label/name regions were separately annotated for detector coverage and are not smuggled into the recognized-line CER denominator.

References were checked by one implementing agent, not an independent human panel. Some punctuation/spacing codepoints are transcription conventions. This is one publication's typography, not a general Japanese OCR benchmark. The later independent miniature-book test assesses workflow behavior, not these references.

The locked candidate used the installed NDLOCR-Lite 2.0.0 100-character recognizer, CPU, original-pixel crops, vertical height at least 700 pixels and aspect ratio at least 20. It split near the middle, within an 8% window, at the row with least ink below grayscale 180; segment text was concatenated without overlap reconciliation. Full-column repeats and native baseline text were retained. All noneligible lines stayed at baseline. The recipe, reference/corpus hashes, model/code hashes, exact coordinates, outputs and per-line edits are retained externally.

| Sample | Pages / lines / reference characters | Native errors | Split-candidate errors | Result |
| --- | --- | --- | --- | --- |
| Development, including known difficult cases | 12 / 224 / 6,809 | 87 | 11 | Large selected-case improvement; six regressed lines, including a name at a split boundary |
| Held-out, stratified | 24 / 510 / 13,970 | 54 (0.387% CER) | 68 (0.487% CER) | 25.9% more errors; fails adoption gate |

Held-out paired page bootstrap, 10,000 samples with seed 20261203: the 95% interval for **error reduction** was −26 to −3 errors; for CER reduction, −0.185 to −0.020 percentage points. Seventeen held-out lines regressed. Neither variant produced an empty recognized line; this does not establish detector completeness. Secondary scoring (NFKC, whitespace removal, em-dash/horizontal-bar folding) also worsened, 56 to 66 errors. Native cascade output and a forced full-100 repeat are distinguished; four held-out full repeats differed from native output, so those are not described as identical-configuration nondeterminism.

Twelve authored layout controls used MS Gothic and Yu Gothic, sizes 16/24/32, horizontal/vertical text, nearby ruby and a decorative border. Direct-recognizer errors fell from 41 to 15, but these constructed layouts do not overturn the real held-out failure. Development and held-out inference took approximately 37.3 and 68.8 seconds respectively, with approximately 2.7–2.8 seconds model initialization each. No human review-time saving was measured.

**Decision:** reject splitting as the default. Retain a bounded opt-in `recognition_candidate.py` for already suspicious long columns. A real-model helper check reproduced the known recovery case. Candidates have separate provenance, original-pixel segments, source/raw/recipe/runtime fingerprints, corruption checks and immutable caching. They cannot accept themselves or overwrite native triplets/source maps. Every adopted wording change still requires original-image review through the existing correction command. No overlap variant was tuned against the held-out set.

## Diagnostics (E2)

Installed upstream confidence semantics were verified: line `CONF` is detector confidence. Normalized maps now label that fact and leave recognition confidence unknown; native evidence is untouched.

Exploratory density and repeated-16-character-span rules flagged three of four development lines with at least five normalized character errors, with no false alarms among those three flags. They flagged none of the held-out pages, missing its one substantial-error line. This was post-hoc exploratory analysis, not a clean confirmatory E2 trial. Ordinary intentional repetition and uncovered text among artwork remain unvalidated negative-control problems. General uncovered-ink and scene-order heuristics were not established sufficiently to ship.

**Decision:** adopt truthful confidence labeling; defer generic geometry/repetition/ink/order warnings. Preserve targeted image review and representative pilots. Fewer warnings would not prove improved OCR.

## Capture setup and unnumbered identity (E3/E4)

The original Volume V reader was no longer open. One F11 setup observation used the available same-service Volume VI cover without importing its content into the project. Browser chrome disappeared, but a temporary fullscreen notice appeared over content; after settling the notice disappeared while a visible pointer remained. Browser fullscreen is not proof of the reader's separate fullscreen mode. The original fading-toolbar race was not reproduced in a controlled comparison. A screenshot-free native UI observation also lacked coordinate geometry; refreshing screenshot-backed state resolved that host interaction issue. The browser/session changed during the check, so no further input was sent to an unrelated active tab.

The planned ten-trial-per-approach comparison, original-reader pointer-mechanism matrix and real unnumbered-transition confirmation were **not completed**. No speed/reliability improvement rate is claimed. No global cursor hiding, guessed fullscreen shortcut, relaxed label guard, automatic unnumbered classification or pending-frame automation was introduced.

Current capture safeguards were exercised with synthetic loading panels in either/both slots, delays/wrong labels, stalled turns, failed index/image writes, focus errors, blank-side verification, and identical unnumbered/blank ambiguity. Failures preserved the accepted checkpoint and did not silently advance. Pillow pixel access was updated compatibly for its announced deprecation.

**Decision:** adopt narrow setup guidance: verify the keyboard mode/geometry, park the pointer through supported host controls, inspect saved pilot pixels, wait out overlays, distinguish pilot/bulk/exception review, and use manually verified logical identities/neighbor anchors for unnumbered pages. Defer new capture automation until the live comparison gate can actually be completed.

## Durable reading order (E5)

New failing regressions demonstrated the missing supported order-review path. Evidence-bound full permutations now replay before neighbor-sensitive revisions and survive save/reload, cache normalization and relocation alongside text corrections. Changed pixels, raw identity/text/boxes, removed IDs, invalid/duplicate permutations, and unavailable/changed evidence cause rejection or a blocking review issue. Native raw bytes remain unchanged. Existing bespoke order metadata is not silently upgraded.

**Decision:** adopt `inspect_source.py order`, `order_review` replay, evidence validation and normalization version 2.

## Source-wide coverage (E6)

New failing regressions demonstrated that complete declared translation units could conceal an omitted page/passage. Explicit source inventory bindings now reconcile current indexed maps, all known passages, complete manual supplements, actual rendered/skip references, declarations and accepted art. Missing scope is distinguished from source-integrity failures, so legitimate partial exports remain possible while duplicates, forged declarations, wrong source text/order, pixel mismatch and artwork mismatch block even partial export. Unbound legacy manifests explicitly report their narrower guarantee.

The isolated full-volume copy passed this audit with no scope/revision issues. All 3,512 accepted blocks remained identical in reading order, including text, references, scene breaks and figure markers; all 19 packaged artwork resources were byte-identical. Splitting the sole cover marker into its own explicit unit increased the copied inventory from 37 to 38 units without changing accepted content. Final integrity review also exposed shared-path artwork mutation: new extraction now saves an artwork content hash, and a regression verifies that changing that same accepted asset blocks export. Older maps lacking that hash keep their documented compatibility limitation until extraction is deliberately rebuilt.

**Decision:** adopt the opt-in compatible manifest binding; require it in instructions for new source-backed projects. It proves accounting for known source, not detector completeness, translation quality or independently verified terminal scope.

## Boundaries and review batching (E7/E8)

Nested quotation and continuation cases now produce advisory boundary diagnostics with the selected tail and exact next anchor; an end-of-file anchor explicitly requires the next file. Single-newline consecutive dialogue is warned about, while ordinary soft wraps, addresses and poetry keep the previous paragraph semantics. There is no automatic paragraph reconstruction.

Explicit homogeneous decisions for up to 32 actually viewed lines can be validated and saved atomically. A two-line test used one save rather than two and retained per-line evidence; an invalid final decision prevented the entire save. No subjective review-time or accuracy gain is claimed.

**Decision:** adopt these bounded ergonomics and derive status from current manifest/source/export validation rather than adding another stage-state file.

## Export and native preview (E8)

A cover-only section may explicitly omit its synthetic heading, with its navigation title retained. Suppressing a text-bearing/source heading is rejected. The confirmation EPUB placed the cover first, retained translated cover credits/front matter, and preserved all source text/art. Installed SumatraPDF 3.7.0.25783 CLI capabilities were probed before info/TOC/render use. Seven pages at 96 DPI and two at 144 DPI were visually inspected, including cover, spread, dialogue, scene break, afterword and terminal logo/text. Changing DPI is **not** a font-size/reflow test; interactive GUI contents/font controls were not tested.

Official EPUBCheck 5.4.0 reported zero fatal errors, errors or warnings. The optional reader remains separate from normal export, and missing/older CLI support is reported without making it an exporter dependency.

**Decision:** adopt optional capability-probed previews and the explicit cover-only treatment.

## Independent forward test and final fault injection

An independent evaluator received only the revised skill, a realistic complete-book request, and four authored captures with matching native triplets. It received no expected repairs or prior conclusions. Normal pilot/evidence review found a lost negation, reversed reading order and incomplete artwork edges; supported reviews fixed them. It accounted for an undetected folio with a reasoned manual supplement/skip, verified the terminal blank, translated four prose passages and produced a Chinese EPUB with a separately validated Japanese appendix. Parent verification confirmed that its repaired source exactly matched the withheld reference and independently reran the complete bound-source/core-EPUB checks.

All four pages then reused cached native evidence with zero inference. Raw files, accepted batches and all source-map fields remained unchanged. The final miniature EPUB passed content/artwork/link checks, EPUBCheck and inspection of all four native-reader renders. Its project-local appendix exporter encountered a Windows console-encoding error after saving a valid EPUB; the evaluator fixed console serialization and verified the same durable artifact. This supports the skill's workflow, not a general OCR accuracy claim. The test report retains unsuccessful commands and limits.

A separate pixel-change injection in the full-volume **copy** produced 42 affected source-reference issues, blocked partial export, and preserved all accepted batches and the already-built EPUB. Restoring the copied capture returned the bound project to complete validation. No production capture was altered for this test.

## Preservation discrepancy and remaining limits

The original production EPUB still hashes to `c07ebd8fd07bc3c3d244baa7f81e83a2940039c4c54e055bd42626ac8e01a2fa`. Of 2,877 protection-baseline entries, 2,876 match. One pre-existing cover evidence PNG's current bytes disagree with the initial baseline entry. Its current hash agrees with its unchanged pre-existing source-map reviews and evidence sidecar, its modification time predates baseline creation, and its decoded pixels exactly match the source crop. The cause of the baseline-entry disagreement is unresolved; no original file was repaired, replaced or rewritten to hide it. The external confirmation report retains both hashes. This is not reported as a clean all-files hash audit.

Live capture comparison, generalized omission diagnostics, additional real typography families, independent human OCR-reference verification, and GUI font/reflow testing remain open. They are separated from the shipped correctness fixes rather than being presented as completed experiments.
