#!/usr/bin/env python3
"""Single-call DeepSeek TTS builder."""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path


def read_key():
    env = os.environ.get("DEEPSEEK_API_KEY")
    if env and env.strip():
        return env.strip()
    candidates = []
    local = os.environ.get("LOCALAPPDATA")
    if local:
        candidates.append(Path(local) / "hermes" / ".env")
    candidates += [
        Path.home() / ".config" / "hermes" / ".env",
        Path.home() / ".hermes" / ".env",
    ]
    for path in candidates:
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("DEEPSEEK_API_KEY="):
                value = line.split("=", 1)[1].strip().strip('"').strip("'")
                if value:
                    return value
    raise SystemExit("DEEPSEEK_API_KEY not found in environment or Hermes .env")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--text-file", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--voice", default="stella")
    parser.add_argument("--format", default="wav", choices=["wav", "pcm"])
    parser.add_argument("--timeout", type=int, default=300)
    args = parser.parse_args()

    text = Path(args.text_file).read_text(encoding="utf-8")
    if not text.strip():
        raise SystemExit("text file is empty")

    payload = {"text": text, "voice_id": args.voice, "format": args.format}
    request = urllib.request.Request(
        "https://api.deepseek.com/v1/tools/tts",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {read_key()}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=args.timeout) as response:
            status = response.status
            content_type = response.headers.get("Content-Type", "")
            raw = response.read()
    except urllib.error.HTTPError as exc:
        status = exc.code
        content_type = exc.headers.get("Content-Type", "")
        raw = exc.read()

    if status != 200:
        print(f"DeepSeek TTS failed: status={status} content-type={content_type}", file=sys.stderr)
        print(raw[:800].decode("utf-8", errors="replace"), file=sys.stderr)
        raise SystemExit(1)

    out = Path(args.out)
    out.write_bytes(raw)
    print(f"wrote {out} ({len(raw)} bytes, content-type={content_type}, voice={args.voice})")


if __name__ == "__main__":
    main()
