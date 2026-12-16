#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Incremental parallel Edge TTS.

Per-paragraph/sentence chunks are cached by SHA1(voice|rate|text); only changed
chunks are synthesized on later runs. Final merge uses stream-copy concat.
"""
from __future__ import annotations
import argparse, asyncio, hashlib, re, shutil, subprocess, sys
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

def split_text(text: str, limit: int) -> list[tuple[str, str]]:
    paragraphs = [b.strip() for b in re.split(r"\n\s*\n+", text) if b.strip()]
    result = []
    for pi, para in enumerate(paragraphs):
        sents = [s.strip() for s in re.split(r"(?<=[。；;！？!?])", para) if s.strip()]
        cur = ""
        for sent in sents:
            while len(sent) > limit:
                cut = max(sent.rfind("，", 0, limit), sent.rfind("、", 0, limit))
                cut = limit if cut < limit * 0.5 else cut + 1
                piece, sent = sent[:cut].strip(), sent[cut:].strip()
                if cur:
                    result.append((cur, f"p{pi}")); cur = ""
                result.append((piece, f"p{pi}"))
            if len(cur) + len(sent) + 1 > limit and cur:
                result.append((cur, f"p{pi}")); cur = sent
            else:
                cur = (cur + " " + sent).strip() if cur else sent
        if cur:
            result.append((cur, f"p{pi}"))
    return result

async def synth_one(text: str, voice: str, rate: str, path: Path, sem: asyncio.Semaphore, attempts: int = 4) -> None:
    tmp = path.with_suffix(".raw.mp3")
    async with sem:
        err = None
        for _ in range(attempts):
            try:
                await edge_tts.Communicate(text, voice, rate=rate).save(str(tmp))
                if tmp.stat().st_size > 1500:
                    ffmpeg = find_exe("ffmpeg")
                    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", native(tmp),
                                    "-ar", "44100", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "128k",
                                    native(path)], check=True)
                    tmp.unlink(missing_ok=True)
                    if path.stat().st_size > 1500:
                        return
                err = RuntimeError("chunk too small")
            except Exception as exc:
                err = exc
            await asyncio.sleep(1.5)
        raise RuntimeError(f"TTS failed for {path.name}: {err}")

async def synth_pending(todo, voice, rate, workers):
    sem = asyncio.Semaphore(workers)
    tasks = [asyncio.create_task(synth_one(t, voice, rate, p, sem)) for t, p in todo]
    done = 0
    for coro in asyncio.as_completed(tasks):
        await coro; done += 1
        if done % 5 == 0 or done == len(tasks):
            print(f"synth {done}/{len(tasks)}", flush=True)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text-file", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--voice", default="zh-CN-YunyangNeural")
    ap.add_argument("--rate", default="-5%")
    ap.add_argument("--chunk-size", type=int, default=420)
    ap.add_argument("--workers", type=int, default=24)
    ap.add_argument("--gap", type=float, default=0.35)
    ap.add_argument("--cache-root", default=str(Path.home() / "AppData/Local/hermes/cache/tts_cache"))
    ap.add_argument("--merge-root", default=str(Path.home() / "AppData/Local/hermes/cache/tts_merge"))
    args = ap.parse_args()
    text = Path(args.text_file).read_text(encoding="utf-8")
    chunks = split_text(text, args.chunk_size)
    doc_key = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff_.-]", "_", Path(args.out).stem)
    cache = Path(args.cache_root) / doc_key; cache.mkdir(parents=True, exist_ok=True)
    out = Path(args.out).resolve()
    merge = Path(args.merge_root) / doc_key
    if merge.exists(): shutil.rmtree(merge)
    merge.mkdir(parents=True, exist_ok=True)
    todo, paths, reused = [], [], 0
    for chunk, _ in chunks:
        key = hashlib.sha1(f"{args.voice}|{args.rate}|{chunk}".encode("utf-8")).hexdigest()[:20]
        p = cache / f"{key}.mp3"
        paths.append(p)
        if p.exists() and p.stat().st_size > 1500: reused += 1
        else: todo.append((chunk, p))
    print(f"chunks={len(chunks)} reused={reused} new={len(todo)} workers={args.workers}", flush=True)
    if todo: asyncio.run(synth_pending(todo, args.voice, args.rate, args.workers))
    ffmpeg = find_exe("ffmpeg"); ffprobe = find_exe("ffprobe")
    sil = merge / "sil.mp3"
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                    "-i", "anullsrc=r=44100:cl=mono", "-t", str(args.gap),
                    "-c:a", "libmp3lame", "-b:a", "128k", "-ar", "44100", "-ac", "1", native(sil)], check=True)
    lines = []
    for i, p in enumerate(paths):
        lines.append("file '%s'" % native(p).replace("'", "'\\''"))
        if i < len(paths) - 1:
            lines.append("file '%s'" % native(sil).replace("'", "'\\''"))
    lst = merge / "list.txt"; lst.write_text("\n".join(lines) + "\n", encoding="utf-8")
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
                    "-i", native(lst), "-c", "copy", native(out)], check=True)
    dur = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", native(out)],
                         capture_output=True, text=True, check=True).stdout.strip()
    print(f"wrote {out} ({float(dur):.2f}s) cache={cache}", flush=True)
    shutil.rmtree(merge, ignore_errors=True)

if __name__ == "__main__":
    main()
