# Review a numbered scene

Read the Japanese and every full-resolution page together before opening the Chinese. Check all print, ruby, skips, gaps, art, OCR differences and joins across pages. If margins were shortened, reopen the full page for any uncertain layout. Follow each group across page turns. Record only consequential uncertainties by ID. Hold unresolved material for correction.

For unclear print use `inspect_source.py show MAP --id p00014-l0008 --zoom 3`. Open `zoom` and retain `image` for evidence.

Then read the compact Chinese draft as a scene, following the register and reader examples. Compare every paragraph with the original. Verify omissions, additions, speakers, quantities, negation, chronology, cause, relationships and reveal timing. If hard to align, use the paired view. Each 原 line joins the Japanese for the numbered Chinese below it.

对读时，尤其留心那些乍看通顺的句子。把中文里的动作和日文的动词、助词一一对上。谁对谁做了什么？人物之间的关系有没有写反？「庭にボールを投げた」是把球扔进院子里，「庭で」才是在院子里扔球。两个动作并成一句时，后一个动作还在吗？留神原文说的是一贯的做法，还是这一次的选择。

连读前后几句，先辨认是谁的声音。第三人称旁白用自然、平实的现代书面语，保留读者选定的译笔。别为求顺口改成闲谈，也别为求文雅堆叠四字词。

- 旁白若像口头转述，找回原句里的视角和细节。把「她垂眼细看袖口的针脚」改成「她瞅了瞅袖口」，既丢了细节，也添了随意的口吻。
- 日文略去主语时，读到下一句再决定中文是否要补。譬如原文只写「帘后响起两声轻咳」，别急着点明是谁。尤其留意同一称号先后指的是谁。
- 场面一快，连读几句，看能否跟上动作。谁从哪儿逼近？谁先察觉，怎么应对？换手、分合、转身前后，人物和物件的位置要接得上。别把来势和反应挤成一个长定语。原句利落的地方，保留那一拍。
- 对白要接得住上下句。情急时的一声反问、熟人间的打趣，别润成郑重的说明。听一听称呼、停顿和话外音。

审对白时，先想这一句说给谁听，对方早已知道什么。把自己代入说话的人，用中文接上一句，再和译稿比一比。字义都对，人物开口却像在作报告，仍要改。

- 「馬車は？」「もう手配してある」若是同伴间随口一问一答，译作「马车呢？」「叫好了。」便接得上。若是管家向主人复命，「马车已经安排妥当了。」也很合适。亲疏、身份、场合决定分寸。少用空泛的名词和多余的语气词。
- 「来るぞ、伏せろ！」要赶在危险到来前喊完。「来了，趴下！」这一声过后，接着读对方的动作。别把短促的警告念成完整的情况说明。原文故意说得慢、客气或生硬时，保留那层意味。

对照日文，尤其留意读者到这一句为止能知道什么。是看上去如此，还是确实如此？是快要发生，还是已经发生？是身不由己，还是有意为之？「予選に出られる」只说明能参加预赛，能否出线还是未知数。把「没能赴约」改成「不肯赴约」就多了一层用意。别让一个代词、一句解释提前揭开下文的谜底。

Keep fluent, faithful Chinese verbatim. Fix the smallest natural span where a reader would misunderstand, stumble, or hear the wrong voice. When two readings work, keep the existing one. Check each fix against the original for lost detail or a stronger claim.

Write a single UTF-8 JSON decision per packet. Include only checks actually performed. Copy the full hash from the `packet` line into the JSON. List the checked groups and screenshot IDs in order. Expand `@ groups u1:` and `@ lines p00014-` when writing IDs. Use consecutive ranges within one unit. Split at breaks and list skips separately.

```json
{"packet":"<full hash>","checked":["u1:1-3","skip:4","u1:4-7"],"screenshots":["p00014"],"unresolved":[],"edits":[{"block":"u1:4","before":"能通过预赛","after":"能参加预赛","reason":"只说明参赛资格"}]}
```

Each `before` must occur exactly once. For `[4 ×2 ¶3]` under `@ groups u1:`, use `"block":"u1:4","paragraph":3`. The group has two source references. Cite the affected ones in `passages` by ID or by their one-based positions inside that group, e.g. `[2]` for the second or `[1,2]` for both. Count across page turns. Give one short, specific reason per edit. Use `"edits":[]` when the text stands.

Write the decision and run `python -B <skill-dir>/scripts/fidelity_review.py stage MANIFEST PACKET DECISION --proof` together. This checks coverage, exact matches, citations and revisions, then displays the resulting Chinese without saving a receipt. If edits may shift meaning, add `--paired` here to compare just the changed groups with the Japanese after reading the Chinese. For an unchanged draft, stage directly after reading it.

把合并修改后的中文当作一页小说，从头读到尾。读者能顺着人物的视线看清方位和动作吗？有没有相邻两句接连用了同样的起笔、几层意思挤在一句里、人物说话像在解释原文的地方？保留有意的反复。每一处调整都要回看日文。若改后接不上前后文，或改掉了原有的条件、语气和细节，先考虑撤回该处修改。

Patch only concrete issues and stage with the same command without `--proof` or `--paired`. It rechecks all citations and exact replacements. One continuous reading normally suffices. Reopen only uncertain joins. Keep the original targets on disk. No separate rewrite or plot notes.
