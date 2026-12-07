# Document Translation

A portable [Agent Skill](https://agentskills.io/specification) for Japanese-to-Chinese books, light novels, and supported document layouts. It captures or imports source pages, runs NDLOCR-Lite v2, prepares traceable Japanese passages, and builds a reflowable EPUB from reviewed Chinese translations.

Import the [document-translation](document-translation/) directory using your agent's installation method, or ask it to read [SKILL.md](document-translation/SKILL.md). Provide the source/project directory, requested scope, Simplified or Traditional Chinese convention, and deliverable. Individual capture, OCR, translation, review, and export requests are supported.

> Use document-translation to OCR these Japanese screenshots. Preserve illustration candidates and source locators. Stop before translation.

| Optional stage | Requirements |
| --- | --- |
| [Live capture](document-translation/references/capture.md) | Windows, Python 3.10+, Pillow, Tesseract numeric labels |
| [Image OCR and source review](document-translation/references/ingest-and-ocr.md) | Python 3.11+, Pillow, NDLOCR-Lite 2.0.0 in the selected environment |
| [Numbered batches](document-translation/references/checkpoints-and-review.md) | Python 3.10+ standard library; current source maps or accessible UTF-8 text |
| [EPUB export](document-translation/references/epub.md) | Python 3.10+ standard library; retained source revision dependencies for new tracked batches |

Install OCR in an isolated Python environment: `python -m pip install ndlocr-lite==2.0.0 Pillow`. Use the runner's `--python` option to select that environment. The official CLI downloads missing default weights on first OCR execution; subsequent runs reuse its model cache. CPU is the baseline. This skill adds no GPU requirement or alternative document OCR engine.

The agent normally reads numbered normalized text. Native TXT/JSON/XML and original images remain local evidence; scripts handle source lookup, line coverage, illustration crops, and cache reuse. Evidence-bound text/order reviews survive normalization rebuilds. New source inventory bindings reconcile accepted references with all known passages and artwork. Legacy project manifests remain usable and explicitly unbound. Native reader checks prefer the optional SumatraPDF CLI (3.7+ builds with console support), separately from EPUB conformance and visual inspection.

See [validation results and known limits](VALIDATION.md). Before translating regular vertical prose, use the source screen to find short columns and narrow repetition warnings with a cached split read. Split readings are review candidates. Confidence values describe detection, not transcription accuracy.

Run the synthetic regressions:

```text
python -B -m unittest discover -s tests -v
```

Install Pillow to exercise the image/capture tests; those modules are skipped when Pillow is unavailable. Ordinary tests need no OCR weights, GPU, network, or book material. Keep project screenshots, OCR, translations, and exported books outside this repository.
