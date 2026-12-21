# Reduce OCR review work while preserving source coverage

Implemented on `ocr-review-efficiency` from the integrity revision `4611557`. The Volume VIII replay used the conservative proposal. The opt-in policy can be evaluated on new material before changing workflow defaults. See [the integrity implementation](IMPLEMENTATION_PLAN.md) and [the validation record](VALIDATION.md#volume-viii-ocr-review-improvements).

**Release decision.** Reduce the time needed to reach a verified result. Count recovery, reopened work and new checks. A shorter queue alone cannot justify hiding a finding. Keep reading originals during translation and preserve the separate screenshot fidelity review.

## Starting evidence and targets

I reran the baseline suite (131 tests passed) and replayed the frozen screen with all 363 maps cached. Both finding arrays matched the saved report in order. This baseline includes the existing decisions on pages 10–11. Preserve them for comparison.

| Input | Observed result | What to protect |
|---|---|---|
| 188 frames, 363 logical pages | 237 findings on 81 pages, including 202 line alerts | One physical frame can supply multiple pages |
| 168 structural alerts | 33 wrong readings, 124 text matches, 11 clipped fragments | A correct reading can still require a scope or placement decision |
| 12 short columns | 10 omissions, one punctuation error, one match | Review all 12 |
| 22 repetition alerts | One omission with duplication, one punctuation error, 20 matches | Keep both errors visible |
| 35 attention items | 11 redundant fallbacks, 21 useful layout checks, three invalid blocks | Preserve the 24 independent checks |
| 53 additional repetition comparisons | Five discrepancies below the existing threshold | Surface all five alongside the two flagged errors |

There are **46 erroneous original lines**, including 11 omissions. Seven are misread running titles whose proper disposition is verified exclusion. The other 39 must remain independently locatable for review or have a verified resolution. The five extra errors bring the known line-level test set to **51**. Count the 11 clipped fragments separately. Page-level detector misses such as the missing subheading on page 8 have no line ID and need their own coverage assertions.

### Queue projections on unchanged captures

| Stage | Findings | Pages | Grouped tasks before overhead | Evidence |
|---|---:|---:|---:|---|
| Current | 237 | 81 | 86 | Replayed screen, simulated grouping |
| After verified titles | 197 | 56 | 61 | Replayed on temporary copies |
| Add disagreement and quote checks, keep current split eligibility | 206 | 64 | 70 | Simulation |
| Extend retries to shorter columns, retain 20:1 aspect ratio | **190** | **51** | **54** | Recommended first trial, simulation |
| Extend to all 75 studied repetitions | 186 | 48 | 50 | More permissive simulation |

The last three rows are alternatives starting from the same title decisions. Each brings nine low-distance cases into review. The 20:1 trial defers 16 previously flagged matches. The wider trial defers 20. Four matches on pages 90, 199, 310 and 344 fall below 20:1. Keep those four visible initially. The maximum incremental benefit observed from relaxing that guard is four checks. The simulations use the reviewed comparison set and do not account for every production safeguard. Report any divergence by item.

One grouped task means one page view for all structural and attention items on that page, or one separate short/repetition column. Count the title sheet, preflight, exceptions, individual decisions and follow-up views separately. The original workflow did not measure 86 actual tasks. The 186-row scenario represents 21.5% fewer findings and 40.7% fewer flagged pages. Neither percentage measures time saved.

## Set up the evaluation before phase 1

1. **Freeze two independent comparisons.** Keep an immutable copy of the saved report, ordered index, maps, decisions, raw outputs, image hashes and cache identities. Run each variant in a separate working directory. Maintain a fixed-input run for queue attribution and a repaired-input run with the wider page 360 for end-to-end quality. Never mix the two denominators.
2. **Create an item ledger.** Join the private audit by page, line or block, reason and source revision. Check the stored image digest and original text. Use page, limit and occurrence for repeated page issues. Fail on missing, duplicate or ambiguous joins. Link old and new geometry by visually checked regions for recaptures. For each item record original disposition, proposed action, evidence, whether the reviewer saw it, final text or exclusion, and any reopened work. Every disappeared finding needs an explanation.
3. **Separate replay from truth.** Use the private `local/viii/audit/` files `findings.csv`, `repetition-study.csv`, `padding-study.csv`, `after-header.json`, `edges.json` and `measures.json` for development only. Read labels after generating candidate decisions. Verify that the experiment never imports the labels into the production path. Preserve exact text for scoring punctuation, glyphs, names and spacing. Also report normalized edit counts using the audit’s NFKC and whitespace convention.
4. **Give CI independent fixtures.** Reuse [the native fixture helpers](tests/ndl_fixtures.py), generated images, mock readers and recognizer doubles. Add a small local evaluation driver outside the installed skill that takes explicit input and output paths, emits aggregate JSON and a private change ledger, and refuses to overwrite source files. Keep book images, OCR, identifiers and per-book thresholds out of tracked fixtures and published reports.
5. **Pre-register a fresh test.** Reserve an authorized unseen volume and a different rendering size. Freeze the policy and record the configuration before opening its labels. Have an independent reader mark content, order, omissions, true repetitions, scope and clipping from images without seeing the alerts. Resolve disagreements against the originals. Audit every proposed exclusion and deferral, plus matched unflagged pages and full-page coverage. Where feasible transcribe the entire held-out span. State exactly what was sampled. Keep synthetic injected errors separate from natural errors.

### Common checks after each phase

- Run the focused tests listed below, then `python -B -m unittest discover -s tests -v` with Pillow installed. Record failures, skips, model version and commit. Execute the phase experiment against the previous passing version and against the frozen baseline. Check both the targeted change and the cumulative result.
- Exercise cold, warm and cache-only paths. Repeated runs on identical inputs must agree on findings and decisions. A warm screen with complete records and a cache-only check must initialize no recognizer. Missing or stale required data must leave an actionable finding. Optional suggestions may be unavailable without blocking a valid existing review.
- Record cold inference time, warm replay time, active review minutes, original-image opens, revisits, edits, erroneous dispositions, unresolved checks and time through correction and revalidation. Report machine time separately. Compare the same scope and final quality. Rerun historical cases, including the archived 20 clause losses on 327 pages, when available. Mark unavailable datasets explicitly.
- Compare hashes of original frames, raw triplets and unaffected reviewed maps. Exercise damaged evidence, changed source and interrupted resume. Run strict `inspect_source.py screen … --check` and `translation_batch.py prepare … --screen-cache …` against both pending and cleared fixtures. Preserve ordinary preparation semantics. Update relevant references and tests in each change. Record aggregate outcomes in [VALIDATION.md](VALIDATION.md).

## Phase 1 — Catch missing pixels before OCR

**Scope.** Add a shared, read-only frame check used by [capture_pages.py](document-translation/scripts/capture_pages.py) and [ocr_images.py](document-translation/scripts/ocr_images.py). Document preview and recovery in [capture.md](document-translation/references/capture.md).

1. Inspect each unique saved physical image before applying logical crops. Cover counter capture, numbered capture, imports, resumed indexes and OCR of an existing index. Deduplicate by verified frame identity within a run. Report affected logical IDs, dimensions, edge, observed fractions and a link to the original. Avoid changing capture-log schemas or raw OCR keys solely for advisory measurements.
2. Start with the audited left and right outer-column fraction below grayscale 240. Record nonzero values in shadow mode. Compare single-pixel contact, sustained edge bands and repeated text-like edge contact on development data. Test top and bottom separately. Ignore logical gutters. After OCR, add a secondary signal for clustered boxes within five pixels of a physical edge. Keep the pre-OCR signal usable when OCR detects nothing.
3. Offer one warning per suspect frame, with a wider preview when available. Preserve explicit capture identity, foreground and pointer checks. Never expand a live grab into browser chrome automatically. A reviewer can confirm intact full-bleed art, request recapture or leave the case open. A weak signal alone must not reject or discard an image. Record confirmed source loss as unresolved for the affected scope until replacement is verified.
4. For recapture use a new protected profile and index, verify book, position, page order and overlapping pixels, then re-OCR affected pages. Recheck line, figure and translation bindings. Preserve prior files and prevent old approvals from clearing changed pixels. Do not make a wider screenshot inherit old crop coordinates.

**Tests.** Extend [counter tests](tests/test_counter_capture.py) and [source-stage tests](tests/test_source_stages.py). Cover white margins, one dust pixel, black borders, legitimate bleed, text touching each side, blank pages, two logical crops from one spread, mixed frame sizes, stale hashes, failed recapture and resumed runs. Verify one frame warning, unchanged indexes and no unintended navigation.

**Experiment and gate.** Replay 188 frames. The original jacket should be the lone lateral contact at the recorded threshold, with 86.812% on each edge. Verify the 11 near-edge lines independently. Compare the 2044 × 1236 original with the central region of the 2560 × 1236 recapture at offset 258. Check ten biography lines, design credit and neighboring artwork. On unseen images, inject known crops at several depths and measure detection and false alarms separately for prose and art. Count time through successful recovery versus late discovery. Pass only if the known loss is caught before OCR, all 11 fragments are accounted for after recovery and intact art is recoverable. If spurious warnings cost more than they save, keep the measurement available on demand.

## Phase 2 — Verify repeated running titles together

**Scope.** Add a group preview and explicit apply operation to [inspect_source.py](document-translation/scripts/inspect_source.py). Reuse its evidence and line-review functions. Recompute layout through [source_screen.py](document-translation/scripts/source_screen.py).

1. Propose candidates in logical-page coordinates. Begin with the observed top 3%, width at least 10% and width over eight times height. Group exact grayscale title patches within an edition and rendering. Derive the patch from a reviewed exemplar and a clear folio gap. Leave ambiguous, rotated, unmatched and changed strips for individual inspection. The observed 271 × 16 patch is a calibration result.
2. Show every complete strip at native resolution with neighboring context, page ID, current disposition and optional folio. Include unflagged candidates. Require explicit selection of verified members, allow exceptions and retain the decision reason. A matching suffix or detector label alone cannot exclude anything.
3. Generate ordinary original-image evidence for each selected line. Validate the manifest, selection, source hash, current text, bounds, raw key and prior status before writing. Never use the assembled sheet as proof for individual crops. Apply through existing line decisions, checkpoint per map and return an explicit partial-completion list on interruption. Revalidate before resume and skip only matching verified decisions.
4. Rescreen all affected maps and compare passages, inventory and neighboring revisions. Remove a layout fallback only when its underlying reason disappears or existing full-page evidence clears it. Preserve independent blockers, including stale decisions.

**Tests.** Extend [improvement tests](tests/test_improvements.py) and [source tests](tests/test_ndl_source.py). Use identical title pixels with different OCR, varying folios, changed numerals, shifted crops, extra adjoining prose, chapter headings, a scene divider, duplicate line IDs across input files, and an interrupted group. Assert that preview has no side effects, unselected lines survive, tampered selections fail, and stale evidence reopens the affected item.

**Experiment and gate.** Compare individual review with one full-strip sheet on copies of the 363 maps. Reproduce 35 inspected strips, one valid prior exclusion, 29 flagged and five silently included headers. Confirm all seven numeral errors were excluded with evidence. Expect 34 new decisions, 29 fewer structural alerts and 11 fewer layout fallbacks, yielding 197 findings on 56 pages. Preserve all five known false header labels on pages 113, 188, 268, 344 and 353. Require zero content exclusions and less active review time including sheet setup, exceptions and verification. If grouping is ambiguous, fall back to individual review.

## Phase 3 — Retain meaningful repetition discrepancies

**Scope.** Change the repetition branch of [source_screen.py](document-translation/scripts/source_screen.py) and parameterize [recognition_candidate.py](document-translation/scripts/recognition_candidate.py) for purpose-specific retries. Keep the existing long-column command compatible.

1. Preserve raw pitch, short-column priority and structural checks. Separate generation of raw signals, retry eligibility and the decision to defer. Record the reason for each retained or deferred item. Use an opt-in comparison mode while evaluating, with the current queue authoritative.
2. For the first trial use the existing unpadded low-ink split on eligible vertical repetition columns, testing shorter heights while retaining the 20:1 guard. Require a valid in-page box, usable split boundary and nonempty halves. Compare the readings after the existing whitespace normalization. Retain every nonzero edit, even one glyph. Keep unsupported geometry, missing models, corrupt candidates and failed retries visible. Test broader geometry separately.
3. Walk the current active lines in verified reading order. Track expected Japanese closing marks for 「」 and 『』. Keep a candidate with an incompatible closer even if both decodes agree. Flag uncertain boundary context for inspection when needed. Test missing predecessors and nested dialogue. Avoid inventing a conflict solely because a page begins mid-quote. Recompute context after corrections, exclusions or reordering, including cached runs.
4. Defer only exact agreement with adequate context, valid provenance and no stronger concern. Publish the deferred IDs, comparisons and reasons for audit. Do not create approvals, change canonical text or lower a structural, short-column, capture or page-level warning. Preserve valid existing visual decisions.
5. Version screen policy and derived recognition recipes separately. Bind derived results to geometry, inputs, model/runtime and recipe. Invalidate affected screen records without rerunning native OCR. Keep live and cache-only decisions consistent. Ensure strict preparation selects the same policy as screening and rejects incompatible cache identities.

**Tests.** Extend [improvement tests](tests/test_improvements.py) and [batch tests](tests/test_translation_batch.py). Cover distances 0, 1, 4 and 5, a duplicated clause hiding an omission, intentional repetition, historical glyphs, a missing exclamation, mutually agreeing wrong quotes, split dialogue, revised order, threshold boundaries, absent weights, empty segments, tampered caches and overlapping signals. Retain a legacy-policy test and add an explicit test for safe fallback.

**Experiment and gate.** Score the same 75 cases against the frozen visual references. The two structural repetitions on page 77 remain outside this comparison. The two previously reviewed page 10 controls retain their decisions. Run each arm through the actual screen during implementation.

| Policy on these 75 cases | Checks | Known errors caught | Missed |
|---|---:|---:|---:|
| Current queue | 22 | 2 | 5 |
| Extend five-edit threshold to every case | 1 | 1 | 6 |
| Any disagreement across every case | 10 | 6 | 1 |
| Any disagreement and quote check, shorter retries at 20:1 | 15 | 7 | 0 |
| Any disagreement and quote check, broad retry | 11 | 7 | 0 |

Verify page 38’s agreeing wrong quote, page 44’s omission and page 296’s punctuation individually. The preferred trial should reduce 22 alerts to about 15 with zero known misses. Any additional guard that retains more work must be explained. Withhold automatic deferral if any erroneous candidate would be newly hidden in development or independent testing. Keep the safer disagreement warnings available even if shorter-column deferral fails.

## Phase 4 — Offer better readings for short columns

**Scope.** Reuse phase 3’s candidate infrastructure and [the current correction workflow](document-translation/references/ingest-and-ocr.md). Keep all short-column findings open until visually resolved.

1. Add an on-demand short-column recipe, independent of repetition eligibility. Check geometry and crop containment. Compare unpadded and two-pixel padded low-ink splits. Support the one audited short column below 700 pixels without changing the legacy default. Reject unsafe margins near adjacent text, ruby or page boundaries and show the original crop when padding is unavailable.
2. Retain the raw reading, current text, actual crop and segment boxes, boundary, model identity, recipe and candidate digests. Deduplicate inference when the same request is repeated. Show the original pixels, candidate differences and nearby text together. Keep discrepancies visible for punctuation, names and line joins.
3. Require an explicit original-image decision with expected current text through `correct` or `review-lines`. Candidate agreement can influence display priority only. Never use a proposed reading as its own reference or overwrite a prior correction. Review adjacent passages and reconcile revised references after a correction.

**Tests.** Add deterministic recognizer doubles to [improvement tests](tests/test_improvements.py). Exercise missing clauses, shortened names, a legitimate gap, a split-boundary quote, padding that introduces neighboring ink, cross-page crops, cache collisions between margins, empty output and a candidate that is confidently wrong. Verify that generating, opening and rejecting suggestions leave maps, screen clearance and translations unchanged.

**Experiment and gate.** Compare original, whole crop with margin, plain split and padded split on all 108 studied columns. Report exact matches, edit totals, regressions in originally correct lines, and time to a verified decision. For the 12 short columns, the audit measured 153, 23, 1 and 0 edits respectively. Recheck the extra opening quote on page 101. For the 53 below-threshold controls, padding a split increased edits from 5 to 23, including 18 on page 88. Include these failures in the display test and the earlier 24-page split regression when available. Require 12 visual decisions, recovery of all ten short-column omissions, correct punctuation and an unchanged valid line. Promote the suggestion view only if reviewers finish faster with no extra accepted errors. Retain manual recovery if the time benefit is absent.

## Phase 5 — Review related layout findings on one page

**Scope.** Add a read-only task projection of the screen report to [inspect_source.py](document-translation/scripts/inspect_source.py). Keep the existing flat arrays, reasons, ready flag and evidence APIs authoritative. Document the grouped workflow in [ingest-and-ocr.md](document-translation/references/ingest-and-ocr.md).

1. Assign each finding a stable reference for the current revision. Include issue codes, block IDs and bounds where available so identical messages stay distinguishable. Group structural and attention items by logical page. Keep short and repetition checks individually addressable. Link a frame warning across pages without duplicating the recapture action.
2. Present the full-resolution image, optional spread, togglable overlays, reading order, original text, alternative readings and outstanding decisions. Show all active lines required for a full-page fallback, including unflagged lines. Draw coincident boxes once while listing both IDs. Keep overlays separate from clean evidence. Supply structured JSON and existing evidence paths first. Add a local HTML view only if the timing trial justifies the extra interface.
3. Route actions through existing handlers for corrections, exclusions, order, blocks, figures and page supplements. Reuse one verified full-page evidence image when appropriate. Preserve the 32-decision, one-disposition limit of `review_lines`. Split larger selections into explicit batches and report progress. No blanket page approval, guessed reading order or implicit removal of overlapping artwork.
4. Rerun the screen after each save. Rebuild stale views from the current map. Preserve the existing requirement for full-page evidence on every active line when a layout fallback remains. Support per-item reopening, partial failure and deterministic resume. Reconcile affected ledger, inventory and fidelity references before release.

**Tests.** Extend [source tests](tests/test_ndl_source.py), [workflow tests](tests/test_workflow.py) and [fidelity tests](tests/test_fidelity_review.py). Verify multiset equality when flattening tasks, including repeated issues. Cover 33+ lines, mixed decisions, one invalid ID, a stale second batch, two coincident advertisement boxes, a figure extending outside the frame, a missing subheading, mixed art and text, a spread with two logical pages and a page with no recognized lines. Check that a thumbnail, an overlay or a few line crops cannot clear a full-page requirement. Compare final maps and independent blockers with ordinary one-item review.

**Experiment and gate.** Start with pages 8, 9, 77 and 360, which contain 120 original findings. Check the page 77 substitution despite two false advertisement boxes. Recover the page 8 subheading and check the postal code and colophon on pages 359 and 361. Preserve all three invalid-block cases and the 21 meaningful coverage checks until individually resolved. Rehearse interruption after the first page 8 batch. Expand to all pages. The conservative queue projects 27 layout views plus 27 column checks. Require every original item to remain traceable, identical final coverage, fewer repeat image opens and lower total active time. If the projection fails, export the flat queue and retain valid completed decisions.

## Release experiment and rollback

**Delivery order.** Land the evaluation fixtures first. Capture checks and title review can then be evaluated independently. Phase 3 owns versioned retry behavior used by phase 4. Phase 5 consumes the preceding reports. Keep each change separately reversible. Update [SKILL.md](document-translation/SKILL.md) only where the operator’s decision changes. Keep thresholds, commands and exceptions in the stage references.

**Paired trial.** Assign comparable chapters or page sets by layout and density. Have different reviewers use the existing and proposed workflows for the same material. Reverse assignments across blocks to balance reviewer speed. With one reviewer, use disjoint matched blocks and report the weaker comparison. Freeze the reference first, measure from opening the task through final recheck, and include setup, exceptions, recapture and recovery. Run the same image-backed translation and fidelity steps on representative spans. Do not reuse one arm’s corrections in the other.

| Decision | Proposed release gate |
|---|---|
| Integrity | Zero newly missed adjudicated errors, zero incorrect exclusions, zero automatic text edits and zero stale approvals reused. Verify all 46 original error dispositions, the five extra discrepancies and all 11 clipped lines separately. |
| Omission safety | Protect all 11 original omissions and all available historical clause losses. Report natural and seeded results separately. Any newly hidden omission blocks deferral. |
| Real workload | Require lower total active time at the same verified quality. Set a provisional target of at least 15% lower paired median review time per 100 logical pages, including recovery. This is a proposed decision threshold, not an observed saving. |
| Generalization | Report reviewed, deferred, missed and falsely alerted counts by error class, layout and rendering. Audit all held-out deferrals. Report paired time differences and uncertainty by chapter or volume. If data are sparse, retain opt-in status. |
| Compatibility | Full tests pass. Strict cached checks and normal preparation retain their intended semantics. Changed evidence reopens affected decisions. Repeat the existing screenshot-backed excerpt through checkpoint, fidelity review and EPUB validation. Verify that incomplete full-volume export still fails. |

**How to interpret a clean trial.** Zero observed misses cannot prove zero future risk. Report denominators, baseline misses, newly surfaced errors and newly lost errors separately. A gain elsewhere never cancels a new miss. If the fresh material has no natural omissions, leave severe-omission recall undetermined. Use the feature as a review aid until additional independent evidence supports deferral.

**Rollback.** Keep an explicit conservative mode that surfaces uncertain repetitions, disables optional recommendations and uses the flat report. On any newly hidden error, stop deferring the affected class, reopen its recorded IDs since the policy change, rebuild derived caches and rerun the screen. Revalidate downstream work that used affected material. Preserve immutable OCR, original evidence and independently valid reviews. Publish only aggregate timings, denominators, regressions, unavailable checks and the enabled policy.
