# Implementation plan for document-translation

**Baseline** — 2026-12-20, revision `e98478a08a4d25ea47f501a3821a9f8a263532da`. Implemented on `document-translation-integrity`. The phase descriptions retain the original design and test criteria. Measured results are in [VALIDATION.md](VALIDATION.md).

**Goal** — A full EPUB should contain the same source material, artwork and Chinese that passed review. A preview may stop early, but must satisfy the same integrity checks for the material it contains. A user should be able to recover from corrected OCR without discarding unrelated decisions.

## Delivery order

| Change | Review cases | Depends on | Acceptance milestone |
| --- | --- | --- | --- |
| 1. Preserve capture identity and disambiguate imports | H1, H2, H3 | — | Changed or ambiguous input cannot become trusted OCR |
| 2. Validate evidence and protect artwork | S1, S5, S3, E5, E7 | 1 for integration | An old crop cannot clear a moved line. A rerun cannot replace accepted art |
| 3. Enforce review consistently | E1, E2 | Can start independently | Status, publication and export agree on outstanding work |
| 4. Reconcile every source reference | E3, E6, E8 | 3 for project tests | Text files, translated passages and skips have verifiable coverage |
| 5. Recover missing OCR and retired decisions | S2, S4 | 2, 4 | Both blocked workflows have a supported recovery command |
| 6. Verify the selected reader and page changes | C1, C2, C3 | 1 for handoff | Capture stops on an identity change and reports ambiguous spreads |
| 7. Tighten EPUB and language checks | E4, E9, E10 | 3 for publication tests | Excess visible text fails verification. Optional preview fails cleanly |
| 8. Measure performance and simplify guidance | Benchmarks and documentation | 1–7 for final sign-off | Same findings on equivalent inputs, measured timings and working examples |

**First release candidate** — Land changes 1–3 together with their regression tests and migration instructions. They cover all five highest-priority findings. Follow with changes 4–7. Measure change 8 after the order and coverage logic settles. Update the affected guide in each change so the examples stay usable throughout.

The 21 case IDs refer to the local review. The observations below are sufficient to reproduce the intended behavior in tracked tests. The original `REVIEW.md`, `results.txt`, `probes.py`, `pilot.py` and benchmark scripts are in the ignored `local/skill-review-e98478a/` directory on the review machine. Do not make the repository suite depend on that directory.

## Test and migration rules for every change

- [ ] Add a regression that reproduces the observed outcome on the baseline, then make it pass with the fix. Include a neighboring valid case. Keep fixtures synthetic and use temporary directories. The baseline suite had 108 passing tests with Pillow.
- [ ] Exercise both direct helpers and the CLI where exit status or persisted state matters. For each blocked write, compare the prior manifest, accepted batch, raw OCR, accepted assets and EPUB bytes as applicable. A failure report may change. A failed attempt must leave the last usable checkpoint intact.
- [ ] Keep validation, numbered text preparation and core EPUB generation usable without Pillow. Place image operations behind the existing optional imports. Keep saved paths relative to their owning file. Test a project move and a second run with the same inputs.
- [ ] Apply stricter checks on read without rewriting historical files. When a new decision is necessary, explain which page, asset or batch needs review and provide the next action. Never infer historical approval from a new file digest.
- [ ] Use `document-translation/scripts/` as the base for Python filenames below. All proposed CLI options and new data fields are design choices pending implementation.

## 1. Preserve capture identity and disambiguate imports

**Files** — `source_files.py`, `capture_pages.py`, `capture_exceptions.py`, `ocr_images.py`, `source_inventory.py`, `inspect_source.py`. Tests in `tests/test_source_stages.py` and `tests/test_ndl_source.py`.

### H1 · Carry the original hash through the entire handoff

The review changed one PNG pixel. Numbered resume rejected the file, but OCR imported it and a reviewed, inventory-bound full EPUB succeeded.

- [ ] Extend `Page` with a trailing optional `expected_image_sha256` so existing four-argument calls still work. In `indexed_pages`, read both `image_sha256` and `capture_review.image_sha256`. Reject malformed values, disagreement between fields and contradictory hashes for a shared image. Distinguish an absent legacy hash from a present but invalid value.
- [ ] Use one comparison helper at `page_image`, during OCR staging, during validation of unselected pages and in `source_inventory.audit`. Compare the original file bytes with the saved capture hash before accepting a cache hit, imported result or new map. Keep the logical crop digest for OCR cache identity. During audit, check the capture record independently of map availability and compare the map to the same file and crop.
- [ ] For new single-image imports, record the digest at indexing. For counter captures, keep the raw screenshot log separate. When making a logical index, copy the verified row hash and relative image path to every derived crop. Document the conversion and test two crops from one row. Never assign printed numbers from counter positions.
- [ ] Retain existing numbered filename-fingerprint verification for old captures. For genuinely unbound imports report the weaker guarantee. If a saved hash fails, stop that page, preserve its old outputs and identify the file to restore or deliberately re-index.

**Tests** — Mutate a same-sized PNG before first OCR, after cache creation and before export. Include a changed exception image, a changed counter row, conflicting spread hashes and a matching legacy control. Require both full and partial export to reject a known mismatch, including a freshly regenerated map that agrees with the replacement bytes.

### H3 · Resolve ownership before choosing a native triplet

- [ ] Build a case-normalized lookup from both logical IDs and image stems across the entire index before filtering `--only`. Track the resolved original image and the logical crop for each candidate.
- [ ] Reject a triplet that could refer to distinct originals. Report its stem and all competing IDs. Suggest unique input stems or distinct page-ID files. Keep existing TXT, XML and JSON consistency, orientation, filename and dimension checks.
- [ ] Permit reuse of a full-image triplet across crops of the same original. A crop-sized triplet belongs only to its matching logical ID. Complete these checks before retaining raw files or writing a source map.

**Tests** — Index `a.png` as `p00001` and `p00001.png` as `p00002` with only the `p00001` triplet. Neither ambiguous assignment may succeed. Repeat in reverse order, with case differences and `--only`. Preserve legitimate shared-spread imports and successful imports of unrelated pages.

### H2 · Persist the final state after a targeted run

- [ ] In `ocr_images.batch`, derive the ordered rows once per checkpoint. Keep intermediate writes for interruption recovery. Make the final checkpoint return the same rows written to `ocr-results.json`, including trailing unselected rows marked stale. Preserve the selected-page CLI exit policy.
- [ ] Test a changed later crop when the first selected page is cached. Compare returned rows, saved rows, processed counts and `inspect_source status`. Repeat for first, middle and last selections, missing images, failed imports and pending pages.

## 2. Validate evidence and protect artwork

**Files** — `inspect_source.py`, `source_screen.py`, `source_text.py`, `ocr_images.py`, `source_inventory.py`. Tests in `tests/test_ndl_source.py` and `tests/test_improvements.py`.

### S1 and S5 · Check current coordinates when recording and reusing a decision

- [ ] Make `check_evidence` resolve the current line by ID and compare its box with the sidecar’s evidence rectangle in original-image coordinates. Preserve checks for source identity, evidence bytes, ID and page ownership. Check the current line and any additional full-page requirement independently.
- [ ] Call the same check from `store_line_review` and `verified_line`. For missing geometry require full-page evidence for exclusion. Keep the existing ban on including lines outside the logical page. Keep grouped saves atomic.
- [ ] Audit decisions persisted before this fix. On map load, use a standard-library helper to check saved evidence geometry for affected decisions. Surface stale decisions for re-review in ordinary preparation and export as well as strict screening. Keep raw OCR intact. Ensure a new valid decision clears the issue without storing a permanent base error.

**Tests** — Retain an old crop at x = 158–197, then re-import a line with the same ID at x = 105–118. Reject the old crop, keep a short-column warning open and block strict preparation. Test a partially overlapping crop, a full-page crop that still contains the line, a relocated project and a group containing one invalid decision.

### S3 and E5 · Keep approved images immutable

- [ ] On figure review store the accepted integer pixel bounds, oriented dimensions and a digest of the exact RGB rectangle. Use the same rounding and orientation during extraction. Keep this decision binding separate from the exported PNG byte hash.
- [ ] During `finish` and `extract_figures`, verify the decision before copying `accepted` or writing to disk. If pixels inside the reviewed rectangle change, mark the figure `review_required`, preserve the old asset and digest, and require new evidence. Do this for manual and detected figures. A change outside the rectangle may leave the artwork decision intact once the source itself has been revalidated.
- [ ] Name new assets using figure identity and content digest. Reuse a matching asset. Never replace a different accepted file at that path. Keep candidate repair behavior for unapproved extractions. For a damaged accepted file, use an explicit recovery operation that reproduces the saved bytes or requires renewed review.
- [ ] For older decisions missing a rectangle digest, reuse only when the prior full-image hash, bounds and accepted file hash still establish identity. Otherwise request re-review. Do not create a new approval from the current pixels. Keep the old asset available to prior snapshots.

**Tests** — Use a 200-pixel spread with the logical right half and a manual rectangle spanning x = 10–195. Change x = 20, rerun normalization in a deliberately re-indexed working copy, and prove the prior PNG remains byte-identical. Block export of that asset until re-reviewed, including an illustration-only EPUB. Repeat with an outside pixel, unchanged cache hit, corrupt asset and successful explicit re-review. Preserve the candidate repair control in `test_ndl_source.py`.

### E7 · Separate duplicate artwork from pending artwork

- [ ] In `audit`, report zero representations as missing and more than one as a blocking duplicate. Retain the existing canonical identity for a spread present on multiple maps. Verify that two manifest IDs for one approved asset fail even in a preview. A preview ending before a future illustration may still succeed.

## 3. Enforce review consistently

**Files** — `validate.py`, `fidelity_review.py`, `review_checks.py`, `build_epub.py`, `editorial.py`. Tests in `tests/test_fidelity_review.py`, `tests/test_ndl_source.py` and `tests/test_editorial.py`.

### E1 · Use one review policy throughout the project

The review changed a target after publication. With the flag omitted, status found the changed checkpoint while full export succeeded.

| Project evidence | Proposed behavior |
| --- | --- |
| Screenshot map references, a screenshot inventory with maps, existing fidelity receipts, or an explicit true flag | Require current receipts for every exported text batch, including previews. A missing flag cannot turn checks off |
| Explicit false conflicting with screenshot evidence | Report a policy conflict and the required working-copy change. Keep the draft readable for repair |
| Text-only inventory or legacy prose with no screenshot evidence or receipts | Preserve the existing text workflow. Report declared-only coverage for unbound projects |
| Blank or figure-only batch | Require no prose receipt. Continue enforcing capture and artwork integrity |

- [ ] In `read_project`, collect batch data and determine the effective policy before assessing missing receipts. Inspect source references in translated blocks and skips, including map-backed batches without an inventory. Verify every supplied receipt regardless of the flag. Report unknown or mismatched receipt IDs. Keep `strict_receipts` for publication error handling.
- [ ] Set `document.fidelity_review_required` to true in newly published screenshot snapshots. Never change the input manifest. Allow publication of a valid prefix while later batches await review. Missing required receipts keep `complete` false and block export. Plain draft validation must still expose progress and the next batch.
- [ ] Reuse the same validation result in `status`, `build`, `verify_epub` and `--require-complete`. Keep section-specific resume semantics. Surface missing evidence separately from a changed target or source. Use one shared export check for blocking source, inventory, fidelity and editorial issues.
- [ ] For older projects, keep accepted text and file paths, work on a distinct manifest, validate existing receipts, and prepare new packets where required. For projects with no machine-readable indication of screenshots, explain that the operator must identify the source type. Do not claim the tool can infer it.

**Tests** — Cover missing, true and false flags, no receipts, one of two receipts, edited Chinese after publication, changed screenshots, and blank/figure-only batches. Test a screenshot batch appearing after a text batch. Preserve the independent text-only preview and full-export exercise.

**Existing tests to adapt deliberately** — `test_source_refresh_and_minimal_edit_publish_without_mutating_baseline` currently expects completeness after only the first of two text batches. Assert the remaining batch and finish its review before asserting completeness. For source inventory tests, assert `source_scope` separately from review completion. Add valid synthetic receipts to end-to-end screenshot fixtures, including the CLI correction walkthrough. Keep a genuinely unbound legacy text fixture. Never delete a source-integrity assertion just to get a green suite.

### E2 · Expose editorial errors at publication

- [ ] Evaluate the candidate manifest after edits. Reject a newly introduced blocking issue in the reviewed material before replacing the snapshot. Include section, block, paragraph and offending mark or term. Compare baseline and candidate findings across the affected section so a cross-batch quote is evaluated in context.
- [ ] Report outstanding blockers in other draft batches separately from `next_batch` so the reviewer can still make incremental corrections. Provisional glossary advice remains nonblocking. Both full and partial export reject any blocking editorial finding.
- [ ] Test a newly unmatched quote, an existing issue in a later batch, a valid quote spanning batches, a repaired verified term and a retry using a fresh packet. Check that a failed publication creates no new manifest and leaves staged material recoverable.

## 4. Reconcile every source reference

**Files** — `source_text.py`, `translation_batch.py`, `source_inventory.py`, `fidelity_review.py`, `validate.py`. Tests in `tests/test_translation_batch.py`, `tests/test_ndl_source.py` and `tests/test_workflow.py`.

### E8 · Normalize references once

- [ ] Move the repeated paragraph splitting logic to a standard-library helper shared by preparation, revision checks, inventory and fidelity review. Preserve existing ledger markers and paragraph digests. Test UTF-8 BOM, CRLF, blank lines containing spaces or tabs and internal single newlines.
- [ ] Use a shared identity comprising the resolved owning path, locator kind and passage ID or paragraph number. Retain relative paths in saved files. Resolve adjacent TXT projections to the actual source map before detecting duplicates.
- [ ] Reject repeated references at preparation and commit with both offending positions. Never silently discard passages. Test map plus TXT projection, aliases through different relative paths, moved projects and distinct files with identical content.

### E6 · Check skip order together with translated passages

- [ ] Walk `coverage.groups` in ledger order. Match translated groups to successive aligned text blocks, ignoring figure and break markers. Take skipped references from the reasoned skip group. Validate contiguous alias ranges, reference counts and complete consumption of text blocks.
- [ ] Compare the reconstructed sequence with the ordered references in `coverage.locations` and then with the inventory across batches. Retain duplicate and omitted-reference checks. Check OCR order and supplement order separately where the manifest provides no cross-source anchor. Avoid inventing a global order for unanchored supplements.
- [ ] Preserve older batches without groups when their order is unambiguous from the aligned blocks. Reject ambiguous bound skip coverage with instructions to rebuild the ledger. Test swapped skips across two batches, reordered locations, a valid merge with a skip, inline illustrations and intentional paragraph splits.

### E3 · Give text-only projects complete source accounting

- [ ] Support a text-only alternative to the existing image binding. The proposed manifest fragment lists complete in-scope UTF-8 files in reading order.

```json
{
  "source_inventory": {
    "text_files": ["source/ch01.txt", "source/ch02.txt"],
    "complete": true
  }
}
```

- [ ] Require a nonempty, unique list of project-relative files. Reject mixed `text_files` and image binding keys. Continue supporting image projects with supplements. Reuse paragraph enumeration and reference checks without creating an artificial image index.
- [ ] With a bound file, newly appended text must produce uncovered passages and block full export. Missing, edited or reordered accepted references block previews too. A valid prefix may still be previewed. For excerpt projects bind only the intended scope, using a separate in-scope source file if necessary.
- [ ] Keep the older unbound mode readable and label its declared-unit guarantee. Test the original one-to-two-paragraph append, deleted and reordered text, duplicates, moved files and a two-chapter preview followed by resume. Test the documented manifest with `--require-complete`.

## 5. Recover from missing OCR and superseded decisions

**Files** — `inspect_source.py`, `source_text.py`, `ocr_images.py`, `source_screen.py`, `source_inventory.py`, `fidelity_review.py`. Tests in `tests/test_ndl_source.py` and `tests/test_fidelity_review.py`.

### S2 · Retire an orphaned correction without erasing history

- [ ] Add a narrow `inspect_source.py retire-review MAP LINE_ID --evidence PAGE --reason TEXT` action. Allow it only when a stored decision remains and the current raw line is absent. Require current full-page evidence and a reason. Show prior text and the current page identity in status so the reviewer can identify the lost material.
- [ ] Archive the original decision, previous raw key, current identity, evidence hash and reason in the same map update. Remove it from active decisions, run `refresh`, validate and publish atomically. Preserve the archive through cached normalization. Do not transfer a correction to a different line automatically.
- [ ] If the text still exists, review its current ID or add a verified supplement before completing the project. Keep affected accepted translations stale until reconciled. Test disappearance, a still-present ID, wrong evidence, repeated retirement, a second OCR run and a reappearing line. Require unrelated decisions to survive.

### S4 · Allow a completely missed text page to use a verified transcript

- [ ] Extend `inspect_source.py page` with `--kind text --supplement FILE` for a page with no usable OCR passages. Require full-page evidence, a reason and a nonempty UTF-8 transcript. Store the relative transcript path, its digest and the image, page and raw identities in the decision.
- [ ] Distinguish a verified transcription from completed translation. Allow ledger preparation from the transcript once visual evidence is valid. During inventory audit, require the exact file in `supplements` and reconcile its paragraphs like other text. Keep the page incomplete until covered. Require the linked original in the fidelity packet, including supplement-only batches.
- [ ] Invalidate the decision on source or transcript changes. When OCR later recovers passages, require reconciliation to avoid double counting. Keep blank and illustration handling intact. Align cached screening with the new disposition.
- [ ] Run the full synthetic path from zero OCR lines through review, publication and verified EPUB. Negative cases include an absent or empty transcript, missing binding, incorrect screenshot, uncovered paragraph, changed evidence and an OCR rerun with a recovered line.

## 6. Verify the selected reader and page changes

**Files** — `capture_pages.py`, `windows_reader.py`, `references/capture.md`, `references/brave-reader.json`. Add `tests/test_counter_capture.py` with a fake reader, fake accessibility nodes and a controlled clock. Keep automated tests independent of a live desktop.

- [ ] **C1, setup.** Validate `window_size` as two positive integers and use the same geometry check before sample, automatic and explicit-index counter capture. Support a one-frame sample with the bundled titleless Brave profile through explicit automatic selection. Retain title matching for manual profiles. Sample must use the pointer guard and never send a key. Reject the 200 × 120 fixture under a 2578 × 1398 profile before writing.
- [ ] **C3, identity.** Recompute the active document fingerprint during automatic counter reads, including the final check before saving and the check before turning. Keep the expected identity separate from the latest observation. Stop on a confirmed change even if title, handle and total are unchanged. Retry transient unavailability within the existing deadline without turning. Keep the explicit-index path for unstable addresses. Persist only the fingerprint.
- [ ] **C2, ambiguous spreads.** Compare each configured page crop independently of label regions. Record changed slots on new rows. Flag an unchanged nonblank half on a two-position advance for visual review before logical indexing. Keep counter completion distinct from logical-page clearance. Do not reject legitimate blank halves, require a universal two-slot change or send another turn to resolve uncertainty. Derive comparisons from existing images when resuming older logs.
- [ ] Test cover start, one- and two-position turns, unchanged frames, legitimate blanks, a delayed half, multiple counters, total changes, unexpected jumps, identity switches, focus loss, interrupted save and manual navigation during save. Assert exact key counts, committed row counts, valid resume from both permitted positions and zero turns on completed resume.
- [ ] Add deterministic `TesseractLabels` vote tests for a correct first read, empty reads, repeated wrong values, disagreement resolved by two expected readings and timeouts. Keep numerical label verification separate from counter-based navigation.

**Release evidence** — The original C cases were simulations. For a live compatibility claim, run a short authorized reader pilot with a sample, a spread and an interrupted resume. Check the actual saved frames. Record the browser and layout used or explicitly report that live verification was unavailable.

## 7. Tighten EPUB and language checks

**Files** — `validate.py`, `build_epub.py`, `epub_preview.py`, `editorial.py`. Tests in `tests/test_workflow.py`, `tests/test_improvements.py` and `tests/test_editorial.py`.

- [ ] **E4, unexpected visible content.** For this builder’s XHTML, require exactly one body and the expected section as its sole element. Reject non-whitespace container text, unexpected element tails and additional children in headings, paragraphs, figures, images, captions, scene breaks and the preview endpoint. Preserve indentation whitespace and exact paragraph content. Test an extra body paragraph, injected tail text and nested figure text against unchanged, pretty-printed, RTL, figure-only and partial books. Verify a bad staged book cannot replace a good destination.
- [ ] **E9, glossary boundaries.** Keep existing within-block rules. Inspect adjacent continuous source blocks for configured terms or aliases split at their join. Compare the corresponding Chinese span and emit a deduplicated advisory with both locators. Respect intentional breaks, section boundaries and explicit exceptions. Keep this advisory nonblocking until false positives have been measured. Test the same split and merged Japanese name, allowed and forbidden renderings, an ordinary boundary and an intentional scene break.
- [ ] **E10, optional reader.** After discovering a capable reader, check Pillow before creating output or rendering. Return an actionable unavailable result if absent. Test missing Pillow with a mocked capable reader, missing reader, unsupported CLI, successful decode and an unreadable PNG. Verify that unavailable preview leaves no new render files and core EPUB export works with site packages disabled.

## 8. Measure performance and simplify the skill

### Inventory performance

- [ ] Precompute membership sets once per ordered sequence. Keep lists for ordering and counters for multiplicity. Cache resolved paths by owning directory and reference string inside a single `audit` invocation. Retain project-boundary checks. Discard the cache after every audit.
- [ ] Benchmark the completed correctness changes with and without the optimization on the same data. The original scripts patch a specific source fragment in memory. Adapt the harness to compare the two revisions or implementations directly once that fragment changes.
- [ ] Use 220 synthetic maps, 44 batches and 3,512 passages plus the supplement sizes 500, 1,750, 3,512 and 7,024. Verify identical findings on valid, duplicate, missing, reordered, mixed-error and skipped-reference cases before comparing speed. Rotate order and report at least three timings and the median. Include an edit and a project move between calls to catch cache leakage.
- [ ] The baseline local median was 2,232.6 ms and the prototype reached 440.7 ms on the map fixture. Treat these as comparison data. Keep the optimization only if findings match and the improvement repeats. Avoid an absolute wall-clock assertion in CI.

### Instructions and examples

- [ ] Route `SKILL.md` by requested stop point. Capture and OCR need scope and output details. Ask for Chinese convention and editorial rules when translation or editorial work starts. Retain original-image review, fidelity review and separate checkpoints.
- [ ] Put batch-sizing guidance in one place, use `<skill-dir>/scripts/` consistently, and move optional metrics to the evaluation section. Update `README.md` to distinguish Pillow, `comtypes` for counters, Tesseract for printed labels and the optional reader dependencies.
- [ ] Provide complete runnable screenshot and text-only examples in `references/checkpoints-and-review.md`. Exercise the examples with synthetic input, including both a preview and a finished book. Update capture, ingestion, fidelity and EPUB guides with the new recovery commands and compatibility behavior.
- [ ] Record measured test counts, skips, environment, timings and manual limits in `VALIDATION.md`. Keep historical trials dated. Avoid generalizing the three-line OCR pilot into an accuracy estimate.

## Release checklist and rollback

Run from the repository root after each change. Use the full environment for the primary run. The second run exercises the standard-library path and is expected to skip optional image modules.

```powershell
python -B -m unittest discover -s tests -v
python -B -S -m unittest discover -s tests -v
git diff --check
```

- [ ] Validate the skill with the installed skill-creator `scripts/quick_validate.py` against `document-translation/`. Check every reference and command example from an installed copy outside the repository root.
- [ ] Rerun the authored Japanese image pilot with cached NDLOCR weights, including a cache resume, strict preparation, fidelity publication, EPUBCheck and a visually checked Sumatra render where available. Compare source and target text and figure bytes with the fixture.
- [ ] Independently run a two-file text preview, move the project, resume, finish and validate. Append a paragraph and verify that the new bound inventory withdraws full completeness. Recheck the unbound compatibility behavior separately.
- [ ] Record an expected and actual result for all 21 case IDs. The old probes print observations and some assume a vulnerable operation succeeds. Convert them into assertions before using them as a release check. A zero exit from the old harness is insufficient.
- [ ] Test migration on disposable copies of a legacy text project, an old screenshot draft and an already reviewed project. Confirm unchanged files remain reusable. Keep backups of the original manifest, maps, reviews, captures, raw OCR and assets together.
- [ ] If a release misclassifies existing work, stop publication and restore the prior tool version with its matching pre-migration project snapshot. Preserve new work separately for reconciliation. Do not run older readers against newly introduced review dispositions or bypass a failed check by removing a receipt, editing a stored hash or weakening the review flag.
