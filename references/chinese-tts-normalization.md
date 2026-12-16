# Chinese narration normalization (朗读前的文本处理)

Written text ≠ spoken text: TTS guesses how to read digits, identifiers, and typos. Rewrite the spoken form before synthesis; keep the document's wording otherwise verbatim.

## Numbers
- Years: `2016、2017年` → `二零一六年、二零一七年` (raw digits get read as 二千零一十六).
- Identifiers, ship/case/room numbers read digit-by-digit: `169船` → `一六九船`, `168船` → `一六八船`.
- Hyphen ranges: `2-3年` → `两三年` (use `二至三年` when precision matters).
- Ages: `60岁` → `六十岁`; money in 万/亿 and anything ≥100 spell out fully.
- Statute numbers already in Chinese (`第五十五条`) — leave alone.

## Case numbers, bank cards, IDs
- Case numbers read digit-by-digit: `（2020）京0101刑初123号` → `二零二零年京零一零一刑初一二三号`; `（2021）京01刑终234号` → `二零二一年京零一刑终二三四号`.
- Never hand a 19-digit card number to TTS as a cardinal. Group digits and read Chinese digits with pauses: `6217905000004392551` → `六二一七、九零五零、零零零零、四三九二、五五一`.
- Decimal amounts: `217.1万元` → `二百一十七点一万元`; `7.075万元` → `七点零七五万元`; `58.8亩` → `五十八点八亩`.
- Expand institution abbreviations before synthesis: `中行` → `中国银行`.

## Post-normalization audit (do not skip)
- After writing the spoken script, scan for Arabic runs:
  `python -c "import re,io; s=io.open('script.txt',encoding='utf-8').read(); print([m for m in re.findall(r'[0-9][0-9.-]{2,}', s)])"`
  Expected: empty. Any hit is a number the voice may read as a cardinal (especially 4+ digits, IDs, case numbers). Two- and three-digit simple counts (`1份`, `35元`) are usually safe; normalize only when the voice reads them unnaturally.
- Replacement order matters: apply the **longest/most specific** patterns first. If `169船` is replaced before `168、169船`, the compound no longer matches and `168` survives; likewise `2017年` before `2016、2017年`. Money needs the same care: a generic `("70万元", "七十万元")` matches inside `270万元` → `2七十万元` and `170万元` → `1七十万元`; add `270万元`/`170万元`/`120万元`/`200万元`/`10万元` before the generic pattern, and re-scan for stray digits. Re-run the audit after each pass and add a final catch-all for the leftover.
- Full identifiers need a spoken form, not a cardinal:
  `1967年09月20日` → `一九六七年九月二十日`;
  `110101199001011234` → `一一零一零一、一九九零零一零一、一二三四`;
  `13800138000` → `一三八零零一三八零零零`;
  `0001234` → `零零零一二三四`;
  `3-2-501` → `三栋二单元五零一`.

## Homoglyph/typo fixes that change pronunciation
- `采砂躺数` → `采砂趟数` (tǎng vs tàng; 躺数 is not a word).
- Nonstandard variants: `做为` → `作为`; `帐` → `账` when accounts are meant.
- Check rare personal/place names before synthesis — a misread name in a legal filing is worse than regenerating.

## Acronyms and identifiers read letter-by-letter
- `AIS` → `A I S`, `GPS` → `G P S`: insert spaces so a Chinese voice spells the letters instead of trying to pronounce the token as a word.
- Keep identifiers digit-by-digit even inside parentheses: `168原船带GPS` → `一六八原船带 G P S`.

## Dictated legal text: repair only what cannot be read aloud
- A dangling enumeration (`仅有…供述和某某、在某年…`) needs the implied noun and a sentence break (`…和某某的证言。某年…`); add no facts and note the repair.
- Move a narrative clause out of quotation marks when the quoted speaker could not have said it: `“…要求必须再加一项，并对我刑讯逼供”` → quote ends at `再加一项`, with `并对我刑讯逼供` outside.
- Flatten a nested parenthetical aside into colon/semicolon clauses (`请求调取查证：…轨迹；…均属三无船只…`) — punctuation only, words unchanged.
- More heard-wrong typos: `定取` → `认定`, `反应` → `反映`, `出据` → `出具`, `录取过程` → `录制过程`.

## Structure
- Headings become sentences ending in `。` for a clean pause: `第二部分：关于非法采矿罪。`
- Ordinal brackets `（一）` / `一、` either drop or speak as `第一，`.
- Bracket labels `【故意销毁账目】` become a spoken lead-in: `关于故意销毁账目。`
- One paragraph per chunk (blank-line separated) — natural pauses, per-chunk retry.
- A paragraph over ~400 chars: split at sentence boundaries into 2–3 chunks; the 0.4 s gap is indistinguishable from a paragraph pause, and a failed chunk re-synthesizes alone.

## Markdown/HTML input
- Text pasted from Typora may carry U+200B, tabs, and spaces between digits and units (`145 万元`, `29285.65 元`); strip zero-width/tabs and either collapse spaces or include spaced variants before exact replacements, otherwise the number audit still finds raw digits even though unspaced rules exist.
- Strip heading markers (`#`), inline HTML (`<span …>`, `<mark>`, red-color spans), zero-width joiners (`\u200b`) and tabs before synthesis; otherwise the voice reads tags or stumbles on invisible characters.
- Renumber `1.`/`2.` per section as `第一，`/`第二，`; restart at `第一` after each new part heading.
- Keep the document's wording; only normalize pronunciation and punctuation. Markdown list indentation is not spoken content.

## Strip chat-dictated scaffolding
Dictated drafts carry meta lines — `第二段`, `还有我之前给您写的…一并带上`, `以上全部内容…` — that are instructions to the assistant, not document text. Remove them from the final narration, keep substantive content word-for-word, and tell the user exactly what was removed and where the section break went. For legal/formal documents never paraphrase to smooth flow; number and typo normalization only.

## Sanity check
zh-CN at `-5%` reads ≈ 4.5–5 chars/second: a 150-char paragraph ≈ 30–33 s, 300 chars ≈ 65 s. A chunk far off that (≈½ or 2×) means truncation or a skipped paragraph — re-synthesize before delivering.
