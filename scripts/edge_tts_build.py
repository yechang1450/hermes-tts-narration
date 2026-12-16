#!/usr/bin/env python3
"""Build one narration MP3 from a text file via Edge TTS + ffmpeg.

Usage:
  uv run --no-project --with edge-tts python edge_tts_build.py \\
      --text-file script.txt --out narration.mp3 \\
      --voice zh-CN-YunyangNeural --rate=-5%

Paragraphs are blank-line separated and synthesized one by one (stable
prosody, per-chunk retry), joined with a short silence, then loudness
normalized (-16 LUFS, -1.5 dBTP) and encoded to 128 kbps mono 44.1 kHz.
"""
from __future__ import annotations

import argparse
import asyncio
import re
import shutil
import subprocess
import sys
from pathlib import Path

import edge_tts

TOOL_ROOT = Path.home() / "AppData/Local/hermes/tools"


def find_exe(name: str) -> str:
    """ffmpeg/ffprobe from PATH, else the Hermes bundled tools dir."""
    exe = shutil.which(name)
    if exe:
        return exe
    for p in sorted(TOOL_ROOT.glob(f"ffmpeg-*/bin/{name}.exe")):
        return str(p)
    sys.exit(f"{name} not found; install ffmpeg or add the Hermes tools bin to PATH")


def native(p: Path) -> str:
    """Forward-slash absolute path — native Windows ffmpeg rejects /c/... MSYS paths."""
    return p.resolve().as_posix()


async def synth(text: str, voice: str, rate: str, path: Path, attempts: int = 3) -> None:
    err: object = None
    for _ in range(attempts):
        try:
            await edge_tts.Communicate(text, voice, rate=rate).save(str(path))
            if path.stat().st_size > 2000:
                return
            err = RuntimeError("chunk smaller than 2 KB — treating as failure")
        except Exception as exc:  # websocket/network hiccups are normal
            err = exc
        await asyncio.sleep(2)
    raise RuntimeError(f"TTS failed for {path.name}: {err}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--text-file", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--voice", default="zh-CN-YunyangNeural")
    ap.add_argument("--rate", default="-5%")
    ap.add_argument("--gap", type=float, default=0.4, help="silence between paragraphs, seconds")
    args = ap.parse_args()

    text = Path(args.text_file).read_text(encoding="utf-8")
    paras = [p.strip() for p in re.split(r"\n\s*\n+", text) if p.strip()]
    if not paras:
        sys.exit("no paragraphs found")

    out = Path(args.out).resolve()
    work = out.parent / f"{out.stem}_build"
    work.mkdir(parents=True, exist_ok=True)

    chunks: list[Path] = []
    for i, para in enumerate(paras):
        p = work / f"p{i:02d}.mp3"
        asyncio.run(synth(para, args.voice, args.rate, p))
        print(f"chunk {i:02d}: {len(para)} chars, {p.stat().st_size} bytes", flush=True)
        chunks.append(p)

    ffmpeg = find_exe("ffmpeg")
    ffprobe = find_exe("ffprobe")

    wavs: list[Path] = []
    for i, p in enumerate(chunks):
        w = work / f"p{i:02d}.wav"
        subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", native(p),
             "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", native(w)],
            check=True,
        )
        wavs.append(w)

    sil = work / "sil.wav"
    subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
         "-i", "anullsrc=r=44100:cl=mono", "-t", str(args.gap),
         "-c:a", "pcm_s16le", native(sil)],
        check=True,
    )

    lines: list[str] = []
    for i, w in enumerate(wavs):
        lines.append("file '%s'" % native(w).replace("'", "'\\''"))
        if i < len(wavs) - 1:
            lines.append("file '%s'" % native(sil))
    listing = work / "list.txt"
    listing.write_text("\n".join(lines) + "\n", encoding="utf-8")

    subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat",
         "-safe", "0", "-i", native(listing),
         "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
         "-c:a", "libmp3lame", "-b:a", "128k", "-ar", "44100", "-ac", "1", native(out)],
        check=True,
    )

    dur = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", native(out)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    print(f"wrote {out} ({float(dur):.2f}s)")


if __name__ == "__main__":
    main()
