# Translate Documents

`translate-documents` is a portable [Agent Skill](https://agentskills.io/specification) for translating and resuming books, long documents, scans, or screenshot collections. It preserves section order, terminology, and illustrations, and can build a reflowable EPUB from accepted batches.

## Use the skill

Import the [translate-documents](translate-documents/) directory using your agent's skill installation method, or ask the agent to read its [SKILL.md](translate-documents/SKILL.md). Give it the source or the existing project directory, your target language, and the desired output.

> Use translate-documents to resume my translation from this project folder. Keep the existing glossary and artwork placements, and build an EPUB from the reviewed text.

The core workflow can use the tools already available to the agent. The optional local scripts use Python 3.10+ and its standard library. Use the [manifest example](translate-documents/references/checkpoints-and-review.md#portable-manifest-version-1) for a new project, or keep an existing project's checkpoints and build tools.

## Develop and test

Run the synthetic tests from this directory.

```text
python -B -m unittest discover -s tests -v
```

Keep project captures, OCR, draft translations, and exported books outside this repository. The tests generate their own text and illustration fixture in a temporary directory.
