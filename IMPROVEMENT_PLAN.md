# Document translation experiments and implementation plan

Date: 2026-12-03

The objective is to improve transcription accuracy, preserve verified work across resumes, and remove avoidable capture and review work. Accuracy takes priority over elapsed time and token cost. Production changes must follow reproducible experiments; a plausible fix or a successful synthetic test is insufficient evidence of better OCR.

This plan covers experiments, decision gates, implementation, and release validation. Preserve the completed translation and its source material, and promote experimental OCR candidates only after source-image review. The completed production workspace and EPUB remain the reference artifacts. Book images, transcriptions, and benchmark outputs stay outside this repository.

## 1 Current evidence and remaining uncertainty

The repository baseline is commit `0afe461`. The existing 51 tests pass with `python -B -m unittest discover -s tests -v`. They establish useful workflow invariants, but they do not establish real-book recognition quality. An existing Pillow deprecation warning is nonblocking and should be addressed only as a small compatibility change alongside affected capture code.

| Finding | Evidence already available | What must still be established |
| --- | --- | --- |
| Long-column recognition can omit or repeat substantial text | The same recognizer reproduced four known failures on full-column crops; two shorter crops corrected all four. Three checked controls remained correct. | Improvement on a larger held-out sample, failure modes at split boundaries, and actual review effort. The seven-line sample was selected and cannot estimate general accuracy. |
| Saved OCR confidence is detection confidence | Installed upstream code carries detector confidence into line XML and JSON. | Exact naming and compatibility changes needed to stop agents interpreting it as transcription confidence. |
| Reading-order corrections do not survive cached normalization | An in-memory rebuild restored the original incorrect order and omitted the project's custom order-review record. | A supported correction schema, replay behavior, invalidation behavior, and compatibility with existing reviewed projects. |
| Printed-label capture has an exception-heavy path | Unnumbered pages require manual handling; single-page exceptions and label recalibration produced multiple profiles and indexes. | Whether an explicit identity-verification path reduces stops without increasing page identity mistakes. |
| Pointer placement was not enforced | The production pilot recorded a pointer recognized as an extra margin character. | Which capture mechanisms include the real cursor or a control overlay, and whether parking prevents both in live captures. |
| Transient fullscreen controls are fragile | The observed interaction is consistent with a fading-toolbar race. | Reproduce the failure and compare supported keyboard and UI alternatives. The exact successful production gesture was not durably recorded. |
| Global source coverage required an additional audit | Final production audit reconciled all included source passages with accepted work. | Integrating that check so a locally complete batch cannot conceal an omitted source page or passage. |
| Paragraph and boundary handling needed repair | Single newlines can collapse in HTML; punctuation alone does not prove a quotation or scene is complete. | Useful warnings that catch real mistakes without rewriting legitimate prose or requiring an advanced paragraph parser. |
| Optional native reader discovery was incomplete | Installed SumatraPDF 3.7 successfully opened, searched, and rendered the EPUB through its CLI. | Reliable optional discovery and reader checks; native rendering also exposed a title-only page before the cover. |
| Auxiliary progress reporting drifted | Old stage labels remained beside completed validation state. | A small, authoritative status model that does not add another competing checkpoint system. |

The durable-order defect and source-coverage gap require exact correctness proofs. Recognition, capture convenience, and review-effort claims require comparative experiments. Neither class should be held to the other's evidence standard.

## 2 Experimental workspace and baseline preservation

Create a new experiment directory outside both the distributable skill and the completed production workspace. Reference only the authorized source artifacts from the completed fresh run. Use separate output roots for baseline runs, candidate runs, reference annotations, rendered previews, and reports.

Before experimentation:

1. Record the repository commit and working-tree status; preserve unrelated changes.
2. Record Python, Pillow, NDLOCR, ONNX runtime, model hashes, relevant upstream code hashes, capture adapter, display scaling, and optional reader version.
3. Hash the original source images, immutable native OCR triplets, current reviewed source maps, accepted translations, and completed EPUB.
4. Reopen and validate the production manifest read-only. Copy the minimum required maps into the experiment workspace for destructive and fault-injection tests.
5. Run and save the existing test-suite result. Save native output, not just a success boolean.

Experiments must never overwrite a production source map, accepted batch, capture index, or final EPUB. Recovery candidates must not masquerade as original native OCR. Add only reusable harness code and synthetic fixtures to this repository; keep real-book data and outputs project-local.

Suggested experiment outputs are `environment.json`, `corpus.json`, `ground-truth.jsonl`, `baseline-results.jsonl`, `candidate-results.jsonl`, `metrics.json`, `decisions.json`, and inspected preview images. Filenames describe actual artifacts, not empty scaffold requirements.

## 3 Corpus and measurement design

### 3.1 Sample selection

Start with 36 real pages, selected before candidate tuning:

- Twelve development pages covering known transcription failures, scene-break order problems, dense prose, ruby, and mixed text and artwork. Previously examined failure cases belong here, not in the held-out set.
- Twenty-four held-out pages: eight dense-prose pages, eight dialogue-heavy pages, four heading or mixed-layout pages, and four front/back-matter, map, or horizontal-text pages. Where a category contains fewer unique pages, include the available pages and record the shortfall rather than duplicating samples.

Use a recorded seed to sample within eligible strata and freeze the page list. Split by page, not by individual line, so neighboring columns from one page do not leak between development and held-out sets. Include pages the current OCR gets right; selecting only suspicious pages would exaggerate improvement.

This book primarily tests one publication and typography family. Add a separate small set of controlled Japanese layouts with different fonts, sizes, vertical/horizontal orientation, ruby, and decorative elements to exercise geometry and warnings. Synthetic results do not establish real-book accuracy. If another authorized real typography sample becomes available, use it for external confirmation; otherwise limit the quality claim to the tested source family.

### 3.2 Ground truth

Create references from original-resolution images, not by treating corrected OCR as automatically correct. Existing corrections are leads for development cases. Verify reference text, physical line boundaries, logical reading order, intentional repetitions, punctuation, ruby that affects reading, and artwork boundaries against pixels.

For ordinary text, fully transcribe the selected evaluation pages. Record ambiguous glyphs explicitly and resolve them before scoring that span. Keep character substitutions separate from legitimate editorial differences. Do not let OCR fluency supply missing source wording.

Annotate critical items such as names, numbers, dates, negation, and scene separators. Complete the reference before viewing candidate identities, and review disagreements without knowing which candidate produced them where practical. A second blind verification pass should focus on critical items and every disputed reference. Do not use majority agreement as a substitute for source evidence.

### 3.3 Metrics

Report counts and rates by page and stratum, not just one aggregate score:

| Dimension | Measurement |
| --- | --- |
| Transcription | Character edit errors, with substitutions, insertions, and deletions reported separately; strict scoring plus a clearly specified secondary punctuation-normalized score. |
| Missing content | Missing whole lines and substantial missing spans; use declared matching rules and inspect ambiguous alignments. |
| Reading order | Incorrect adjacent line relationships and scene-break placement, separately from character errors. |
| Detector coverage | Reference text lines missed by detection, spurious detected lines, and unresolved text-like areas. |
| Critical content | Errors in annotated names, quantities, dates, negation, and scene separators. |
| Review | Number of image-evidence requests, flagged lines, false alarms, unresolved cases, and measured adjudication time when available. |
| Capture | Wrong identities, missing/duplicate frames, timeouts, interventions, overlay contamination, and safely preserved checkpoints. |
| Runtime | Initialization, inference, cache reuse, and validation durations separately; record extra candidate count. |
| Artwork and export | Accepted artwork recall and placement, exact packaged bytes, navigation, and native-reader presentation. |

Use page-level paired comparisons and bootstrap intervals for aggregate OCR differences, with a recorded seed and method. A wide or inconclusive interval requires more evidence, not a stronger claim. Do not infer an OCR improvement from fewer warnings alone.

### 3.4 Predeclared adoption criteria

These are decision criteria to freeze before looking at held-out results:

- For promoting a recognition strategy beyond an experiment, target at least a 25% relative reduction in aggregate character edit errors on held-out text, with a paired interval supporting improvement. Report the absolute error count and baseline rate alongside it. This threshold is an engineering adoption target, not an existing performance claim.
- Do not increase missing whole lines or introduce an unaddressed critical-content regression. Correct control pages must remain in the comparison. If the sample contains too few errors to judge the target, expand it and report the initial result as inconclusive.
- A useful recovery candidate may remain opt-in even if it does not qualify as the default. Distinguish candidate quality from the quality of text actually accepted after visual review.
- For review warnings, measure recall on known defects and false alarms on ordinary pages. Select thresholds on development data, freeze them, and confirm them on held-out data. Reject warning rules that generate workload without finding additional defects.
- For capture changes, any wrong page identity, silent skip, or unexplained content clipping fails the experiment. Speed does not compensate for those failures.
- Correctness changes must pass all specified failure-injection cases and existing regression tests. They do not need a statistically significant time saving to justify adoption.

Accuracy gains can justify extra processing and review. Record the cost explicitly; do not weaken acceptance because a method is faster. Conversely, do not adopt complexity that produces no demonstrated accuracy or reliability benefit.

## 4 Experiments before production implementation

### E1 Long-column recognition recovery

Hypothesis: shortening long vertical crops reduces compression and sequence-recognition failures, but careless split boundaries can lose or duplicate characters.

Compare a bounded set of strategies using the same installed NDLOCR recognition components and model identities:

1. Current full-column baseline, including a repeated run to distinguish deterministic failures from transient behavior.
2. Two non-overlapping crops split near a low-ink row around the middle.
3. An overlapping split variant, only if development cases demonstrate that non-overlapping boundaries cut glyphs. Ambiguous overlap reconciliation must remain reviewable.

Include narrow and wide columns, long and short lines, punctuation near the split, ruby nearby, intentional repeated wording, names, and lines containing a printed error that must be preserved. Record original-pixel coordinates, orientation, preprocessing, segment order, and exact recognized output.

Do not assume that a larger recognizer improves accuracy: the initial problem cases already used the long recognizer. Do not expand into a multi-engine fallback or patch upstream models during this phase.

After development, lock the splitting rule, eligibility rule, and reconciliation behavior. Run held-out pages once per locked strategy. If none meets the adoption gate, retain current OCR plus targeted visual review and document the rejected variants.

Deliverable: paired error tables, boundary-failure examples, candidate provenance, review burden, and a decision of default, opt-in recovery, or reject. No candidate silently replaces the canonical source.

### E2 Detect omissions and suspicious output

Hypothesis: a few geometry and text checks can expose failures that detector confidence cannot identify.

Evaluate separately:

- Recognized length versus occupied column geometry and neighboring full columns.
- Substantial repeated spans within a line or neighboring lines, while retaining deliberate repetition.
- Text-like regions not covered by detected lines, with exclusions for illustration areas, ruby, and borders.
- Scene-separator ordering near short text blocks and page boundaries.

Include genuine short lines, dialogue, ellipses, unusual names, decorative title pages, and large grayscale artwork as negative controls. Label warnings as review requests, not automatic source corrections. An ink-region heuristic cannot prove that every printed character has been detected.

Use development data to choose a small useful rule set. Measure additional defects found and false alarms on held-out pages. Expose native confidence as detection confidence; leave recognition confidence unknown unless a separately validated measure exists.

Deliverable: a compact review queue with reasons and direct evidence locators, plus measured precision/recall and remaining blind spots.

### E3 Fullscreen and pointer preflight

Hypothesis: a verified keyboard-first setup and deliberate pointer parking reduce failed interactions and contaminated captures without changing source layout unexpectedly.

First reproduce the transient-toolbar problem. Compare supported keyboard entry, a persistent UI control if available, and the current toolbar approach. Distinguish browser fullscreen from reader fullscreen. Record which mode produces the intended viewport and whether it changes logical pagination or slot geometry.

Run at least ten setup trials per viable approach from documented starting states, including resumed sessions. Allow at most two attempts within a trial, recording first-attempt success separately from eventual success. Retain failed trials; do not count an unintended fullscreen mode as success. Repeat a smaller confirmation set after choosing a candidate. Report observed counts and starting conditions rather than claiming a universal failure rate from this small live sample.

Test actual captures through each supported capture mechanism used by the host: cursor over text, over artwork, parked outside content, and parked near an overlay-triggering edge. Inspect saved pixels, not only the live display. Test both an actual cursor and any visible control overlay when present. A static obscuring pointer can pass frame-stability checks.

Prefer parking outside the saved content region. Do not hide the OS cursor globally, inject reader JavaScript, or crop unverified margins. If no safe point exists, retain a manual setup path and report that limitation.

Deliverable: selected entry method, measured setup failures and interventions, validated pointer location, and first-capture preflight requirements. Use only host-permitted UI interactions.

### E4 Unnumbered pages and mixed layouts

Hypothesis: an explicit unnumbered identity-verification path reduces repeated timeout/restart work without weakening capture identity checks.

Test real transitions containing a cover, artwork-only page, mixed text/art page, single page with a blank opposite side, full-spread composition, and return to numbered prose. Include an actual label-recognition error as a contrasting case.

Prototype identity records distinguishing logical page ID, printed label when present, reader position when available, and how identity was verified. A missing printed label must not imply an illustration or permission to skip verification.

Inject a stalled page turn, repeated frame, loading panel in either slot, delayed load, unexpected geometry change, focus loss, failed image write, and failed index write. Two consecutive genuinely blank pages must remain an explicit ambiguity rather than being rejected or accepted solely by an identical-image rule.

Compare current manual exception handling with one pending-frame path that can be resolved and resumed. Verify anchors on both sides of the exception. Separate stable capture geometry from appendable navigation exceptions only if this preserves the existing resume integrity checks.

Deliverable: identity accuracy, intervention counts, resume behavior, and the smallest compatible schema change. Reject any design that infers a missing page number and silently advances.

### E5 Reading-order correction persistence

This is a correctness investigation, not an accuracy benchmark. Reproduce the observed failure in isolated copies and synthetic fixtures.

Exercise review, save, reload, cached normalization rebuild, project relocation, source-pixel change, raw-OCR change, removed line IDs, duplicated IDs, and invalid permutations. Confirm that an accepted text correction and an accepted order correction coexist.

Expected result: an applicable verified order correction replays exactly; an inapplicable correction produces a blocking review issue. Neighbor-sensitive passage revisions must still invalidate affected accepted work. Raw OCR and unrelated accepted translations remain unchanged.

Deliverable: a minimal failing regression followed by an audited reorder prototype. Existing project-specific order metadata is not silently treated as a supported schema without verifying its evidence and identity.

### E6 Global source coverage

Construct source-backed projects with an omitted page, omitted middle passage, duplicate passage across batches, reordered known passage, missing accepted illustration, extra declared coverage location with no rendered or explicitly skipped source reference, and an unfinished terminal scope.

Also test legitimate merges, paragraph splits, promoted headings, scene breaks, reviewed exclusions, manual text supplements, partial exports, and legacy manifests without source maps.

The audit must derive covered source identities from actual accepted references and explicit reviewed skips, then reconcile ledger coverage declarations. It must not trust `coverage.locations` alone. Missing known source content must block a full source-completeness claim even if every declared translation unit is present.

Deliverable: precise uncovered/duplicate locators, independent source-scope and source-revision results, and a backwards-compatible enforcement policy. This audit accounts for recognized and manually supplied source; it cannot establish detector completeness.

### E7 Paragraphs and continuation boundaries

Test consecutive dialogue separated by single newlines, ordinary soft-wrapped prose, addresses, poetry, source page breaks mid-sentence, punctuation inside open quotations, nested quotations, intentional fragments, and a signature after an apparent ending.

Compare improved response-format guidance with a narrow warning. Do not automatically split every newline or reconstruct complex Japanese paragraphs. Boundary warnings should show adjacent source text and the computed next anchor, while allowing intentional cuts to be acknowledged.

Deliverable: useful diagnostics with acceptable false alarms, exact next-anchor behavior, and unchanged existing paragraph semantics.

### E8 Review batching, status, and native EPUB preview

Compare individual review calls with a bounded group action for homogeneous, actually viewed evidence. Each source line must retain its own decision and evidence identity. Mixed or ambiguous groups must not receive blanket approval.

For status, first establish which fields derive from the manifest, source inspection, and export validation. Test stale auxiliary labels and an interrupted write. Prefer deriving a compact report over maintaining a second authoritative state machine.

For EPUB preview, discover the optional installed reader through an explicit configured path, PATH, and documented standard install locations. Probe executable capabilities before relying on newer CLI commands. Missing Sumatra must leave the standard exporter usable.

Use synthetic export fixtures for cover-only content, cover plus front matter, full spread, inline art, chapter headings, scene breaks, long dialogue, Chinese text, and existing RTL behavior. Compare current rendering with a minimal cover-section treatment. Inspect generated reader images at more than one viewport or text setting where supported. A DPI-only change is not a font-size test.

Expected result: cover and meaningful front matter remain present, navigation is correct, synthetic title-only pages are avoided where appropriate, and accepted text/image bytes remain faithful. Do not suppress a source heading merely because it looks repetitive.

Deliverable: conformance result, native-reader open/render result, visual observations, and explicit interactive checks actually performed. Browser XHTML preview, native rendering, and GUI import/font testing remain separate outcomes.

## 5 Decision review before implementation

Produce one decision record per experiment with hypothesis, frozen configuration, corpus split, results, failures, review cost, reproducibility details, and one of these outcomes:

- Adopt a narrow production change.
- Retain an opt-in recovery or diagnostic path.
- Revise and rerun development experiments, followed by a new untouched hold-out sample.
- Reject the proposal.

Do not tune on failed held-out results and report the same set as unseen validation. If configurations change, label that set as development and select a new confirmation sample. Do not drop difficult cases or lower a gate after inspecting the results without explicitly recording a changed research question.

Only proven changes proceed. A rejected OCR strategy does not prevent shipping independently demonstrated persistence or coverage fixes.

## 6 Conditional implementation work packages

Names and fields below are proposed interfaces. Freeze the smallest compatible contracts after experiments; do not implement every proposed field merely because it appears here. Paths in the table are relative to the `document-translation/` skill directory, except `tests/`, `README.md`, and `VALIDATION.md`, which are repository-relative.

| Package | Likely files | Concrete change | Required proof |
| --- | --- | --- | --- |
| A Reading-order reviews | `scripts/source_text.py`, `scripts/ocr_images.py`, `scripts/inspect_source.py`, `tests/test_ndl_source.py` | Add an evidence-bound order review; validate a unique permutation of applicable line IDs, source pixels, raw identity, and evidence. Apply before computing neighbor-sensitive revisions. Preserve/replay it on normalization rebuild. | E5 exact replay and invalidation matrix; no original raw edits. |
| B Source-wide coverage | `scripts/validate.py`, source/index helpers, `tests/test_workflow.py`, `tests/test_translation_batch.py` | Add explicit source inventory binding for new tracked projects and reconcile all included passages, supplements, skips, and accepted artwork. Compare declarations with actual accepted references. | E6 omission/duplication/forged-coverage cases fail; legitimate partial and legacy behavior remains explicit. |
| C Capture setup and exceptions | `scripts/capture_pages.py`, `scripts/windows_reader.py`, `tests/test_source_stages.py`, `references/capture.md` | Add only demonstrated preflight and identity-verification capabilities. Prefer verified shortcuts and safe pointer parking; support pending unnumbered frames and resume without guessing. | E3/E4 repeated live trials plus injected loading/focus/write/identity failures. |
| D OCR candidates and diagnostics | A small recognition-recovery helper if justified; shared provenance utilities; `scripts/inspect_source.py`, `tests/test_ndl_source.py` | Keep baseline native cache immutable. Store derived candidates with exact original-pixel segment coordinates, runtime/model/recipe fingerprints and comparison results. Use existing evidence-backed correction acceptance. Label detection confidence accurately. | E1 held-out quality gate and E2 useful additional detection; stale candidate rejection and raw-cache preservation. |
| E Batch and review ergonomics | `scripts/translation_batch.py`, `scripts/inspect_source.py`, relevant tests and `references/checkpoints-and-review.md` | Add exact next-anchor information, targeted continuation/newline warnings, and a bounded evidence-backed multi-line review operation if experiments justify it. | E7/E8 defect detection without destructive paragraph changes or blanket approvals. |
| F Status and export preview | `scripts/validate.py`, `scripts/build_epub.py`, a small optional reader helper if justified, `tests/test_workflow.py`, `references/epub.md` | Derive status from authoritative artifacts; add capability-probed optional Sumatra checks; support minimal cover-section rendering with matching validation. | E8 native previews, source/text/image preservation, conformance, no reader dependency for normal export. |
| G Skill instructions and validation notes | `SKILL.md`, the four existing references, `README.md`, `VALIDATION.md` | Explain the pilot/bulk/exception sequence and the distinctions among detection, recognition, line accounting, coverage, and reader checks. Document only adopted behavior and measured limitations. | Realistic workflow walkthrough and commands match installed behavior; no book-specific rules in the reusable skill. |

For package A, replay must not become a global X-coordinate sort. For package B, a legacy project's successful export must not be relabeled as having source-wide guarantees it lacks. New complete source-backed projects should require the stronger audit; any legacy upgrade is deliberate and validated.

For package D, the normal document engine remains NDLOCR-Lite v2. A derived direct-recognizer candidate is not an official full-page TXT/JSON/XML triplet. Keep its distinct provenance and require source-image review before changing canonical text. Clarify confidence in source-map display and documentation without renaming or rewriting fields in immutable native evidence. If a clean supported integration is not available, retain the successful experiment as a documented recovery procedure rather than introducing a fragile upstream patch.

Avoid a generic OCR backend registry, complex paragraph reconstruction, automatic artistic composition merging, global cursor hiding, or rewriting the existing checkpoint contract. Add a helper only when repeated deterministic work justifies it.

## 7 Implementation sequence and tests

Use small reviewable commits, with the test establishing each demonstrated failure before its production fix:

1. Experiment harness and synthetic fixtures, isolated from normal inference and book data.
2. Reading-order persistence fix after E5 passes.
3. Global source-coverage audit after E6 passes.
4. Capture preflight and unnumbered identity path after E3/E4 pass.
5. Recognition recovery and omission diagnostics only for E1/E2 strategies that qualify.
6. Paragraph/boundary and review ergonomics that pass E7/E8.
7. Status, optional reader integration, and proven cover treatment.
8. Concise skill/reference updates and refreshed validation results.

This order permits reliable infrastructure improvements even if OCR experimentation remains inconclusive. Do not change multiple capture or recognition variables at once during comparative experiments.

Ordinary regression tests must remain offline and require neither real book data nor downloaded model weights. Real-model benchmarks and live-reader trials are explicit separate commands. Add tests for observable behavior and invariants rather than document wording or implementation-shaped assertions.

Run `python -B -m unittest discover -s tests -v` after each relevant work package. Run the skill-creator validator and whitespace checks for the final instruction changes. Repeat broader benchmarks only after a change affects their inputs or leaves an unresolved concern.

## 8 End to end confirmation and rollout

Use an isolated copy of a representative project for a fresh-context workflow confirmation. Supply the skill and necessary raw inputs without supplying the expected repair sequence. Keep the evaluation within available authorization; a separate blind review can be used without requiring multi-agent execution.

The walkthrough must include numbered prose, an unnumbered graphic transition, mixed content, a difficult long column, an evidence-backed text correction, an order correction, a resume, and export. Confirm that a cached normalization rebuild preserves applicable reviews. Then change a source copy and confirm that pending acceptance and export are blocked until affected work is reviewed.

Use the complete source inventory for a read-only final audit. Build a separately named experimental EPUB; compare accepted text, order, navigation, scene breaks, and exact artwork bytes with the intended reviewed project. Run the skill validator, EPUBCheck when available, and native-reader rendering. Inspect the cover, a spread, an inline illustration, the first and last reading text, and representative dialogue. Test interactive contents/font controls only when actually available and record those outcomes separately.

Release requires:

- Existing and added regression tests pass.
- The adopted OCR strategy meets its frozen held-out gate, or remains explicitly opt-in if it does not qualify as the default.
- No unexplained source omissions, duplicates, or lost order reviews; unchanged raw artifacts and unaffected accepted text.
- Changed pixels, OCR identity, or evidence invalidate the corresponding reviews and candidates.
- Full source-completeness claims are backed by the source-wide audit; legacy limitations remain visible.
- Capture identity and loading safeguards continue to reject the injected failures.
- The experimental EPUB passes its format checks and inspected reader layouts preserve intended content.
- The completed production EPUB and protected source files still match their baseline hashes.
- Every claimed improvement is tied to measured results, with failed and inconclusive experiments retained.

Rollback is straightforward: revert the individual code/instruction commit or leave the candidate strategy disabled. No rollback should require reconstructing original OCR or replacing a completed production artifact.

## 9 Deliverables and stopping rules

The experiment stage produces the frozen corpus/reference manifest, reproducible candidate runs, metric tables, inspected failure examples, and decisions for E1–E8. The implementation stage produces only changes justified by the experiments, regression tests, updated concise instructions, and a separately named end-to-end validation artifact.

Stop expanding a candidate when it repeatedly produces no quality benefit, creates unresolved critical regressions, or requires weakening source identity, provenance, review, or export safeguards. Retain successful independent fixes. If evidence is insufficient, report what remains unknown and keep the existing behavior rather than claiming improvement.

The immediate next work item is baseline preservation and corpus/reference preparation, followed by E1/E2 and the deterministic E5/E6 reproductions. No full-volume recapture or retranslation is needed to establish these changes.
