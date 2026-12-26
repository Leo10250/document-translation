# Checkpoints and review

## Make progress durable

Use the user's authorized output directory. Resolve and probe the actual destination with a small UTF-8 write, readback, and same-directory replace before a fresh run, after switching hosts, or when permissions change. If the probe fails, report the failing path and operation. Select a permitted working directory or resume in the correct workspace, then repeat the probe before drafting there.

Save raw source or capture references, OCR, reviewed text, terminology, and a checkpoint locally. Keep a short glossary with source term, target rendering, status, and context or evidence. Reuse applicable entries across volumes. Write source and translated blocks in new batch files. Read and validate them before atomically replacing the manifest with the new checkpoint. Leave previous accepted files intact until the manifest points at the replacement. A staged file without a manifest entry is recoverable draft material. Use a single writer for checkpoint updates.

On resume, reopen the saved work files and validate the accepted prefix. Reconcile any staged but unpublished batch before drafting again. Read the last accepted Japanese and Chinese and the first new passage at its exact source anchor. Save a short note where speaker, voice, an unresolved reference, or continuity needs carrying forward. Reuse valid screen results, source decisions and image evidence. Reopen a prior image for an unresolved reading, changed source identity, stale evidence or a disputed join. Mark capture, OCR, translation review, export validation, and delivery as separate milestones.

Preserve an existing project's validated contract when resuming it. Confirm its scope and next anchor, run the project's validator, and continue with its existing format and build tools. The optional manifest below is for new projects and deliberate migrations. If migrating, compare source order, reviewed text, and figure placement against a known-good export before switching.

For routine checks of the portable manifest, run `python -B <skill-dir>/scripts/validate.py MANIFEST --summary`. It runs full validation and shows progress, the first uncovered reference, counts and first findings. Check `first_uncovered_source` even when `next_unit` is empty. Omit `--summary` to save the full report locally and query relevant issues by unit or source. Use `--require-complete` for a finished book.

## Prepare and validate numbered prose

For an image-backed batch, assemble consecutive original-resolution logical pages and their ordered current source-map passages with stable IDs and dispositions. Include structural issues, [screen warnings](ingest-and-ocr.md#targeted-evidence-and-persistent-review), and figure candidates. Supply the chapter, exact start anchor and tentative end anchor, relevant glossary entries, a short adjacent excerpt of accepted Japanese and Chinese, and any continuity decisions that bear on the passage.

Start around four to five pages for chapters of any length. Shorten the batch for dense artwork, small print, complex layout or limited context. Extend to a natural stopping point when practical. Read the images and passages together while drafting, and save consequential OCR repairs, verified source supplements and artwork decisions as you go. Reading can begin from the maps even if unresolved structural issues prevent ledger preparation. Hold the affected material until the source content and order can be established.

### Bundle a scene

For reviewed source maps, use the following from the project directory. Supply the maps in reading order. `context.json` is optional, for example a short chapter anchor or preceding exchange. A manual `glossary` there takes precedence over automatic term selection.

```text
python -B <skill-dir>/scripts/translation_batch.py prepare ch01b01.json --unit ch01b01 --rows --editorial-profile editorial.json --context context.json --bundle pages --compact-margins ocr/source/p00014.json ocr/source/p00015.json
python -B <skill-dir>/scripts/translation_batch.py commit ch01b01.json ch01b01.txt drafts/ch01b01.json --rows
```

Both translation and [review](fidelity-review.md#review-a-source-linked-draft-batch) `prepare --bundle pages` return UTF-8 JSON. Parse it inside the tool that opens images. In one request show `guide` once per role, `text` for this scene and every image at its native resolution in `images` order. The paths are absolute. When handing off work, save the JSON locally and supply only the relevant bundle, working directory and script path. Keep the packet files, complete pages and hashes on disk. If a tool truncates the response, split the display at page boundaries and check the join.

For ordinary vertical prose `--compact-margins` shortens repeated white side margins in display copies only. It keeps the outer four pixels on each side, all distinct columns and all interior spacing. `margins` lists the original page and omitted counts by page ID. Use the full pages for art, spatially meaningful margins, geometry, disputed readings and evidence. Omit the flag for the complete display. Bundles require Pillow.

Check any wide column gap flagged in the bundle against the image. The drafting view gives the next numbered alias and the review view gives the passage ID. Look for missing print or art before marking a scene break. If the batch starts at a gap, check whether the preceding batch already covered a divider. The hint uses regular spacing within one page and can miss breaks at page turns.

Write and check the scene together when possible. With `--rows` the response starts with the exact `!batch` line and uses `001 译文`, `002-003 合译`, `+ 另起一段`, `004 !break 下一场` or `005 !skip 重复页眉`. See the [drafting guide](draft-scene.md). Use the same flag on commit. Fix a failed row in the saved response and retry. The two formats produce the same checked blocks.

While editing, `translation_batch.py check LEDGER RESPONSE --rows` checks coverage and source revisions without writing a batch. A finished response can go straight to `commit`, which repeats those checks and stages a draft. Use a new output path for changed drafts. Reopen the staged file and validate the candidate manifest before atomic publication.

### Bracketed text and manual preparation

Prepare the acceptance ledger after applying source decisions. Supply current source maps or accessible UTF-8 source files in verified reading order. Resolve source-map paths from an OCR report relative to that report. The helper also recognizes a normalized TXT projection's adjacent source-map JSON. Ordinary `prepare` checks the selected source references and their review status. Screen warnings guide inspection during translation.

```text
python -B <skill-dir>/scripts/translation_batch.py prepare <ledger.json> --unit ch01b01 --compact --editorial-profile editorial.json <first-source-map.json> <second-source-map.json>
python -B <skill-dir>/scripts/translation_batch.py commit <ledger.json> <translation.txt> <reviewed-batch.json>
```

`--compact` prints each filename and starting block once, retaining every alias, passage and boundary warning. Keep the full ledger on disk. Use `--first-block` and `--last-block` to bound the first and last files. Resolve positions after corrections. Check the draft against current ranges, text, revisions and order. Revisit changes in meaning or context before copying the exact `!batch` line.

The optional `--editorial-profile` adds context lines for the project's `register` and matching glossary terms. It checks the selected text across column and page breaks, includes aliases and groups preferred spellings and alternatives by verification status. Supply any additional context for an implicit name or a reading lost in OCR. Keep the `@` lines out of the translation. They leave the ledger and `!batch` line unchanged.

Between katakana characters OCR may alternate `＝` and `=`. When the glossary contains only the other width, the draft and review views suggest the full name as provisional. Explicit spellings and aliases take precedence. Add verified variants to `source_aliases` to enforce them during validation.

Stable page/line IDs identify evidence. Aliases belong to this ledger. List aliases in order on their own lines. Use a range for a merge, blank lines between target paragraphs and `!skip <reason>` for a verified artifact such as a running header.

Check unusually wide gaps between columns against the page. Recover missed print first. For a printed scene break made with whitespace, put `!break` directly below the heading of the first translated group after the gap. This inserts a separate break block without consuming an alias. The EPUB renders it as a short horizontal rule. Preserve a printed symbol with its own source reference.

```text
!batch <copy the value from prepare>

[001-002]
A translation of two adjacent source passages.

[003]
!break
A first target paragraph.

A second target paragraph.

[004]
!skip Repeated running header
```

Commit checks that every selected passage is covered once and in order, then stages one text unit with a coverage record. Identical retries reuse existing output. Place figures using the existing project format. Reopen the staged file and validate a candidate manifest before atomically publishing it through the single writer. Only publication advances the checkpoint.

End at a coherent passage or defer a trailing column into the next batch. For example, accept `ch01b01` through `p00015-l0022` and start `ch01b02` at `p00015-l0023`. Carry the deferred column's stable ID, visually checked Japanese and preceding context into the next batch. Accept the deferred material exactly once. Give the batches distinct IDs and the same manifest section and title so they assemble into one chapter.

The ledger's `next_anchor` identifies the next block within the last input file or asks for the next file when selection reaches the end. Confirm the exact incoming anchor before resuming. Boundary warnings surface possible continuations and commit flags consecutive dialogue separated by only one newline. Record intentional cuts and use blank lines for separate target paragraphs.

Prepared passages reference stable source IDs and revision digests. Commit rereads current source revisions and rejects a stale pending ledger. Accepted text blocks keep one `source_refs` entry per source passage; paths are relative to the accepted batch file, including when it lives in a reviewed subdirectory. Accessible text inputs use paragraph-content revisions. Source maps additionally retain original-image evidence. Keep these dependencies with the project when moving it.

A verified source correction retains accepted Chinese text but makes affected block references stale. `validate.py` reports their unit/block IDs under `source_review_required` and exits unsuccessfully; the EPUB builder blocks export, including partial export. Unaffected blocks remain current. Prepare corrected passages in a new ledger, review the existing Chinese against the corrected Japanese, and stage a replacement batch under a new filename before atomically updating the manifest. Do not advance the checkpoint or bypass the revision check by editing digests. Legacy accepted files without source references remain supported, but cannot claim automatic source-revision verification.

For precise evidence lookup, use `inspect_source.py show <ledger.json> --block 002`; see [ingest-and-ocr.md](ingest-and-ocr.md) for correction and illustration review commands.

## Portable manifest, version 1

Use UTF-8 JSON for these optional helpers. Save paths relative to the manifest directory using forward slashes. Listed batch files have passed source and coverage checks. For screenshot-backed projects they are draft checkpoints until [fidelity review](fidelity-review.md) is published. The example below is a one-batch screenshot draft. Create the capture index and source map with the ingestion guide, then use the numbered commands above to create the batch. Set `document.fidelity_review_required` to `true` for these projects. Keep each published receipt and its prepared `source.json` together in the project.

```json
{
  "schema_version": 1,
  "editorial_profile": "editorial.json",
  "document": {
    "id": "river-notes",
    "title": "河流笔记",
    "source_language": "ja",
    "target_language": "zh-Hans",
    "direction": "ltr",
    "page_progression": "default",
    "toc_label": "目录",
    "partial_label": "部分译文",
    "inventory_complete": true,
    "fidelity_review_required": true
  },
  "source_inventory": {
    "index": "capture-index.json",
    "maps": ["ocr/source/p00001.json"],
    "complete": true
  },
  "units": [
    {"id": "u01", "kind": "text", "locator": "p. 1 through the section break"}
  ],
  "batches": [
    {"id": "batch-01", "section": "chapter-1", "title": "河流", "path": "reviewed/01.json"}
  ]
}
```

Select `--unit u01` when preparing the ledger. Keep the generated `source_refs` and `coverage` in `reviewed/01.json`. Publish the review to a distinct manifest before building. A preview from this manifest uses the same fidelity requirements.

- Use identifiers composed of ASCII letters, digits, hyphens, or underscores. IDs are case-insensitively unique within an inventory. Use a stable document ID unique to the edition. Include an optional `author`. Set language tags, direction, and localized export labels for the target. Direction defaults to `ltr` and page progression to `default`.
- Set `inventory_complete` after checking the entire expected source scope through its terminal anchor, including blanks, figures, and any in-scope front or back matter. List expected units even when a capture or translation is pending. Add newly discovered units in the right position before accepting more reviewed batches. Store layout and exact anchor details in the locator or in referenced project notes. Machine checks operate on the declared inventory, so verify the source evidence before marking it complete.
- List batches in reading order, covering a continuous prefix of inventory units. When several batches share a section, reuse its ID and title, then append the next batch. An accepted text unit needs at least one aligned block. Source and target paragraphs within a block can differ in count. Use `{"break": true}` to preserve an intentional scene or section break. Use one `{"figure": "id"}` in its owning unit, at its precise position.
- Illustration-only units consist of their figure blocks. Use an inline figure in a text unit when it belongs inside the prose. Use an illustration-only unit and section for a standalone plate, cover, or part divider. Include meaningful `alt`, optional translated `caption` as an array of paragraphs, and optionally `"cover": true` on one figure. Intentional blanks have empty blocks and contribute to coverage. Reflowable exports may omit a physical blank page.
- Run validation after appending a batch to a staged manifest. When resuming, validation reports the first uncovered unit or confirms complete declared coverage. If all known units are covered and the inventory remains open, confirm remaining source scope. Record unresolved text outside the accepted prefix until reviewed.

## Source-wide inventory for new tracked projects

In addition to translation units, bind the manifest to its actual captured source scope:

```json
"source_inventory": {
  "index": "capture-index.json",
  "maps": ["ocr/source/p00012.json", "ocr/source/p00013.json"],
  "supplements": ["manual-source/verified-map-labels.txt"],
  "complete": true
}
```

List every logical page map in the bound index, including reviewed blanks/art, and each complete manually transcribed UTF-8 supplement. Set `complete` only after verifying the source terminal anchor. Keep all these paths inside the project. An accepted manifest figure also needs `source_ref: {"file": "ocr/source/p00012.json", "figure": "fig-native-id"}` linking it to accepted source artwork. A spread represented in multiple maps is packaged once.

The audit derives coverage from actual accepted block references and explicit reasoned skip references, then reconciles `coverage.locations`. Missing known passages/pages, unfinished source scope, and missing accepted art prevent a full-completeness claim. Duplicates, wrong reading order, forged declarations, changed source text, mismatched pixels, or changed artwork bytes block even partial export. Legitimate merges, target paragraph splits, reviewed exclusions and manual supplements remain supported. Manually verify supplement placement and source headings/scene breaks; accounting cannot prove detection completeness or translation quality.

An accepted artwork decision binds the reviewed rectangle and the extracted PNG. A change to the rectangle requires renewed visual review, and normalization preserves the previously approved asset. If an older record has insufficient evidence to verify the saved asset on reprocessing, review it again in a working copy.

`validate.py` derives authoritative progress, source revision issues, and `source_scope` from current artifacts. Ignore stale auxiliary stage labels instead of maintaining a second state machine. `source_scope: legacy-unbound` preserves older manifests' declared-unit behavior and explicitly lacks the source-wide guarantee. Upgrade legacy projects deliberately in a separate manifest after reviewing their inventories; never rewrite accepted source digests merely to pass validation.

## Source-wide inventory for UTF-8 text

This two-file example describes a text-only preview through chapter one. Create each batch using the numbered commands above and keep an editorial profile. Record the complete requested source scope in reading order.

```json
{
  "schema_version": 1,
  "editorial_profile": "editorial.json",
  "document": {
    "id": "river-text",
    "title": "河流笔记",
    "source_language": "ja",
    "target_language": "zh-Hans",
    "toc_label": "目录",
    "partial_label": "部分译文",
    "inventory_complete": true
  },
  "source_inventory": {
    "text_files": ["source/ch01.txt", "source/ch02.txt"],
    "complete": true
  },
  "units": [
    {"id": "u01", "kind": "text", "locator": "chapter 1"},
    {"id": "u02", "kind": "text", "locator": "chapter 2"}
  ],
  "batches": [
    {"id": "batch-01", "section": "chapter-1", "title": "河流", "path": "reviewed/01.json"}
  ]
}
```

Pass `--allow-partial` when building the preview. Prepare `source/ch02.txt` with `--unit u02`, then add its batch to a new manifest snapshot before full export.

Prepare each batch from the in-scope files. A bound inventory counts every paragraph, including newly appended text. When all declared units are reviewed, look in `source_scope_issues` for uncovered paragraphs even if `next_unit` is empty. Use `--require-complete` to enforce full coverage. A valid prefix can export as a preview. If the requested excerpt ends mid-file, retain a separate copy containing just the requested source span and record its original locator. An older manifest without the binding still reports declared-unit coverage.

## Review language and layout

Use the [scene drafting guide](draft-scene.md) for column joins, speaker turns, light novel prose and the response formats. The page bundle includes this guide. Check accessible text against the Japanese. For screenshots publish the [source-first fidelity review](fidelity-review.md) before delivery. Verify joins, locators and artwork anchors. Report scope, unresolved issues and delivery status.

## Glossary and punctuation checks

Set the manifest's required top-level `"editorial_profile": "editorial.json"` to a project-relative file before drafting. Keep the same profile through handoffs. Use the series' licensed Chinese edition and anchored source passages to confirm spellings. Record the reference when approving a rendering. Carry provisional choices forward with their evidence until the concept is clear. Automated validation uses this saved profile.

For fiction, save a short optional `register` string in this profile. Describe the narrator and any contrasting voices. Include one or two reader-approved examples when available. Use relevant chapter prose to infer style from supplied references. Keep the note and any quoted passages in the local project and reuse them across batches. Use invented examples in the shared skill and tests. The note guides judgment and creates no required wording or banned phrases.

```json
{
  "schema_version": 1,
  "register": "旁白沉静，保留人物眼中的景物变化。兄妹独处时说话随意，妹妹在外人面前仍用敬语。",
  "glossary": {
    "entries": [
      {
        "source": "水位計",
        "target": "水位计",
        "status": "verified",
        "forbidden": ["水位表"],
        "evidence": "Instrument label in the sample river survey"
      }
    ]
  },
  "punctuation": {
    "ordinary_dialogue": ["「", "」"],
    "special_dialogue": ["『", "』"],
    "paired_marks": [["（", "）"], ["《", "》"]],
    "forbidden_marks": ["“", "”", "‘", "’"],
    "terminal_before_close": ["、"],
    "allow_quotes_across_paragraphs": true
  }
}
```

`validate.py` reports aligned glossary findings and punctuation locations under `editorial_issues`. A missing required verified rendering, a forbidden verified variant, or a configured punctuation violation blocks export, including partial EPUBs. Provisional findings can be reconciled without blocking. Each term can specify `source_aliases`, `allowed` renderings and `require_target: false` when a rendering may legitimately be implicit. A glossary exception is limited to an exact source and target block. Put the finding's `source` and `block_digest` plus a specific `reason` in `glossary.exceptions`. Any content edit invalidates that exception automatically. Approved spellings and quote marks are checked without automatically rewriting the translation.

Run the checks on the draft manifest before publishing fidelity receipts. Fix source-grounded problems through the normal batch or review commands. If a published target changes later, obtain an updated receipt for the affected batch. A valid profile contains a glossary entries array and configured punctuation marks. An empty entries array is appropriate when the project has no terms to track. For an older manifest, add the profile path to a working copy and keep its accepted batch files. A missing profile blocks validation and EPUB delivery, including previews.
