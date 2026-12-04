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

The initial live check was incomplete. At the user's request it was redone after a graphics-driver installation, using the already authorized BOOKWALKER Volume VI reader in Brave. Interrupted earlier attempts are excluded. Fresh screenshots, public-position observations, native PNGs, reviewed indexes, contact sheets, commands and `results.json` live under the external experiment's `live-capture-03/`; no Volume V production artifacts were rewritten.

### Fullscreen comparison

Ten trials per approach allowed at most two attempts. Each action was checked against fresh UI state, viewport dimensions and the unchanged cover position (1/351). All 44 entry/exit/attempt frames were also inspected in contact sheets. Entry success means the intended fullscreen mode was reached; many entry screenshots still contain its temporary notice and are **not** clean capture samples.

| Approach | First-attempt entries | Eventual entries | Observation |
| --- | --- | --- | --- |
| Verified F11 browser shortcut | 10/10 | 10/10 | All ten exits also succeeded; three additional prose entry/exit confirmations succeeded |
| Reveal toolbar, refresh state, activate promptly (300 ms reveal delay) | 10/10 | 10/10 | Viable fallback when the reader needs its own fullscreen mode |
| Reveal toolbar, delay 4 seconds, then activate | 6/10 | 10/10 | Trials 2, 4, 7 and 9 required a prompt reveal/click retry |

This reproduced a useful fading-control failure mode. It is a sequential, nonrandomized same-book/session comparison, with browser-maximized and restored starting geometries among the trials; it is not a population reliability or speed estimate. F11 browser fullscreen and HTML reader fullscreen are distinct modes. Native source PNGs were 2560×1440; host screenshots were 2048×1152 in fullscreen. A keyboard-first default is justified here after a setup pilot, with prompt toolbar activation retained as fallback.

The foreground title and accessibility's reported address-bar focus did not establish where page keys would go. Supported F6 focus navigation followed by an actual adjacent turn/return established content focus. Public page counters could update while source pixels still showed a transient blank. Neither counter changes nor focus metadata replace source checks.

### Pointer and static-overlay controls

Both Sky's host screenshot and the existing Pillow/WindowsReader PNG captured the automation pointer and blue halo. Cover-on-art, prose-on-text, top-edge and parked-margin controls were saved. Moving to the top edge summoned an exit control over prose. A parked pointer alone also did not remove a lingering fullscreen toast, which persisted beyond 3.5 seconds and could pass identical-frame checks. Those failed samples are retained as controls, not labeled clean. Clean original-resolution cover, composition, mixed, divider and prose samples were subsequently viewed.

An on-art versus parked cover comparison changed a bounded 155×153-pixel area within the protected source crop. Live pointer clearance rejection left the numbered index byte-identical and sent no turn. The implemented Windows guard checks pointer position before/after each grab, with configurable physical-pixel padding (96 by default). It covers the demonstrated cursor/halo issue, not arbitrary overlays or movement entirely between samples. Startup/resume comparison against an actually viewed clean PNG rejects changed source/label pixels before save/advance, including a stable toast; unused outer margins may vary. Later overlays still require operational vigilance and exception inspection.

### Pending identity and resume

The implemented nonadvancing `capture_exceptions.py stage/accept` path was exercised live on four distinct cases: cover 1/351, complete two-chair composition 3/351, portrait/contents mixed page 4/351, and unnumbered divider 13/351. Every complete PNG was retained. Explicit logical identity, kind, printed-label null, original-resolution crop and neighboring source/position anchors were reviewed; missing labels did not infer artwork or blank pages. The cover used its documented scope-start endpoint. Reacceptance was byte-idempotent. Stage performed no numeric OCR or navigation, and acceptance remained an offline explicit review.

Saved-frame replay of the same real divider with actual digit-only Tesseract rejected the numbered expectation (one probe returned null; a deliberately shortened one-second timeout). Pending stable-frame acquisition succeeded without numeric probes. This shows removal of the inappropriate numeric prerequisite, not a measured total review-time saving or a naturally occurring wrong-number OCR incident. Live numbered capture accepted 14/15, survived a deliberate unsafe-pointer failure, then resumed after the divider and appended 16/17 while preserving the original first-spread fingerprint. The resulting next numbered page is 18. The reader was restored to cover 1/351 and its initial restored browser geometry.

Synthetic failures cover loading panels independently in either/both slots, wrong labels, stalled/identical blank frames, missing/conflicting identity reviews, overlapping logical crops, changed profile/geometry/source/neighbor evidence, focus loss, failed image/record/index writes, and incorrect resume joins. Failures do not commit acceptance or navigate. Exception indexes remain separate from the numbered contract; complete-document source order/scope still requires explicit composition and inventory review.

An independent authored-source walkthrough completed numbered capture → mixed pending acceptance → numbered resume → ordered source composition, with immutable prior captures and idempotent review. It additionally found that the older numbered resume path accepted a same-size mutated PNG. The fix now binds full PNG hashes for new rows and validates older generated captures against their existing filename pixel fingerprint without rewriting legacy rows. The evaluator independently confirmed that both new and legacy mutations fail before capture/navigation and that unchanged new/legacy resumes succeed. Legacy 12-hex pixel fingerprints offer a narrower guarantee than full file hashes.

**Decision:** ship keyboard-first verified setup, pointer clearance, reviewed startup pixel matching, the explicit pending-identity path and numbered resume integrity checks. These live gates are complete for the tested reader; automatic page classification, universal shortcut claims and review-time/whole-volume acquisition claims are not made.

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

Generalized omission diagnostics, additional real typography families, independent human OCR-reference verification, and GUI font/reflow testing remain open. The post-driver live capture follow-up above supersedes the earlier capture deferral; it does not claim cross-reader generalization.

## OCR completeness follow-up

The requested additional experiments and fresh real-source pilot are retained in the external experiment workspace's `completeness-pilot-01/`. All 36 historical pages are **development data** for this follow-up, including the former held-out pages. Two diagnostic recipes were frozen before inspecting fresh pilot results. Neither modifies OCR, accepts pages, or corrects text.

The bounded sensitivity comparison varied sparse-column density thresholds (0.70, 0.80, 0.90) and compared fixed box width with page-relative median character pitch. Fixed-width 0.90 was the preferred candidate: historical error-line findings increased from 3/50 to 5/50, with zero observed flags among 684 error-free reference lines. Four-character omission controls improved from 0/58 to 33/58; the page-relative alternative found 22/58. All three historical lines with at least five deleted characters were found. These development results do not establish prospective recall or general absence of false alarms.

Separate authored historical controls found half-column deletions 58/58, repeated spans 58/58, overlapping duplicate lines 58/58, and removed detector lines 56/58. Insufficient remaining body samples caused the latter two misses. A text line incorrectly masked as artwork was missed; valid within-line authorial repetition caused a false warning. These are important limits of geometry and exact-repeat heuristics.

The fresh sample was captured anew from the authorized Volume VI reader, with a blind image-only reference prepared independently. The original reference remains frozen; one omitted final character in that reference was independently reread and recorded in a separate adjudication and amended reference. No original reference was silently rewritten. Frozen baseline source maps were compared against 87 physical body columns / 2,777 normalized reference characters: seven character edits across six columns (0.252% CER). These include three glyph-form variants and two dash-codepoint edits, plus substantive recognition errors. Headings, ruby, front matter and missed logo/title regions are outside that denominator. There were no natural five-character-deletion examples in the fresh body sample.

Both frozen recipes produced **zero flags across nine fresh logical pages**, missing the small real transcription defects. Fresh authored corruptions on eight image-backed columns gave 6/8 four-character omissions and 8/8 each for half omissions, repeated spans, overlapping duplicates and removed detector lines. These 40 constructed cases remain separate from natural-error recall. Neither CER nor an empty flag list establishes detector completeness.

**Decision:** retain the frozen diagnostic prototypes and reproducible recipes externally as research artifacts; do not add a generic completeness claim or default warning system to the skill. The improved candidate is a possible manual review queue for eligible long body columns, with only 10% historical overall error-line recall and unmeasured fresh severe-omission recall. Actual source review remains necessary. No model weights, recognizer configuration or default splitting behavior changed. The earlier held-out splitting rejection remains valid.

## Fresh integrated pilot

The fresh project covers nine explicitly selected logical pages from Volume VI: reader positions 1–4 and 13, plus printed pages 14–17. It is a complete **selected pilot**, not the full volume. It includes a cover, inner art, full wide composition, mixed portrait/contents page, unnumbered divider and four prose pages. Captures, raw native OCR, glossary, source reviews, translations and Japanese transcript were all created within this new run; previous production artifacts were not imported. All seven complete source PNGs and nine immutable raw OCR triplets remain available.

The current workflow exercised keyboard fullscreen/focus setup, pointer parking, explicitly reviewed unnumbered identity, numbered capture, interruption/resume, clean-frame matching, original-pixel evidence, order correction, artwork extraction, manual recovery of a missed display title, source-line dispositions, translation coverage and bound-source EPUB export. After interruption, the old clean sample rejected a two-pixel bottom-strip difference; a newly viewed setup sample was used rather than bypassing the check. This also exposed a limitation: host UI images and native capture frames can differ in timing/pointer appearance; the actual persisted PNG is the source evidence.

Independent source and translation reviews found corrections that structural checks alone cannot establish. The 87 reviewed prose columns now match the independently adjudicated reference after documented NFKC/whitespace/dash folding. Front-matter title/name errors and noisy art detections were resolved against original pixels. One decorative notebook handwriting area remains unreadable and untranscribed, retained intact in the illustration. A separate translation review prompted three minor edits to avoid added chronology, construction agency and an unsupported lifetime inference; all were applied with source references unchanged.

All ten declared source units pass current source-inventory and EPUB checks, with four exact artwork resources. A nine-page cache resume required zero inference and preserved raw evidence, accepted text, reviews, order and figures. A relocated clone validated. Changing a source pixel in that clone blocked partial export and preserved its prior EPUB; restoring the copied source returned complete validation. Production source pixels were not used for fault injection.

### Sumatra CLI layout correction

At the user's request, final reader work used the installed Sumatra console tool. All 14 initial pages were visually inspected; despite a clean EPUBCheck result, the reader painted a small fragment of the tall inner illustration below its synthetic heading, then repeated the full image on the next page. Legacy break rules, block display, vertical alignment and several max-height changes did not fix it. One nominal width test was invalid because a later `width:auto` declaration overrode it; it is retained and not credited as evidence. Effective fixed sizing could fit the art but was not selected as a general cross-viewport solution.

Separating the inner illustration from its metadata and omitting only its synthetic heading produced a clean full image without scaling down all artwork. The existing `show_heading:false` contract now permits any section containing solely one figure, rather than solely the cover. Navigation and captions remain present, defaults remain unchanged, and text-containing sections still cannot suppress their heading. The offline behavioral regression exercises both cover and non-cover figures, exact artwork, navigation, caption preservation and text-section rejection.

The final pilot EPUB passes bound-source/core validation and EPUBCheck 5.4.0 with **0 fatal / 0 errors / 0 warnings**. All 13 final Sumatra CLI pages were visually inspected, and all eight navigation titles were confirmed in CLI output; packaged links are checked by the core verifier. CLI render supports DPI but no font-size or viewport option. Interactive contents activation and font/reflow checks were not performed; DPI changes are not substituted for them. The final EPUB and preserved Japanese transcript are in `completeness-pilot-01/pilot/`.

**Assessment:** persistence, evidence recovery, inventory accounting and the export checks worked together on fresh real source. Human-like visual/source judgment still supplied corrections that detector confidence, line accounting and the proposed heuristics missed. This is an accuracy-oriented pilot, not evidence of zero-review OCR, a measured review-time reduction, a full-book translation, or cross-font/reader reliability. All 83 offline tests, the skill validator and whitespace checks pass. The original Volume V EPUB SHA-256 was rechecked and remains unchanged; the previously documented evidence-PNG baseline discrepancy remains unresolved.
