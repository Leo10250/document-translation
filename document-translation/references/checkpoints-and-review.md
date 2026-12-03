# Checkpoints and review

## Make progress durable

Use the user's authorized output directory. Resolve and probe the actual destination with a small UTF-8 write, readback, and same-directory replace before a fresh run, after switching hosts, or when permissions change. If the probe fails, report the failing path and operation. Select a permitted working directory or resume in the correct workspace, then repeat the probe before drafting there.

Save raw source or capture references, OCR, reviewed text, terminology, and a checkpoint locally. Keep a short glossary with source term, target rendering, status, and context or evidence. Reuse applicable entries across volumes. Write source and translated blocks in new batch files. Read and validate them before atomically replacing the manifest with the new checkpoint. Leave previous accepted files intact until the manifest points at the replacement. A staged file without a manifest entry is recoverable draft material. Use a single writer for checkpoint updates.

Recheck the last accepted and first new passages at every resume, and when joining captures with different layouts. Save source boundaries at a paragraph, scene, or section break. Canonical units may cover several pages or split one page. Use the exact source anchor for a split or a join. Keep the original label for lookup. Mark capture, OCR, translation review, export validation, and delivery as separate milestones.

Preserve an existing project's validated contract when resuming it. Confirm its scope and next anchor, run the project's validator, and continue with its existing format and build tools. The optional manifest below is for new projects and deliberate migrations. If migrating, compare source order, reviewed text, and figure placement against a known-good export before switching.

## Prepare and validate numbered prose

Use `scripts/translation_batch.py` for a scene or text unit with normalized source maps or accessible UTF-8 source files. Supply them in verified reading order. Resolve source-map paths from an OCR report relative to that report. The helper also recognizes a normalized TXT projection's adjacent source-map JSON; native OCR TXT/JSON is not translation input. Resolve flagged source lines before preparing them, or select a verified subset using `--first-block` and `--last-block`.

```text
python -B <skill-dir>/scripts/translation_batch.py prepare <ledger.json> --unit chapter-1 <first-source-map.json> <second-source-map.json>
python -B <skill-dir>/scripts/translation_batch.py commit <ledger.json> <translation.txt> <reviewed-batch.json>
```

Keep the ledger with the project and copy the exact `!batch` line from the preview into the translation response. Put each short ID on its own line as shown below. List all IDs in order. Use a range for a merge and separate target paragraphs with a blank line for a split. Use `!skip <reason>` for a verified source artifact such as a running header. Resolve unclear prose during review.

```text
!batch <copy the value from prepare>

[001-002]
A translation of two adjacent source passages.

[003]
A first target paragraph.

A second target paragraph.

[004]
!skip Repeated running header
```

Preparation preserves the selected source text and locator for each short ID. Page-end hints prompt review of a possible continuation. Commit checks that every selected passage is covered once and in order, then saves one text unit in the existing portable batch format with a coverage record. Identical retries reuse existing output. The agent checks meaning, voice, OCR readings, and actual source scope. Use the existing project validation and checkpoint step to accept the staged batch. Place any in-scope figures and scene breaks using the existing project format.

Prepared passages reference stable source IDs and revision digests. Commit rereads current source revisions and rejects a stale pending ledger. Accepted text blocks keep one `source_refs` entry per source passage; paths are relative to the accepted batch file, including when it lives in a reviewed subdirectory. Accessible text inputs use paragraph-content revisions. Source maps additionally retain original-image evidence. Keep these dependencies with the project when moving it.

A verified source correction retains accepted Chinese text but makes affected block references stale. `validate.py` reports their unit/block IDs under `source_review_required` and exits unsuccessfully; the EPUB builder blocks export, including partial export. Unaffected blocks remain current. Prepare corrected passages in a new ledger, review the existing Chinese against the corrected Japanese, and stage a replacement batch under a new filename before atomically updating the manifest. Do not advance the checkpoint or bypass the revision check by editing digests. Legacy accepted files without source references remain supported, but cannot claim automatic source-revision verification.

For precise evidence lookup, use `inspect_source.py show <ledger.json> --block 002`; see [ingest-and-ocr.md](ingest-and-ocr.md) for correction and illustration review commands.

## Portable manifest, version 1

Use UTF-8 JSON for these optional helpers. Save paths relative to the manifest directory using forward slashes. All listed batch files represent reviewed, accepted work.

```json
{
  "schema_version": 1,
  "document": {
    "id": "river-notes",
    "title": "河流笔记",
    "source_language": "ja",
    "target_language": "zh-Hans",
    "direction": "ltr",
    "page_progression": "default",
    "toc_label": "目录",
    "partial_label": "部分译文",
    "inventory_complete": true
  },
  "units": [
    {"id": "u01", "kind": "text", "locator": "p. 1 through the section break"},
    {"id": "u02", "kind": "illustration", "locator": "unnumbered plate after p. 1"},
    {"id": "u03", "kind": "blank", "locator": "blank verso following the plate"}
  ],
  "figures": [
    {"id": "river", "unit": "u02", "path": "images/river.png", "alt": "两山之间的河流"}
  ],
  "batches": [
    {"id": "batch-01", "section": "chapter-1", "title": "河流", "path": "reviewed/01.json"}
  ]
}
```

The file `reviewed/01.json` would contain:

```json
{
  "units": [
    {
      "id": "u01",
      "blocks": [
        {"source": ["一晩で川の水位が上がった。"], "target": ["一夜之间，河水涨了起来。"]}
      ]
    },
    {"id": "u02", "blocks": [{"figure": "river"}]},
    {"id": "u03", "blocks": []}
  ]
}
```

- Use identifiers composed of ASCII letters, digits, hyphens, or underscores. IDs are case-insensitively unique within an inventory. Use a stable document ID unique to the edition. Include an optional `author`. Set language tags, direction, and localized export labels for the target. Direction defaults to `ltr` and page progression to `default`.
- Set `inventory_complete` after checking the entire expected source scope through its terminal anchor, including blanks, figures, and any in-scope front or back matter. List expected units even when a capture or translation is pending. Add newly discovered units in the right position before accepting more reviewed batches. Store layout and exact anchor details in the locator or in referenced project notes. Machine checks operate on the declared inventory, so verify the source evidence before marking it complete.
- List batches in reading order, covering a continuous prefix of inventory units. When several batches share a section, reuse its ID and title, then append the next batch. An accepted text unit needs at least one aligned block. Source and target paragraphs within a block can differ in count. Use `{"break": true}` to preserve an intentional scene or section break. Use one `{"figure": "id"}` in its owning unit, at its precise position.
- Illustration-only units consist of their figure blocks. Use an inline figure in a text unit when it belongs inside the prose. Use an illustration-only unit and section for a standalone plate, cover, or part divider. Include meaningful `alt`, optional translated `caption` as an array of paragraphs, and optionally `"cover": true` on one figure. Intentional blanks have empty blocks and contribute to coverage. Reflowable exports may omit a physical blank page.
- Run validation after appending a batch to a staged manifest. When resuming, validation reports the first uncovered unit or confirms complete declared coverage. If all known units are covered and the inventory remains open, confirm remaining source scope. Record unresolved text outside the accepted prefix until reviewed.

## Review language and layout

Preserve meaning, chronology, register, point of view, ambiguity, and the author's intentional breaks. Adapt the target for its audience when phrasing or paragraphing needs to change. Check every required block against a source locator, compare chapter joins, and track artwork positions within the prose. Report verified scope and any unresolved source issue, separately from whether the artifact was delivered.
