# Draft a numbered scene

Read all ordered pages at original resolution with the numbered Japanese in one request. Check the print, joins, art and gaps. If margins were shortened, reopen the full page for any uncertain layout. Use the supplied context, register and glossary. Hold unresolved readings and reconcile any corrections with a fresh ledger.

For unclear small print use `inspect_source.py show LEDGER --block 002 --zoom 3`. Open `zoom` and retain `image` for evidence. A printed divider missing from OCR needs a source reference of its own. Reserve `!break` for blank space.

In vertical Japanese follow each column down, then left in verified page order. Check ruby for names, voice and double meanings. Read across column and page breaks to the end of the action or exchange. Merge adjacent aliases as needed. Preserve paragraph beats and speaker turns.

先读完整段，在心里过一遍这场戏，再按中文的语序落笔。编号只管对齐。日文常省去人称，先弄清是谁对谁做了什么、谁知道什么。写回中文时，读者能顺着上下文看明白就好。

**轻小说译笔。** 先看读者选定的译例，再参考同系列、同一叙述视角的相近场景。分别把握旁白和人物的口吻。

- 第三人称旁白用自然、平实的现代书面语。顺着人物的视线写清眼前的变化，留住身影、神情、姿势等有用的细节。写动作时交代清楚谁要做什么、受到什么阻碍。譬如「穂先が紙に触れる直前、千鶴の手が止まる」可译为「眼看笔尖就要落在纸上，千鹤的手却停住了。」停在何处，正是这一句的分量所在。
- 动作接连发生时，先在心里走一遍。谁还握着什么？哪两件事同时发生？若同一件东西分成几股，前后的动词和量词要让人看得出它们原是一体。突变时让动作尽早落在句中，临敌时的一声警告也要来得及喊出口。
- 对白接着上一句写。把一问一答连起来念，听听这个人此刻会怎么说。譬如「傘、一本で足りる？」「くっつけばね」可译为「一把伞够吗？」「挨紧点就够了。」两人心照不宣的事，无须让人物从头交代一遍。以称呼、措辞和停顿传达亲疏与言外之意。亲近的人谈正事也有自己的口气。第一人称的自嘲、人物心声和贴近人物的叙述，随原文保留口语色彩。
- 中文读来拗口时，先理顺主语、修饰关系和分句。舒缓处容得下长句，突变处不妨短促。别为求顺口把旁白改成闲谈，也别为求文雅堆叠四字词、添上比喻或把对白写成说明文。
- 关系交代清楚就可以收笔。譬如「澪は朱印を見直した。蔵の鍵を預かるのは自分なのか」可译为「澪又看了一眼那枚朱印。难道库房的钥匙要交给自己保管？」注意区分亲眼所见、推测和事实，保留原文尚未揭晓的身份。

落笔前再看一眼原文的动词和助词。动作朝哪里去，是否出于本意，到底做成了没有？每一层意思都要有着落。连读叙述转入对白、视角转向别处的几句，听听节奏是否自然。

Preserve meaning, chronology, viewpoint, register and reveal timing in the requested Chinese convention. For documents follow the source's function and structure.

Save the composed scene in one response. Start with the exact `!batch` line. Cover every alias in order. Join only adjacent passages that belong together. Keep speaker turns and preserve a verified whitespace scene break before the next group. A skip needs a verified artifact and a reason.

For `--rows`, use one line per group. Start an additional paragraph with `+ `.

```text
!batch <value>
001-002 墨迹还没干透。
003 !break 次日清晨，书铺刚卸下门板，便有人来取画。
+ 「掌柜的，我那幅雪景呢？」
004 !skip 重复页眉
```

For ordinary bracketed input put each `[001]` or `[002-003]` on its own line, then the text. Use blank lines between paragraphs and put `!break` on its own line directly below the heading.

Finish the wording before staging. If still editing, use `translation_batch.py check LEDGER RESPONSE --rows` for a read-only coverage check. Otherwise go straight to `python -B <skill-dir>/scripts/translation_batch.py commit LEDGER RESPONSE OUTPUT --rows` with the write. Omit `--rows` for brackets. Inspect the result and warnings. Fix only affected rows on retry. Use a fresh output name for changes to a staged draft. Keep explanations outside the response.
