# Document Translation

`document-translation` is a portable [Agent Skill](https://agentskills.io/specification) for translating and resuming books, long documents, scans, or screenshot collections. It preserves section order, terminology, and illustrations, and can build a reflowable EPUB from accepted batches.

## Use the skill

Import the [document-translation](document-translation/) directory using your agent's skill installation method, or ask the agent to read its [SKILL.md](document-translation/SKILL.md). Give it the source or the existing project directory, your target language, and the desired output.

> Use document-translation to resume my translation from this project folder. Keep the existing glossary and artwork placements, and build an EPUB from the reviewed text.

The core workflow can use the tools already available to the agent. Use the [manifest example](document-translation/references/checkpoints-and-review.md#portable-manifest-version-1) for a new project, or keep an existing project's checkpoints and build tools.

| Optional stage | Requirements |
| --- | --- |
| [Live capture](document-translation/references/capture.md) | Windows desktop, Python 3.10+, Pillow, and Tesseract for page-number recognition |
| [Image import and OCR](document-translation/references/ingest-and-ocr.md) | Python 3.10+ and Pillow. OCR also needs Tesseract with the chosen language models. |
| [Numbered translation batches](document-translation/references/checkpoints-and-review.md#prepare-and-validate-numbered-prose) | Python 3.10+ standard library |
| [EPUB build and validation](document-translation/references/epub.md) | Python 3.10+ standard library |

## Develop and test

Run the synthetic tests from this directory.

```text
python -B -m unittest discover -s tests -v
```

Keep project captures, OCR, draft translations, and exported books outside this repository. The tests generate their own text and illustration fixture in a temporary directory.
