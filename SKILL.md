---
name: tts-narration
description: Use when converting text to spoken narration audio (TTS).
version: 1.3.0
author: Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [TTS, Audio, Narration, Edge-TTS, ffmpeg, Chinese]
---

# TTS narration (text → spoken MP3)

Deliver a single playable MP3 from a long text (legal submission, article, script, chapter). Free Edge TTS for synthesis, ffmpeg for assembly, loudnorm for phone/earbud level.

## When to Use
- The caller asks to "朗读", read aloud, narrate, or turn a document/article/script into audio or an MP3.
- A written deliverable must also exist as a listenable file (review by ear, phone listening, sending to a client).
- A specific voice, speed, or single-file output is requested for long Chinese text.


## Engine choice
- DeepSeek has an official TTS endpoint (`POST https://api.deepseek.com/v1/tools/tts`; voices `stella` female / `tide` male; `wav`/`pcm`; `filter_markdown`; no rate control; max 10,000 billing chars per request; paid). Prefer **free Edge TTS** for long documents and offer DeepSeek TTS only if explicitly asked. The DeepSeek path supports the `stella` and `tide` voice IDs; use the voice the user requests (the upstream example defaults to `stella`). Do not claim DeepSeek has no speech API.
- Hermes's `text_to_speech` tool is fine for short conversational replies. Use the `edge-tts` CLI directly for long documents: you need per-paragraph chunking, voice/rate control, and per-chunk retries.
- `edge-tts` is free and keyless — it clears no-budget/no-API-cost constraints.

zh-CN voice picks (verify with `uvx edge-tts --list-voices | grep zh-CN`):

| Voice | Character | Use |
|---|---|---|
| `zh-CN-YunyangNeural` | professional news male | legal docs, formal narration (default) |
| `zh-CN-XiaoxiaoNeural` | warm news female | default female |
| `zh-CN-YunxiNeural` | lively young male | novels, casual |
| `zh-CN-YunjianNeural` | passionate sports | energetic copy |

Formal Chinese narration: `--rate=-5%`.

### DeepSeek TTS (explicit request only)

- Read `DEEPSEEK_API_KEY` from `%LOCALAPPDATA%/hermes/.env`; never print it.
- Build exactly one request: `python scripts/deepseek_tts_build.py --text-file script.txt --out passage.wav --voice stella`.
- Request shape: `{"text": "...", "voice_id": "stella", "format": "wav"}`. Use the requested voice ID; `stella` is the default example.
- The endpoint returns WAV, 24 kHz mono 16-bit. Convert with `ffmpeg -y -i passage.wav -codec:a libmp3lame -b:a 128k out.mp3`; verify with `ffprobe` and a decode check.
- Paid: make one synthesis call only, no retry loop. Normalize numbers before the call; there is no speed/rate parameter.
- **Do not infer the TTS model version from the chat-model version.** A DeepSeek chat-model update or alias switch (e.g. `deepseek-flash` moving to a newer checkpoint) does not establish that the separate `/v1/tools/tts` endpoint changed too; the TTS response carries no model-version metadata. Check the official TTS/update docs before stating which TTS version served a file.
- Use this for a short standalone passage when the caller explicitly asks; Edge remains the default for long documents, and do not overwrite the main narration unless asked.
- If the caller supplies a revised single section and asks for “线上 API 朗读”, update only that section in the document and synthesize only the supplied section (e.g. `...-第四部分-朗读版.mp3`); do not re-read the whole document or regenerate other sections. Use `stella`, make one API call, verify the MP3, and deliver it as `MEDIA:`.

## Procedure

1. Set up tool paths (version dirs change, glob them):
   ```bash
   export PATH="$HOME/AppData/Local/hermes/tools/uv-0.12.3-win32-x64:$PATH"
   FFBIN=$(ls -d "$HOME"/AppData/Local/hermes/tools/ffmpeg-*/bin | head -1)
   export PATH="$FFBIN:$PATH"
   ```
2. Normalize the text for speech before synthesis — numbers, identifiers, typo fixes, stripped chat scaffolding. Rules: `references/chinese-tts-normalization.md`. Do not skip: raw `2016年` / `169船` reads as 二千零一十六 / 一百六十九 unless rewritten.
3. Write paragraphs blank-line separated to a text file, then build:
   ```bash
   uv run --no-project --with edge-tts python scripts/edge_tts_build.py \
     --text-file script.txt --out narration.mp3 \
     --voice zh-CN-YunyangNeural --rate=-5%
   ```
   The script synthesizes each paragraph separately (retry ×3, rejects chunks <2 KB), joins at 44.1 kHz mono with a 0.4 s gap, applies `loudnorm=I=-16:TP=-1.5:LRA=11`, and encodes 128 kbps mono MP3.
4. Verify with real output (never assume):
   ```bash
   ffprobe -v error -show_entries format=duration,bit_rate -of default=nw=1 narration.mp3
   ffmpeg -hide_banner -i narration.mp3 -af volumedetect -f null - 2>&1 | grep -E 'mean_volume|max_volume'
   ffmpeg -v error -i narration.mp3 -f null - && echo DECODE_OK
   ```
   Healthy post-loudnorm speech: mean ≈ −20…−18 dB, max ≈ −1…−2 dB. Duration should equal Σ(chunk durations) + gaps; zh-CN at −5% runs 4.5–5 chars/s (150 chars ≈ 30 s), so a chunk off by 2× means truncation.
5. Deliver **as `MEDIA:<absolute path>`**. Default long narration is one file. If the caller asks for per-section/各个部分 audio, deliver every section file as its own `MEDIA:` line with a clear label, not just a folder path. If tooling needs an ASCII scratch name, build as `case-narration.mp3` and rename that same file to the user's requested Chinese name before delivery; do not leave both an ASCII copy and a Chinese copy. Two names for identical bytes reads as duplicate delivery, not convenience. If sending through the logged-in WeChat desktop client (文件传输助手), attach the renamed file so the chat shows the intended name; use the `wechat-desktop` skill's clipboard-file + Ctrl+V path to avoid the file picker.
6. Report: engine actually used (if the user asked for one that lacks TTS), duration, bitrate, and exactly what was normalized/omitted; offer variants (verbatim version, different voice, slower rate).

## 分节并行生成（用户要“各个部分/分节朗读”）

When the caller wants separate audio for each section rather than one full-document MP3:

1. Normalize the full text once with the existing normalizer, then split the **normalized** text at section headings into `NN-<section>.txt` files (for a legal filing: 首部、申诉请求、一至六、结语、附件目录). Splitting after normalization keeps pronunciation identical across files; do not re-normalize each section independently.
2. Create a clean delivery folder, e.g. `Desktop/<doc>-分节朗读/`. Each section gets a unique output stem; never let two delegates write the same `--out` or share a `_build` directory.
3. For 8–12 sections, spawn 4–5 delegates in parallel, each responsible for 2 files. Give each delegate the exact `edge_tts_build.py` command, the input text path, and its unique output path; forbid editing the source document. Use the same voice and rate for every lane (`zh-CN-YunyangNeural`, `--rate=-5%` by default).
4. Verify the actual outputs: count the MP3s, check nonzero sizes and `ffprobe` durations, sum total duration, and remove generated `*_build/` directories from the delivery folder before delivery.
5. When the caller says “交付给我”, attach every generated MP3 as its own `MEDIA:<absolute path>` line with a label. Reporting only the folder path is not a delivery.

## 长文并行分块合成（同一个 MP3）

`edge_tts_build.py` synthesizes one paragraph at a time (sequential). For a long single-file text, parallelize inside the build instead of only parallelizing documents:

1. Use `scripts/edge_tts_parallel.py` (same Edge voice/rate, per-chunk retry, 0.35 s gap, single final `loudnorm` + 128 kbps MP3). It splits at sentence boundaries into ~260–420 character chunks and synthesizes them with `asyncio` workers.
2. Set workers to the chunk count when it is small (e.g. 24 workers for a ~6k-character pleading); for normal texts use up to 24–32 concurrent workers, and only raise further after checking retry rate. More workers than chunks adds nothing.
3. Keep all intermediate MP3/WAV/list files under `./work/tts_build/<out-stem>/` (`--work-root`), never on the Desktop. Delete that build directory after the final MP3 verifies; the Desktop gets only the finished `...-朗读版.mp3`.
4. Verify the merged output with `ffprobe` and a full `ffmpeg -v error -i out -f null -` decode. For a revised document, regenerate only the changed documents; when two filings share the change, run one delegate per document in parallel.
5. Do not put a build folder next to the Desktop output; treat the Desktop/output folder as delivery-only and keep work files in a temp directory.

## 增量缓存（改一段只重合成一段，长文更新首选）

When a long docx/MP3 may be revised repeatedly, do **not** use the delete-build-dir workflow. Use `scripts/edge_tts_incremental.py`; deleting build artifacts and rebuilding a multi-hour file for a one-word edit is wasteful.

1. Run with an explicit cache under workspace temp, never Desktop:
   ```bash
   uv run --no-project --with edge-tts python scripts/edge_tts_incremental.py \
     --text-file judgment.txt --out "./out/narration.mp3" \
     --voice zh-CN-YunyangNeural --rate=-5% --chunk-size 350 --workers 24 \
     --cache-root "./work/tts_cache"
   ```
2. Split text per paragraph (then sentence boundaries) so editing one paragraph only changes that paragraph's chunks. Each chunk is cached by SHA1(`voice|rate|text`); unchanged chunks are reused. Cached chunks are normalized 128 kbps MP3, and the final file is built by `-c copy` concat with cached 0.35 s silence — no full-file re-encode.
3. First run for a document synthesizes all chunks and seeds the cache; subsequent edits report `reused=N new=M` and only synthesize changed chunks. Keep the cache directory across runs; it is the point of the workflow.
4. Test/verify: after a cache exists, re-running unchanged should show `new=0` and finish in seconds (measured ~5.6 s for 363 chunks/5.6 h audio). Always verify final duration and `ffmpeg -v error -i out -f null -`.
5. Cache key includes voice/rate; changing voice/rate creates a fresh set. Keep `--out` stem stable so the cache directory name stays stable. Report reused/new counts and never put `_build` on Desktop.

## 修订版只重生成变化节（省时且口径一致）

When a docx is edited and a new narration is requested for the revised version:

1. Snapshot the docx into the work dir first (`cp` to `snap/`), dump/normalize/split from the snapshot, and re-check the Desktop file's md5 right before assembling — the source file may be saved again while delegates run. If md5 changed, re-diff and re-synthesize only the affected sections.
2. Split into the same section names as the previous run, then md5 each normalized `NN-*.txt` and compare against the previous run. Identical section text ⇒ identical audio: reuse the already-verified section MP3 instead of re-synthesizing. Only changed sections go to delegates (a 2-section diff needs just 2 delegates).
3. A revised paragraph can also make two previously-different sections identical (e.g. both docs now carry the same 1-2万元 wording); check both `old-court` and `old-proc` sources before deciding to synthesize.

## 拼接已归一化分节时不要再做整段 loudnorm

Each section MP3 is already loudnorm'd to −16 LUFS / −1.5 dBTP. Concatenating sections (decode to 44.1 kHz mono WAV, 0.8 s gaps, `-f concat`) and applying `loudnorm` a second time as a dynamic single pass pushes peaks to ≈ −0.1 dB (outside the −1…−2 dB baseline). Re-encode with `-c:a libmp3lame -b:a 128k -ar 44100 -ac 1` and no filter; measured mean ≈ −20 dB, max ≈ −1.3…−1.7 dB. Verify the final duration equals Σ(section durations) + gaps.

When overwriting an older Desktop narration built from an old version of the doc (same requested filename), copy the old MP3 to `temp/<work>/old-desktop-<date>/` first and delete the stale `<name>_build/` folder next to it.

## Pitfalls
- **Section files derived from a normalized Markdown script may keep leading `\u200b\t\t` paragraph indentation.** Strip that leading indentation from each section text before Edge TTS; leave the words, numbers, and punctuation unchanged. Otherwise the TTS engine may insert strange pauses at paragraph starts. Normalize the full document once first, then split; do not re-normalize each section independently.
- **Section set changes leave stale section MP3s.** If the document loses or merges a section (for example, the attachment list is removed) or headings change, delete the old section MP3s in the delivery folder before delegating a fresh batch. Otherwise obsolete files remain and get delivered as if current. Verify the final count and stems against the current heading list, not the previous run.
- **A folder path is not an audio delivery.** When the caller asks for the files (“交付给我”), send each MP3 as `MEDIA:` (labels for multiple section files), not merely a directory path or a table of filenames.
- **Section delegation must use unique stems/build dirs.** Parallel delegates writing to the same stem or a shared `_build` folder race and corrupt outputs; give each lane unique `--text-file`, `--out`, and verify after joining.
- **Native Windows ffmpeg/ffprobe cannot open MSYS paths.** `/c/Users/...` fails with "No such file or directory" even though `ls` shows the file; pass `C:/...` (forward slashes) or `cd` first and use bare filenames. This misdiagnoses as a missing file.
- **A `{ for …; do [ test ] && echo x; done; } > list.txt` group exits non-zero when the last test fails**, silently breaking an `&&` chain. End the group with `true;` or run assembly steps as separate commands.
- CBR MP3 of the same duration has the same byte size after loudnorm — don't use size to prove the normalize step ran; check mtime/volume instead.
- One giant `edge-tts` call is slower to retry and flattens prosody; per-paragraph chunks give natural pauses and clean re-generation of a failed section.
- Don't paraphrase legal/formal text to make it flow; normalize only pronunciation, then read verbatim. Note the edits to the user.
- **An MP3 is tied to the text version it was built from.** If the source document is edited after delivery, the old MP3 is stale. When a fresh reading version is required for every edit, rebuild from the current final text and overwrite the same output path — do not create `v2`/`v3` copies. Otherwise delete or archive the stale file. Re-verify duration and volume after rebuild.
- Keep the build dir out of the delivery folder (`<out-stem>_build/`) so chunks and WAVs don't clutter the user's workspace.
