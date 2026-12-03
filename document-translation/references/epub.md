# Reflowable EPUB

Use reviewed source units in their verified order. Preserve chapter and part titles, section breaks, and illustrations at their story anchors. Keep a spread together if it is one composition. Match the target's language and reading direction. Use captions outside images when appropriate. Leave reading text reflowable so the reader can change the font and screen size.

For new projects use Japanese source language and the chosen Chinese writing convention, such as `zh-Hans` or `zh-Hant`, with localized navigation labels. Preserve existing compatible manifests rather than forcing migration. Keep source maps and original captures referenced by new tracked batches: stale or missing source revisions block export until affected translations are reviewed. A partial-export flag does not override stale-source checks.

## Optional helpers

The scripts use Python 3.10+ and its standard library. Pass the actual manifest path from any working directory.

```text
python <skill-dir>/scripts/validate.py <project-dir>/manifest.json
python <skill-dir>/scripts/build_epub.py <project-dir>/manifest.json <output-dir>/book.epub
python <skill-dir>/scripts/validate.py <project-dir>/manifest.json --epub <output-dir>/book.epub --require-complete
```

For a preview, use `--allow-partial` on the build command and give the output a distinct name. A partial build identifies the last accepted source locator in the EPUB. The builder stages and verifies the EPUB before replacing the destination. The verifier checks declared coverage, then compares packaged text, order, figures, and navigation with the reviewed files. When validating a prior preview after the project has advanced, use the manifest snapshot from that preview.

The built-in renderer handles plain reflowable paragraphs, section headings, scene breaks, and JPEG, PNG, and GIF artwork. The built-in image checks cover file markers and the exact packaged bytes. Decode the images during intake or preview. Write any complex footnotes, rich tables, emphasis-heavy text, or fixed layouts with an exporter suited to those structures. Use the project's validator for its own EPUB format.

## Reader checks

Run [EPUBCheck](https://www.w3.org/publishing/epubcheck/) if available for conformance. Open the EPUB in a reader when possible and test the contents links, changing font size, the first and last text blocks, and a spread or inline illustration. Record which checks actually ran. A local build, reader import, and delivery have independent outcomes. Retain original inputs and keep temporary copies needed for validation until the full export passes.
