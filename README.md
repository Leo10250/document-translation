# Document Translation

A portable [Agent Skill](https://agentskills.io/specification) for Japanese-to-Chinese books, light novels, and supported document layouts. It pairs original pages with NDLOCR-Lite v2 text to draft the Chinese, then reviews every translated passage against the original screenshots before building a reflowable EPUB.

Import the [document-translation](document-translation/) directory using your agent's installation method, or ask it to read [SKILL.md](document-translation/SKILL.md). Provide the source/project directory, requested scope, Simplified or Traditional Chinese convention, and deliverable. Individual capture, OCR, translation, review, and export requests are supported.

> Use document-translation to OCR these Japanese screenshots. Preserve illustration candidates and source locators. Stop before translation.

| Stage | Requirements |
| --- | --- |
| [Live capture](document-translation/references/capture.md) | Windows, Python 3.10+, Pillow, `comtypes` for Brave counters, Tesseract for printed numbers |
| [Image OCR and source review](document-translation/references/ingest-and-ocr.md) | Python 3.11+, Pillow, NDLOCR-Lite 2.0.0 in the selected environment for inference |
| [Image-backed translation](document-translation/references/checkpoints-and-review.md) | Access to original-resolution logical pages and their ordered source-map passages |
| [Comprehensive fidelity review](document-translation/references/fidelity-review.md) | Required for screenshot-backed translation after drafting, with a separate reviewed checkpoint |
| [Numbered batches](document-translation/references/checkpoints-and-review.md) | Python 3.10+ standard library; current source maps or accessible UTF-8 text |
| [EPUB export](document-translation/references/epub.md) | Python 3.10+ standard library and retained source revisions |
| Native EPUB preview | Optional SumatraPDF console reader and Pillow |

Install OCR in an isolated Python environment: `python -m pip install ndlocr-lite==2.0.0 Pillow`. Use the runner's `--python` option to select that environment. The official CLI downloads missing default weights on first OCR execution; subsequent runs reuse its model cache. CPU is the baseline. This skill adds no GPU requirement or alternative document OCR engine.

For image-backed translation, read the images and ordered Japanese together, draft the Chinese, and save evidence-backed source and artwork decisions. Prepare the numbered ledger from the corrected maps and reconcile the draft to its current references before checkpointing it. Publish the separate fidelity-reviewed checkpoint before delivering any screenshot-backed translation. Accessible UTF-8 text can go directly to numbered preparation. Image and UTF-8 text inventories reconcile accepted references with known passages and artwork. Legacy project manifests remain usable and explicitly unbound. Native reader checks prefer the optional SumatraPDF CLI (3.7+ builds with console support).

For vertical Japanese novels, check the [screening options](document-translation/references/ingest-and-ocr.md#targeted-evidence-and-persistent-review) and [draft through column and page breaks](document-translation/references/checkpoints-and-review.md#review-language-and-layout). For Chinese light novels, give third-person narration a natural written cadence. Let dialogue, inner thoughts and first-person comedy reflect the speaker. A short `register` note in the [editorial profile](document-translation/references/checkpoints-and-review.md#glossary-and-punctuation-checks) can carry the reader's preferred examples across batches.

The [scene workflow](document-translation/references/checkpoints-and-review.md#bundle-a-scene) brings ordered Japanese, a short guide and the paths to original-resolution pages into one tool call. With Pillow, `--bundle pages --compact-margins` can shorten identical white margin columns on display copies. Use `--rows` on numbered preparation and commit for shorter responses. Both response formats keep the same source references, paragraphs and verified scene breaks.

The [fidelity review](document-translation/references/fidelity-review.md) keeps examples on the Chinese side so the reviewer reads the originals first. `stage --proof` checks proposed edits and shows the continuous Chinese before saving a receipt. Add `--paired` to see the original Japanese for the edited groups after the Chinese. Confirm that the changes read well together, then stage and publish. See the [timings and blind readings](VALIDATION.md#dialogue-review-and-final-comparison) for vertical novels and short horizontal excerpts.

Run the cached source screen on upcoming maps. Its short-column and repetition warnings guide reading, and the original pixels establish the wording. Detector confidence does not measure transcription accuracy. See [validation results and known limits](VALIDATION.md).

Run the synthetic regressions:

```text
python -B -m unittest discover -s tests -v
```

Install Pillow to exercise the image/capture tests; those modules are skipped when Pillow is unavailable. Ordinary tests need no OCR weights, GPU, network, or book material. Keep project screenshots, OCR, translations, and exported books outside this repository.
