# Hermes TTS Narration Skill

A practical Hermes Agent skill for turning long Chinese documents into a single playable MP3 with **free Edge TTS**, **parallel chunk synthesis**, and an **incremental cache** that only regenerates changed paragraphs.

The skill is designed for long legal filings, reports, articles, and other documents that are edited repeatedly. The initial run builds a cache; later edits reuse unchanged audio chunks and only re-synthesize the changed parts.

## Features

- **Free Edge TTS by default** — no API key or per-character billing.
- **Multiple output strategies**
  - `scripts/edge_tts_build.py` — sequential, paragraph-by-paragraph synthesis with retries and loudness normalization.
  - `scripts/edge_tts_parallel.py` — split long text into many small chunks, synthesize with concurrent workers, then merge.
  - `scripts/edge_tts_incremental.py` — per-paragraph/per-sentence content-hash cache; after an edit, only changed chunks are synthesized.
- **Optional DeepSeek TTS path** — `scripts/deepseek_tts_build.py` for explicitly requested short passages; no key is stored in the repository.
- **Chinese narration normalization guide** — numbers, dates, case numbers, IDs, bank-card numbers, acronyms, and common TTS homoglyphs.
- **Verification commands** — `ffprobe` duration/bitrate checks and full `ffmpeg` decode checks.
- **Clean output policy** — work files and caches stay outside the delivery folder; the delivery folder receives only final MP3 files.

## Repository layout

```text
.
├── SKILL.md
├── references/
│   └── chinese-tts-normalization.md
├── scripts/
│   ├── edge_tts_build.py
│   ├── edge_tts_parallel.py
│   ├── edge_tts_incremental.py
│   └── deepseek_tts_build.py
├── LICENSE
└── README.md
```

## Requirements

- Python 3.10+
- [`uv`](https://github.com/astral-sh/uv) (recommended) or a Python environment with `edge-tts`
- `ffmpeg` and `ffprobe` on `PATH`
- Internet access for Edge TTS synthesis

The scripts also look for ffmpeg under `~/AppData/Local/hermes/tools/ffmpeg-*/bin/` on Windows.

## Quick start

### 1. Basic sequential narration

Prepare a UTF-8 text file whose paragraphs are separated by blank lines:

```bash
uv run --no-project --with edge-tts python scripts/edge_tts_build.py \
  --text-file script.txt \
  --out narration.mp3 \
  --voice zh-CN-YunyangNeural \
  --rate=-5%
```

### 2. Parallel chunk synthesis

```bash
uv run --no-project --with edge-tts python scripts/edge_tts_parallel.py \
  --text-file script.txt \
  --out narration.mp3 \
  --voice zh-CN-YunyangNeural \
  --rate=-5% \
  --chunk-size 300 \
  --workers 24 \
  --work-root ./work/tts_build
```

`--workers` should approximately match the number of chunks for a small document, or be raised to 24–32 for long documents once the service tolerates the concurrency level. More workers than chunks adds no benefit.

### 3. Incremental cache (recommended for edited documents)

```bash
uv run --no-project --with edge-tts python scripts/edge_tts_incremental.py \
  --text-file script.txt \
  --out narration.mp3 \
  --voice zh-CN-YunyangNeural \
  --rate=-5% \
  --chunk-size 350 \
  --workers 24 \
  --cache-root ./work/tts_cache
```

First run:

```text
chunks=363 reused=0 new=363 workers=24
```

After editing one paragraph:

```text
chunks=363 reused=361 new=2 workers=24
```

Only the changed chunks are sent to Edge TTS; the rest are loaded from `tts_cache`. The merge step uses stream-copy concatenation, so rebuilding the final MP3 does not re-encode the whole recording.

The cache key is `SHA1(voice|rate|chunk_text)`. Changing the voice or rate naturally creates a new cache set. Keep the output filename stem stable to reuse the same cache directory.

## Text normalization before synthesis

Raw digits and identifiers are often read incorrectly by TTS. Normalize the **spoken form** before running any of the scripts:

- `2016、2017年` → `二零一六年、二零一七年`
- `169船` → `一六九船`
- `（2020）京0101刑初123号` → `二零二零年京零一零一刑初一二三号`
- `110101199001011234` → `一一零一零一、一九九零零一零一、一二三四`
- `AIS` → `A I S`
- `GPS` → `G P S`

See [`references/chinese-tts-normalization.md`](references/chinese-tts-normalization.md) for the full checklist, replacement-order pitfalls, and a post-normalization Arabic-digit audit.

## Verification

Always check the produced file rather than assuming success:

```bash
ffprobe -v error -show_entries format=duration,size,bit_rate -of default=nw=1 narration.mp3
ffmpeg -v error -i narration.mp3 -f null - && echo DECODE_OK
```

For zh-CN at `-5%`, speech runs roughly 4.5–5 characters per second. A chunk that is twice as long or half as long as expected usually indicates truncation or a skipped paragraph.

## Using as a Hermes skill

Copy the repository directory into Hermes's skill directory, for example:

```text
~/.hermes/skills/media/tts-narration/
```

or on Windows:

```text
%LOCALAPPDATA%\hermes\skills\media\tts-narration\
```

Hermes discovers `SKILL.md` and exposes the skill when a narration/TTS task is requested. The bundled scripts are runnable directly from the skill directory.

## Design notes

- **Do not put build directories next to delivered MP3s.** Use a temp/cache directory and leave only the final MP3 in the delivery folder.
- **Incremental cache is paragraph-stable.** Splitting happens per paragraph and then at sentence boundaries, so editing one paragraph does not invalidate chunks from other paragraphs.
- **Cache separately from merge work.** Chunk MP3s are persistent cache; WAV/list/merge files are temporary and removed after success.
- **Large files are slow to re-encode.** The incremental script encodes each new chunk once and uses `ffmpeg -f concat -c copy` for the final assembly.
- **Preserve the source text.** Normalize pronunciation only; do not paraphrase legal or formal text.

## License

MIT — see [`LICENSE`](LICENSE).
