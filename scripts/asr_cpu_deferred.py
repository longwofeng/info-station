#!/usr/bin/env python3
"""Deferred CPU ASR fallback using whisper.cpp base multilingual (~142 MB model).

Preparation only: no model download, installation, or inference occurs until
explicitly invoked with --enable-asr and local model/audio paths.
"""
import argparse
import json
import subprocess
from pathlib import Path

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--enable-asr", action="store_true")
    p.add_argument("--binary", type=Path, help="Existing whisper.cpp CLI binary")
    p.add_argument("--model", type=Path, help="Existing multilingual ggml-base.bin")
    p.add_argument("--audio", type=Path, help="Existing 16 kHz mono WAV")
    p.add_argument("--output-prefix", type=Path, default=Path("output/asr/subtitles"))
    args = p.parse_args()
    if not args.enable_asr:
        print(json.dumps({"status": "HOLD", "reason": "ASR_NOT_AUTHORIZED", "model_downloaded": False}))
        return
    if not all((args.binary, args.model, args.audio)):
        p.error("--binary, --model and --audio required with --enable-asr")
    for path in (args.binary, args.model, args.audio):
        if not path.is_file():
            p.error(f"missing file: {path}")
    args.output_prefix.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(args.binary), "-m", str(args.model), "-f", str(args.audio),
                    "-osrt", "-oj", "-of", str(args.output_prefix)], check=True)
    print(json.dumps({"status": "ASR_COMPLETED", "output_prefix": str(args.output_prefix)}))

if __name__ == "__main__":
    main()
