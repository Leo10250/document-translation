# Reflowable EPUB

Use reviewed source units in their verified order. Preserve chapter and part titles, section breaks, and illustrations at their story anchors. Keep a spread together if it is one composition. Match the target's language and reading direction. Use captions outside images when appropriate. Leave reading text reflowable so the reader can change the font and screen size.

For new projects use Japanese source language and the chosen Chinese writing convention, such as `zh-Hans` or `zh-Hant`, with localized navigation labels. Use the project’s [editorial profile](checkpoints-and-review.md#glossary-and-punctuation-checks). Add its path to a working copy of an older manifest before export. Keep source maps and original captures referenced by new tracked batches: stale or missing source revisions block export until affected translations are reviewed. A partial-export flag does not override stale-source checks.

For screenshot-backed translation, use the separately published [fidelity-reviewed manifest](fidelity-review.md). With `document.fidelity_review_required` set to `true`, every exported text batch needs a current review receipt, including batches that needed no changes. Keep each receipt beside its prepared `source.json` so export can validate that every source group and screenshot was recorded. The same check applies to partial EPUBs. Both full and partial EPUBs also require resolution of blocking editorial findings.

## Optional helpers

The scripts use Python 3.10+ and its standard library. Pass the actual manifest path from any working directory. The example uses the published fidelity-reviewed manifest for a screenshot-backed project.

```text
python <skill-dir>/scripts/validate.py <project-dir>/manifest.reviewed.json
python <skill-dir>/scripts/build_epub.py <project-dir>/manifest.reviewed.json <output-dir>/book.epub
python <skill-dir>/scripts/validate.py <project-dir>/manifest.reviewed.json --epub <output-dir>/book.epub --require-complete
```

For a preview, use `--allow-partial` on the build command and give the output a distinct name. A partial build identifies the last accepted source locator in the EPUB. The builder stages and verifies the EPUB before replacing the destination. The verifier checks declared coverage, then compares packaged text, order, figures, and navigation with the reviewed files. When validating a prior preview after the project has advanced, use the manifest snapshot from that preview.

The built-in renderer handles plain reflowable paragraphs, section headings, scene breaks, and JPEG, PNG, and GIF artwork. The built-in image checks cover file markers and the exact packaged bytes. Decode the images during intake or preview. Write any complex footnotes, rich tables, emphasis-heavy text, or fixed layouts with an exporter suited to those structures. Use the project's validator for its own EPUB format.

A batch/section may explicitly set `show_heading: false` only when that section contains solely one figure, including a cover or inner illustration. Its navigation title and figure caption remain present. Use a separate illustration unit/section where necessary; meaningful source headings and front matter stay in their own reviewed blocks. This can avoid a synthetic title-only page or a duplicated image fragment before a tall illustration in a reader. Confirm the actual render; existing sections retain their headings by default.

## Reader checks

Run [EPUBCheck](https://www.w3.org/publishing/epubcheck/) if available for conformance. Prefer SumatraPDF's CLI tools (3.7+ builds with console support) for native EPUB metadata, table-of-contents and rendering checks. Probe the installed capabilities rather than assuming support from the version number. Inspect rendered images of the first and last text blocks, a spread or inline illustration, and representative dialogue/page joins. Record which checks actually ran. A local build, native reader render, visual inspection and delivery have independent outcomes. Retain original inputs and keep temporary copies needed for validation until the full export passes.

Use the existing optional `epub_preview.py` helper before considering GUI automation. It discovers `sumatrapdf-tool.exe` from `--reader`, PATH, or documented Windows install locations and probes `info`, `toc` and `render` support:

```text
python -B <skill-dir>/scripts/epub_preview.py <book.epub> <empty-preview-directory> --pages 1,2,5 --dpi 96
```

Pass `--reader <path-to-sumatrapdf-tool.exe>` when automatic discovery misses an installed tool. The optional renderer needs Pillow to verify and decode the PNGs. The helper saves reader metadata, navigation, decoded PNG renders, input/reader hashes and a report. Missing/unsupported CLI tools leave normal export usable; report that native preview was unavailable.

Inspect the returned images and record that inspection separately; rendering alone leaves visual inspection pending. CLI TOC output confirms navigation metadata, while the EPUB verifier checks packaged link targets; neither proves interactive link activation. DPI changes raster resolution, not font size or viewport reflow. Record unsupported interactive contents/font-size checks as unperformed. Reserve the GUI for an explicit user request or a specific unresolved issue requiring a capability absent from the CLI; routine EPUB preview does not require requesting or launching the app.
