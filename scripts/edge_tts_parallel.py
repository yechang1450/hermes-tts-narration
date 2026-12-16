#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Parallel Edge TTS builder: split text into many short chunks, synthesize
with concurrent workers, join with short silence, loudness normalize, encode MP3."""
from __future__ import annotations
import argparse, asyncio, re, shutil, subprocess, sys
from pathlib import Path
import edge_tts

TOOL_ROOT = Path.home() / "AppData/Local/hermes/tools"


def find_exe(name: str) -> str:
    exe = shutil.which(name)
    if exe:
        return exe
    for p in sorted(TOOL_ROOT.glob(f"ffmpeg-*/bin/{name}.exe")):
        return str(p)
    sys.exit(f"{name} not found")


def native(p: Path) -> str:
    return p.resolve().as_posix()


def split_text(text: str, limit: int) -> list[str]:
    blocks = [b.strip() for b in re.split(r"\n\s*\n+", text) if b.strip()]
    chunks, cur = [], ""
    for block in blocks:
        sentences = re.split(r"(?<=[。；;！？!?])", block)
        for sent in sentences:
            sent = sent.strip()
            if not sent:
                continue
            while len(sent) > limit:
                cut = max(sent.rfind("，", 0, limit), sent.rfind("、", 0, limit))
                if cut < limit * 0.5:
                    cut = limit
                else:
                    cut += 1
                piece, sent = sent[:cut].strip(), sent[cut:].strip()
                if cur:
                    chunks.append(cur); cur = ""
                chunks.append(piece)
            if len(cur) + len(sent) + 1 > limit and cur:
                chunks.append(cur); cur = sent
            else:
                cur = (cur + " " + sent).strip() if cur else sent
    if cur:
        chunks.append(cur)
    return chunks


async def synth_one(text: str, voice: str, rate: str, path: Path, sem: asyncio.Semaphore, attempts: int = 4) -> None:
    async with sem:
        err = None
        for _ in range(attempts):
            try:
                await edge_tts.Communicate(text, voice, rate=rate).save(str(path))
                if path.stat().st_size > 1500:
                    return
                err = RuntimeError("chunk smaller than 1.5 KB")
            except Exception as exc:
                err = exc
            await asyncio.sleep(1.5)
        raise RuntimeError(f"TTS failed for {path.name}: {err}")


async def synth_all(chunks: list[str], voice: str, rate: str, work: Path, workers: int) -> list[Path]:
    sem = asyncio.Semaphore(workers)
    paths = [work / f"p{i:03d}.mp3" for i in range(len(chunks))]
    tasks = [asyncio.create_task(synth_one(t, voice, rate, p, sem)) for t, p in zip(chunks, paths)]
    done = 0
    for coro in asyncio.as_completed(tasks):
        await coro
        done += 1
        if done % 5 == 0 or done == len(tasks):
            print(f"synth {done}/{len(tasks)}", flush=True)
    return paths


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text-file", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--voice", default="zh-CN-YunyangNeural")
    ap.add_argument("--rate", default="-5%")
    ap.add_argument("--chunk-size", type=int, default=420)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--gap", type=float, default=0.35)
    ap.add_argument("--work-root", default=str(Path.home() / ".hermes" / "cache" / "tts_build"))
    ap.add_argument("--keep-work", action="store_true")
    args = ap.parse_args()

    text = Path(args.text_file).read_text(encoding="utf-8")
    chunks = split_text(text, args.chunk_size)
    if not chunks:
        sys.exit("no chunks")
    out = Path(args.out).resolve()
    work = Path(args.work_root) / out.stem
    work.mkdir(parents=True, exist_ok=True)
    print(f"chunks={len(chunks)} workers={args.workers} chars={sum(map(len,chunks))}", flush=True)
    paths = asyncio.run(synth_all(chunks, args.voice, args.rate, work, args.workers))
    ffmpeg = find_exe("ffmpeg"); ffprobe = find_exe("ffprobe")
    wavs = []
    for i, p in enumerate(paths):
        w = work / f"p{i:03d}.wav"
        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", native(p),
                        "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", native(w)], check=True)
        wavs.append(w)
    sil = work / "sil.wav"
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                    "-i", "anullsrc=r=44100:cl=mono", "-t", str(args.gap),
                    "-c:a", "pcm_s16le", native(sil)], check=True)
    lines = []
    for i, w in enumerate(wavs):
        lines.append("file '%s'" % native(w).replace("'", "'\\''"))
        if i < len(wavs) - 1:
            lines.append("file '%s'" % native(sil))
    lst = work / "list.txt"; lst.write_text("\n".join(lines) + "\n", encoding="utf-8")
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
                    "-i", native(lst), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
                    "-c:a", "libmp3lame", "-b:a", "128k", "-ar", "44100", "-ac", "1", native(out)], check=True)
    dur = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", native(out)],
                         capture_output=True, text=True, check=True).stdout.strip()
    print(f"wrote {out} ({float(dur):.2f}s)", flush=True)
    if not args.keep_work:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
