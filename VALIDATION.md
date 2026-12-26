# Validation and known limits

Initial integration verification ran on 2026-12-03 with NDLOCR-Lite 2.0.0 on CPU. The tracked validation record includes aggregate results. Keep private inputs, references and model outputs outside the repository.

## Repeatable checks

```text
python -B -m unittest discover -s tests -v
git diff --check
```

The 2026-12-03 run passed 83 regression tests with Pillow installed. Image/capture test modules skip when Pillow is unavailable. Tests use synthetic inputs and require no OCR weights, GPU, network, live reader or book material.

The Workflow E documentation check on 2026-12-06 passed all 91 tests in 10.669 seconds with Pillow 13.0.0 and zero skips. The skill-creator scaffold validator and `git diff --check` also passed.

Coverage includes independent loading checks, pointer clearance, unnumbered identity review, failed saves, numbered resume integrity, bounded OCR batches, partial-output recovery, immutable raw results, cache invalidation, native imports, exact evidence coordinates, source corrections, reading-order replay, artwork recovery, source-inventory reconciliation, stale translation rejection, project relocation, atomic grouped reviews, EPUB content/art/link checks and optional reader discovery.

The fidelity review regressions exercise draft integrity, exact receipt coverage, atomic publication, resume across illustration and blank batches, and reopening stale source references. The CLI test stages an edit, publishes two batches, builds and verifies an EPUB, then checks that a source correction prevents replacing it.

## Chinese fiction and workflow costs

The first December 2026 trial compared `a4a7ab9` with `origin/main` at `946bf0f` on Windows. All 159 regression tests passed. With site packages disabled the runner reported 52 tests, including five skipped image modules. The skill validator also passed.

The main weaknesses were awkward but defensible Chinese surviving review, lost information at column joins, repeated OCR metadata in model input and repeated file reads during validation. Earlier local trials had mixed results from extra polishing and from restarting with fresh context. This revision keeps one integrated draft and one separate source-first review.

### Follow-up on Chinese narrative voice

A reader preferred the earlier translation in two places where conversational rewrites lost a visual detail or softened a deliberate action. Across nine Chinese light novel catalogs, 116 of 117 entries had narrative passages to sample. One was an art collection. The samples included alternate editions and bonus fiction. Third-person description often stayed measured while nearby speech, private thoughts and first-person comedy could be distinctly colloquial. The revised guide makes the reader's examples and the voice of the scene the starting point. An initial, more formal instruction lost all four returning novel scenes in the first blind comparison and was discarded.

The follow-up covered **31 pages in 13 scenes**. The primary comparison used 24 vertical novel pages from three volumes of one series and four unrelated horizontal web fiction screenshots. These ten scenes contained 18,525 Japanese characters, 635 source references and 482 aligned groups. Eight novel pages were new. The other 20 pages reused the prior comparison output. Seven Japanese readings on the reused pages differed in punctuation, spacing or kana after corrections. The two new four-page scenes used the same corrected text on both sides. The revised draft ran once, then went through independent source-first reviews with two versions of the instructions. The results below use the later review.

The two reader examples were supplied as project guidance on 16 of the vertical pages. The revised version retained both. To keep these lines from deciding the outcome, the two-way comparison gave both versions the preferred lines. The three-way comparison asked the reader to disregard these lines. The remaining scenes had no preferred examples. The automatic glossary matched all 73 manually selected spellings across the ten packets, counting each matching form once per packet. The original draft used the same terms selected manually. The second review used automatic selection.

The table shows revised wins / ties / losses against `a4a7ab9`. Each reading used shuffled labels. The three-way ranking also included the alternate review of the revised draft. Only the comparison with the earlier skill is shown.

| Scenes | Reading | Narration | Dialogue | Flow | Overall |
| --- | --- | ---: | ---: | ---: | ---: |
| 6 vertical novel | Pair | 3 / 2 / 1 | 1 / 3 / 2 | 0 / 3 / 3 | 2 / 2 / 2 |
| 6 vertical novel | Three-way | 6 / 0 / 0 | 3 / 1 / 2 | 3 / 0 / 3 | 5 / 0 / 1 |
| 4 horizontal | Pair | 3 / 0 / 1 | 1 / 2 / 1 | 1 / 2 / 1 | 2 / 1 / 1 |
| 4 horizontal | Three-way | 3 / 1 / 0 | 1 / 1 / 2 | 1 / 2 / 1 | 3 / 0 / 1 |

The readings agreed more on narration than on pacing or dialogue. A separate bilingual reader checked differences between the two reviews of the same draft, flagging 11 minor concerns in the first and 10 in the second, with no material finding. Concerns included changing a developing event into a completed one and inferring a location from continued existence. This check could miss errors shared by the two versions.

Three additional Japanese web novel passages by different authors were rendered vertically and run through OCR, transcription review, translation and export. All 44 printed columns were located. After compatibility normalization and whitespace removal there were 23 edits in 1,243 reference characters. Thirteen columns needed correction before translation. The blind reader preferred the revision for a third-person scene, tied a childhood recollection and chose the earlier version for a comic first-person boast. The reviewers were models from the same family. These small samples do not establish a general reader preference.

All compared translations passed their coverage, receipt and export checks. A separate local edition included 41 editorial changes and two whitespace-only scene breaks verified on the printed pages. All five sample EPUBs passed EPUBCheck. These changes were excluded from the scores.

### Action and quiet scenes

Two fights had been harder to follow in Chinese. A fresh draft and review of those scenes and two quieter controls used the new action guidance and the optional compact review display. These 16 vertical pages are a subset of the 24 above. All 331 source references and 267 groups passed review and export. One blind ranking preferred the pacing of the retest over the preceding revision in both fights, tied one quiet scene and preferred the preceding revision in the other. A reviewer still had trouble following which portion of a moving object performed each action. The final guidance calls for consistent verbs and measure words when an object divides.

A bilingual check of the same four scenes found three minor concerns in `a4a7ab9`, two in the first revision, and four minor concerns plus one material ambiguity in the retest. Inserting a pronoun where Japanese omitted the subject suggested the same person had returned despite a change of identity. The guide now checks what the next sentence reveals before supplying a subject. A fresh review of the same four-page draft caught the pronoun without a hint about the passage. It still left the division of the moving object unclear. This was a targeted check on a known failure. A structurally valid export can still have translation errors.

### Follow-up costs

These are single runs. As in the first study, counts sum draft and review worker records, exclude judges, OCR and export, and include reasoning in output. Times can overlap. The first row is a subset of the second. The reused runs differed in instructions and note taking.

| Pages | Fresh + output, prior → revised | Cached input, prior → revised | Worker seconds, prior → revised |
| --- | ---: | ---: | ---: |
| 8 new vertical novel | 100,607 → 90,811 | 1,092,919 → 911,582 | 499 → 479 |
| All 24 vertical novel | 281,925 → 278,996 | 2,574,718 → 3,121,922 | 1,339 → 1,395 |
| 4 horizontal web | 61,272 → 77,218 | 401,096 → 822,118 | 247 → 389 |
| 3 new vertical web | 45,912 → 42,277 | 354,231 → 413,186 | 266 → 234 |

The two fresh comparisons used fewer uncached input plus output tokens and fewer worker seconds. Across all 24 novel pages the token reduction was 1.0% and worker time increased 4.1%. The horizontal runs cost more. The results do not demonstrate a uniform speedup.

On the 16-page retest, model calls fell from 52 to 42 against `a4a7ab9`. Fresh input plus output fell from 191,627 to 188,013 and cached input from 1,851,190 to 1,433,100. Worker time rose from 917 to 942 seconds. The retest changed both instructions and presentation, so these figures cannot isolate the effect of compact formatting.

On the 338-page project, the optional compact source and draft review displays reduced the combined `o200k_base` count from 512,909 to 452,203 tokens (11.8%). Re-expanding the displayed prefixes reproduced both original views exactly for all 83 packets. The project had 76 glossary entries. Showing all canonical terms and project guidance once took 803 tokens. Selecting by passage averaged 129 tokens per packet (10,702 across 83 packets, 791 matched forms). Savings depend on what the caller already sends. Strict validation matched the previous checkpoint and file count. Median times in six alternating runs were 1.823 s and 1.746 s.

All 169 regression tests and the skill validator passed. With site packages disabled the runner reported 62 tests, including five skipped image modules.

### Reading quality in the first trial

The paired runs covered **40 logical pages in 18 scenes**. Twenty-six pages came from vertical Japanese light novels in three volumes of the same series. Eight more were vertical browser renderings with ruby from two Aozora texts. Six were horizontal screenshots. Each path covered 27,844 Japanese characters in the initial corrected ledgers, 900 source references and 635 aligned groups. Each pair used the same pages, Japanese and glossary. Drafting and review used independent model contexts. Both paths went through numbered coverage, review against the original images, receipt publication, complete validation and EPUB export.

For each panel, the Chinese reader saw the translations with shuffled labels and no Japanese. A separate bilingual reviewer checked for changes in meaning. The pilot and four-page novel scenes also included an alternate review of the same new draft. The first score counts pairwise preferences over main even in a three-way ranking. Another reader compared all 18 pairs with a fresh label assignment.

| Source | Scenes | First reading, new version preferred | Second reading, new version preferred |
| --- | ---: | ---: | ---: |
| Vertical novel, short excerpts | 6 | 5 | 5 |
| Vertical novel, four consecutive pages each | 4 | 4 | 4 |
| Horizontal pilot | 2 | 1 | 0 |
| Horizontal web fiction | 4 | 1 | 3 |
| Vertical Aozora renderings | 2 | — | 1 |

The strongest gains were in sustained action, the timing of interrupted dialogue and lines that carry a second meaning. Horizontal results were mixed. All judgments were model assessments. The two readings used the same model family and translations. They do not establish human preference or a general win across authors.

The initial bilingual panels flagged **no material errors**. Minor concerns, counted once per affected version, were 3 vs 2 (main vs new) in the pilot, 2 vs 2 on web fiction, 2 vs 4 in the four-page novel scenes and 2 vs 5 on the vertical Aozora texts. Some smoother sentences added intention, lost a condition or turned a viewpoint character's inference into fact. The final guide calls out these checks. That last wording change has no independent win rate.

The first abbreviated review saved 97 s across the 16 novel pages but lost to the full review in all four scenes and drew eight minor concerns. A second attempt using brief notes and shorter instructions saved 42 s across the 24 longer vertical pages. The full review won five of six comparisons. The guide retains the fuller literary review and shortens the record of checked groups and substitutions. There is no extra polishing stage.

Sources included [Akutagawa](https://www.aozora.gr.jp/cards/000879/files/92_14545.html), [Miyazawa](https://www.aozora.gr.jp/cards/000081/files/456_15050.html), a [horizontal Aozora page](https://www.aozora.gr.jp/cards/000081/files/43754_17659.html), an authored scene and four [Kakuyomu](https://kakuyomu.jp/works/16818093080984557343/episodes/16818093081139277945) openings. [Bilinovel](https://www.bilinovel.com/novel/1792.html) provided informal register examples only. The scored baseline was the skill on main.

### Measured model usage

One run per variant. These are sums of draft and review worker records. Fresh input excludes cached input. Output includes reasoning. The final column sums worker durations, which can overlap. It excludes coordination, OCR, export, judges and discarded trials, including Aozora review packets opened before the translators finished their revisions. Both Aozora reviews restarted on the frozen final drafts. Prompts evolved between sets. The numbers describe the tested variants rather than a billing or end-to-end latency estimate.

| Set | Version | Fresh input | Cached input | Output | Fresh + output | Worker seconds |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 12-page pilot | main | 134,532 | 1,833,805 | 20,069 | 154,601 | 555 |
| | full review | 101,506 | 1,234,174 | 26,599 | 128,105 | 658 |
| 4 horizontal web pages | main | 69,134 | 552,609 | 8,246 | 77,380 | 215 |
| | full review | 50,983 | 401,096 | 10,289 | 61,272 | 247 |
| 16 vertical novel pages | main | 163,817 | 1,611,567 | 25,030 | 188,847 | 632 |
| | full review | 146,202 | 1,481,799 | 35,116 | 181,318 | 840 |
| 8 vertical Aozora pages | main | 81,044 | 798,346 | 14,938 | 95,982 | 386 |
| | full review | 67,645 | 691,940 | 14,146 | 81,791 | 366 |
| All sets | main | 448,527 | 4,796,327 | 68,283 | 516,810 | 1,788 |
| | full review | 366,336 | 3,809,009 | 86,150 | 452,486 | 2,111 |

Fresh input plus output fell **12.4%** overall. Worker time rose **18.1%**. Draft times were nearly equal at 1,042 and 1,041 seconds. Literary review took longer. On the 16 vertical novel pages alone, fresh plus output fell 4.0% and worker time rose 32.9%.

### OCR and reading order

The OCR comparison used summed character edit distance after NFKC and whitespace removal. NDLOCR-Lite 2.0.0 ran on CPU. Tesseract used `jpn_vert` with page segmentation mode 5 or `jpn` with mode 6. A 40-pixel top margin was removed for Tesseract on the book pages. Existing exclusions were respected in NDLOCR output. Book and horizontal references started from visually corrected OCR, which can favor NDLOCR. The independent Aozora comparison used the text behind the renderings, excluding ruby readings.

| Input | Normalized characters | NDLOCR edits | Tesseract edits |
| --- | ---: | ---: | ---: |
| Vertical light novels | 17,731 | 123 | 935 |
| Vertical Aozora | 5,847 | 51 | 147 |
| Horizontal | 4,454 | 43 | 96 |

- Two fresh OCR runs on 16 vertical pages from nine spreads agreed on all 361 ordered line IDs, boxes, raw readings and dispositions. Native TXT and XML matched. Manual short-column retries recovered all four selected omissions after whitespace normalization, including one column below the old 20:1 cutoff. The automatic repetition threshold remains unchanged.
- On 1,034 archived numbered maps, the conservative sparse-column check added three visual checks, all known losses. The rule was selected on those archives. On the eight Aozora pages, four selected names yielded 12 grouped hints covering 21 actual misreadings, two crossing columns. Hints fell to zero after correction with the same cache. Applying approximate matching to a whole glossary also flagged ordinary words, so names are opt-in.
- The horizontal width check located two omissions and gave one false alarm. Both targeted row retries recovered the missing text. Equal-width substitutions still escaped. Keep the visual check and verify split joins.
- Five further vertical punctuation and kana corrections were replayed on separate project copies. Old receipts reopened, stale preview builds preserved the existing EPUB, and refreshed receipts retained the already appropriate Chinese. All 19 trial EPUBs passed EPUBCheck. Selected pages were checked in a native reader.

### Local replay

The book replay used a 338-page project with 87 units and 83 published receipts. Validation and cached OCR timings are medians of six fresh interpreter runs per version in alternating order. Strict validation matched the checkpoint digest and input file count. Cached OCR compared all 2,060 non-report files under the OCR directory. Main reordered fields in 15 maps while the new code preserved every byte. In a warm run the report was written once instead of 339 times. Changed rows still checkpoint individually. These timings exclude fresh inference.

| Operation | Main | New |
| --- | ---: | ---: |
| Cached OCR, 16 vertical pages | 1.322 s | 0.707 s |
| Cached OCR, 338 pages | 21.971 s | 8.872 s |
| Strict validation, 338 pages | 5.598 s | 1.795 s |
| Prepare four original-size pages, median of four sets | 1.312 s | 0.542 s |
| Republish 13 receipts and rebuild the book, median of four runs | 17.482 s | 5.808 s |

The publication replay started from the same draft paths in a project copy. Both versions restored the same reviewed manifest and produced byte-identical content in all 27 XHTML members. The complete book still had 41 nonblocking editorial notices and no stale source, scope or fidelity findings.

With `o200k_base`, 85 saved numbered ledgers took 297,713 tokens in the original view and 218,696 with `--compact` (26.5% less). Across 83 receipts, minified source and draft JSON took 1,336,272 tokens compared with 512,909 for the two review views (61.6% less). The full book's OCR status took 40,055 tokens and its summary took 91. These are text payloads. Callers already filtering JSON will see smaller savings.

Replay on a complete project with a trusted baseline checkout. The script reads the supplied project, runs no translation models and reports character counts by default. Add `--tokens` with an available `tiktoken` installation and encoding cache. Keep private paths and inputs local.

```text
python -B experiments/benchmark_translation.py MANIFEST --baseline BASELINE/document-translation/scripts --runs 6 --ledgers LEDGER1 LEDGER2
```

## Integrity implementation verification

The integrity branch was checked on Windows with Python 3.13.5 and Pillow 13.0.0. Each phase ran the full suite and added targeted regression fixtures.

| Phase | Full-suite result | Experiment |
| --- | --- | --- |
| Capture identity and OCR | 111 passed | Changed PNG rejection, native filename collision, trailing stale report row |
| Review evidence and artwork | 113 passed | Moved OCR line and changed spread crop with byte-identical prior asset |
| Fidelity publication | 115 passed | Missing flag, changed target after review, rejected editorial regression |
| Source coverage | 118 passed | Reference alias, swapped skips, two-file preview and relocation |
| OCR recovery | 120 passed | Archived orphaned decision, complete export from a manually transcribed page |
| Reader capture | 125 passed | Simulated document switch, ambiguous versus blank spread, interrupted save and resume |
| EPUB and editorial | 128 passed | Extra visible content, glossary across a block boundary, no Pillow |
| Documentation and performance | 128 passed | Offline OCR, EPUBCheck, Sumatra, and inventory audit benchmark |

The standard-library run reported 43 tests with four optional image modules skipped. The skill frontmatter validator and `git diff --check` also passed.

An authored three-line Japanese page went through official NDLOCR-Lite 2.0.0, strict source preparation, a published fidelity receipt and EPUB export. OCR matched the three expected lines. The first pass took 10.049–12.952 seconds over two local runs and the cached pass took 0.372–0.374 seconds. EPUBCheck 5.4.0 reported zero errors or warnings. The Sumatra render displayed the heading and all three translated paragraphs. Tesseract correctly recognized the authored labels 7, 42 and 108.

On 220 synthetic page maps, 44 batches and 3,512 accepted passages, the corrected inventory audit measured a 2,476.1 ms median without either optimization, 2,089.8 ms with cached membership sets and 501.8 ms with sets and per-audit path reuse. Each variant ran three times in rotated order. All variants agreed on the valid fixture and returned the same findings for the combined source text, coverage, duplicate and order errors. These timings measure only the audit.

A second audit fixture checked 500, 1,750, 3,512 and 7,024 text paragraphs. At 7,024 paragraphs the median was 4,193.6 ms without either optimization and 64.9 ms with both. The variants agreed on omitted, duplicated, reordered and skipped passages. A subsequent edit and a project move were both picked up by fresh audits.

An installed copy of the screenshot example also produced a verified full EPUB from a synthetic native triplet. An independent installed-copy test followed the two-file example, built a preview, relocated the project, and resumed to a complete export. Both EPUBs passed EPUBCheck with zero errors or warnings. Appending a paragraph failed strict validation and a rebuild to the same destination preserved all 16 checked file hashes.

## Final review and live capture

The final review added three regression tests. The full suite passed **131 tests** in 25.598 seconds. With site packages disabled, 43 tests ran in 13.219 seconds with four optional modules skipped. The skill validator and whitespace checks passed. Synthetic tests cover line IDs missing from an otherwise valid evidence rectangle, overlapping or unprotected logical pages, crops that round to zero pixels, and both transient and persistent Windows directory move failures.

The Windows capture test used the bundled Brave profile. Capture resumed after a deliberate interruption and reached the terminal counter. A second resume verified frame hashes and geometry without advancing or changing the index. Conversion to logical pages reproduced the same index byte for byte.

NDLOCR-Lite 2.0.0 ran on CPU in batches of up to 32. Retrying two staged directory moves after Windows denied access completed OCR and preserved all previous files. A separate replay recovered automatically from a transient denial and matched every original file hash.

A cached OCR replay finished in 22.26 seconds without inference. All raw files, source maps and evidence matched their original hashes.

Cached screening reproduced every finding. The counts below measure review workload. Recognition accuracy and detector coverage require independent checks.

The translation and export trial covered an excerpt. Reading the original images exposed OCR, punctuation and running-header errors. Export rejected the unreviewed preview. After correction and screenshot review, the excerpt passed validation and EPUBCheck with zero errors or warnings. Visual inspection covered every rendered page. Binding the excerpt to the complete inventory exposed uncovered passages and unresolved artwork. Full export failed and preserved the existing EPUB hash.

The full workflow through screening ran on the entire input. Translation fidelity was checked only for the excerpt.

## OCR review improvements

The comparison used local `main` at `e98478a` and the conservative policy on `ocr-review-efficiency`. Both arms screened the same logical pages with identical original pixels and native OCR. The conservative arm first applied visually verified running-title decisions to copies of the maps. OCR on a wider recapture is a separate recovery test. Three warm runs and three cache-only runs followed a cold screening run per arm, using the same CPU and NDLOCR-Lite 2.0.0 installation.

| Metric | Local main | Conservative review |
|---|---:|---:|
| Findings | 237 | 190 |
| Flagged pages | 81 | 51 |
| Known original erroneous lines flagged or accounted for by verified exclusion | 46/46 | 46/46 |
| Additional known below-threshold errors surfaced | 0/5 | 5/5 |
| Cold screen | 31.05 s | 36.59 s |
| Median warm screen | 0.76 s | 0.83 s |
| Median cache-only check | 0.73 s | 0.85 s |
| Evidence preparation | 10.26 s for 237 item views | 3.37 s for 54 grouped views |

The conservative arm used 66 split results, compared with 52 computed by the fresh main run. The archived cache had 54 results because it retained two comparisons for previously reviewed lines. Timings include screen cache population and verification. Header preview and application took a separate 1.44 s and 2.24 s of machine time. Single cold measurements are sensitive to model and filesystem startup. Warm and cache-only output reproduced the findings.

1. **Capture.** Preflight flagged a clipped frame. The original pixels matched the corresponding area of a wider recapture. Reprocessing recovered the missing content and produced a new raw OCR identity. The advisory rule detected all nine injected lateral cuts across three prose pages. Full-bleed artwork still produced a warning.
2. **Running titles.** The preview found all 35 strips. Thirty-four new exclusions and one reused decision resolved 29 structural findings and 11 title-only fallbacks. Five titles had been included without warnings. Seven header numeral errors were accounted for by exclusion. Four other full-page checks stayed open with fewer applicable limits.
3. **Repetition.** The 75-case panel produced 15 review alerts, including all seven known errors. Sixteen of the original alerts were deferred. Nine previously quiet cases came into review. Four matching columns stayed in the queue because they fell below the 20:1 guard. The scored ledger accounted for all 237 original rows and kept the 11 known omissions, 21 meaningful layout checks and three invalid blocks visible pending review.
4. **Short columns.** The 108-case rerun compared whole, split, and padded readings. All 12 production suggestions matched the existing visual reference after normalization, reducing 153 edits to zero in that subset. The 53 additional controls still showed 23 edits with padding versus five in the original OCR, including an 18-edit regression on one line. The suggestion leaves the original text and alert intact until an explicit image-backed decision.
5. **Grouped review.** Flattening the 54 tasks reproduced all 190 findings exactly. The tasks comprise 27 full-page views and 27 column views, plus the separate title verification and capture warning. Preparing those views took 3.37 s versus 11.02 s for 190 separate crops on the same findings. Grouped and individual review produced identical source maps. A simulated interruption after the first 32 decisions resumed successfully.

These measurements show 19.8% fewer findings and 37.0% fewer flagged pages, plus less evidence preparation in the grouped workflow. They measure software runtime and review workload proxies. The 15% target for total manual review time still needs a timed independent trial. The reviewers knew the labels during development, and unflagged text lacks exhaustive ground truth. The conservative screen remains opt-in until review on unseen material. The [implementation plan](OCR_REVIEW_PLAN.md) describes the held-out protocol. The reproducible drivers under `experiments/` take local inputs and write private results. Tracked tests use synthetic images and recognizer doubles.

The test suite passed on both branches, with 108 tests on local main and 140 on the feature branch. The final review added two regression cases. A saved title selection now binds to the source revision and matching patch, and selecting conservative screening for source maps requires a cache. The scorer checks actual image-backed exclusions before attributing cleared findings to running titles. The rebuilt excerpt passed EPUBCheck with zero errors and warnings. The attempted incomplete full-volume export failed and the verified excerpt remained readable.

## Integration evidence

| Area | Observed result |
| --- | --- |
| Capture setup | In one reader/session, verified F11 and prompt toolbar activation each succeeded on 10/10 first attempts; delayed toolbar activation succeeded on 6/10. Unsafe-pointer and changed-setup checks stopped capture before saving/advancing. Four distinct unnumbered layouts passed explicit identity review without numeric OCR. |
| Review persistence and integrity | Text/order reviews survived normalization and relocation. A fresh nine-page cache resume used zero inference and preserved reviewed work. Changing a copied source pixel blocked partial export without replacing its existing EPUB; restoring the copy restored validation. New numbered captures bind full PNG hashes; legacy generated captures use their narrower filename pixel fingerprint. |
| Source-wide accounting | The bound-source audit validated an isolated full-volume copy while preserving all accepted blocks and artwork resources. Synthetic omissions, duplicates, changed source text/order and mutated artwork were rejected. |
| Independent workflow check | An independent agent completed an authored four-page source workflow, recovered a lost negation, repaired order/artwork defects, and produced a validated EPUB matching the withheld corrected-source reference. |
| Fresh real-source pilot | Nine selected logical pages exercised capture, OCR, source review, translation and export. All ten declared units and four artwork resources passed validation. All 87 reviewed body columns matched an independently prepared and separately adjudicated reference after documented normalization. Translation review led to three minor fidelity corrections. |
| Native EPUB preview | SumatraPDF 3.7.0.25783 CLI metadata/TOC/render checks succeeded. Visual inspection found a tall-illustration fragment despite clean conformance checks; separating its figure-only section resolved it. All 13 final pilot pages were viewed, and eight navigation titles matched. EPUBCheck 5.4.0 reported 0 fatal errors, errors or warnings. |

## OCR decisions

The default remains official NDLOCR-Lite v2 inference. Long-column splitting is an explicitly invoked recovery candidate with separate provenance and image-backed acceptance. On 24 previously held-out pages / 510 lines, splitting increased character errors from 54 to 68 despite improving selected development failures. It is not a general accuracy upgrade.

Earlier density/repetition/ink experiments used all 36 historical pages as development data. The preferred candidate found 5/50 historical error lines versus 3/50 before tuning. Neither frozen recipe flagged the fresh sample's small real transcription defects. Fresh raw body scoring found seven character edits across 2,777 normalized reference characters, including five glyph or dash conventions. This denominator excludes headings, ruby, front matter and detector misses. No substantial natural deletion occurred in that fresh body sample, so prospective severe-omission recall remains unmeasured.

Native confidence is detector confidence, not a transcription-quality score. The installed standalone v2 CLI does not reliably supply formatting predictions; normalization retains physical lines and uses explicit reviews rather than guessing paragraphs.

## Source screening replay, 2026-12-06

On 327 archived logical prose pages, the implemented screen reproduced the exact 37-column queue across 35 pages after 44 same-engine split retries. It included all 20 documented clause-loss columns. Ordinary structural warnings found none of those 20. Four additional pages had too few pitch samples and required an explicit layout fallback. The replay exposed the archived included lines before suppressing alerts with their existing visual decisions. A separate pass over the original reviewed maps reused all 20 known-case decisions. It kept 17 previously unconfirmed column alerts open.

The local CPU replay took 26.11 seconds from an empty cache, including capture checks, recognition, and cache writes. Repeat screening took 1.92 seconds, and the cache-only clear check took 0.63 seconds. Both reused all 327 machine records without initializing a recognizer or retrying a crop. All 91 repository tests passed.

These results measure detection of known clause losses and the size of a retrospective review queue. Whole-book character accuracy and natural missing-column recall remain unmeasured. Screening missed an omitted identifier. In another case, a reviewer introduced a quantity error into a correct OCR reading. Resolve discrepancies against the original image.

In a five-page forward pilot, screen-guided transcription review initially took about 167 seconds versus 262 seconds for exhaustive review. It missed one character substitution and four dash differences. Recovery to match all 93 reference passages took at least 333 seconds and eight image reads, versus six reads for exhaustive review. The pilot included no naturally occurring severe clause deletion.

## Integrated translation trials, 2026-12-06

In one five-page comparison, reading original pages and ordered OCR together while drafting Chinese took 144.3 seconds and five image reads. The independent assessment identified no material issue in that output. Exhaustive OCR review followed by text translation took 466.0 seconds and six reads. Screen-guided review with spot-checks followed by text translation took 312.4 seconds and five reads. Those two outputs were jointly preferred. Replaying the integrated corrections through the source maps reproduced the 93 reference passages in 1.07 seconds.

A longer trial completed a chapter across multiple batches and sessions. Independent review covered all batch joins and found a material error in the translation of a correctly recognized time expression. It found no material join, speaker or terminology errors.

Use screening as guidance during the integrated reading. It caught consequential omissions in the long trial, and reading the originals also recovered unflagged errors. The short comparison measured processing savings on that chapter. The long trial demonstrated batching and recovery without a matched control or a comparison of reasoning efforts.

## Workflow E smoke test, 2026-12-06

The four-page authored fixture used imported native triplets. Advisory screening took about 0.25 seconds and reported four layout notices with no column retries. The translator opened four originals once each, recovered the missing negation and corrected reading order. Ordinary ledger preparation passed for the horizontal page while strict screening still required full-page clearance. A staged batch was recovered and published once, then the next batch resumed at the deferred line on the same page.

The accepted Japanese matched all three withheld passages from page 2, and the EPUB preserved the negation in Chinese. Two batches covered four known source passages once, in order. The EPUB contained one chapter heading and navigation entry, with two illustrations at their anchors. Both reflowed pages were rendered and visually checked in SumatraPDF. Existing regressions separately confirmed the unresolved-structure gate and later source corrections blocking stale pending work and partial exports.

## Scope and remaining limits

Source-inventory validation accounts for known OCR/manual passages and accepted artwork. Confirm detection coverage, terminal scope and translation fidelity from the printed source. Use representative quality pilots when evaluating a workflow or calibrating a layout.

The evidence covers limited typography and readers and uses agent-prepared references.

CLI TOC output and packaged-link checks do not establish interactive link activation. The installed CLI exposes DPI but no font-size/viewport control; interactive contents activation and font-size reflow were not tested. Missing/unsupported CLI support leaves the exporter usable and must be reported as an unavailable native preview.

GPU optimization, automatic composition merging, character-level boxes, advanced paragraph reconstruction and comprehensive ruby transcription are not implemented. Legacy unbound manifests retain their explicitly narrower guarantees.
