"""Pin the July-2026 recorder_v2 input tape: per-file sha256 + size.

The tape lives outside the repository (a Google-Drive folder), so the
freeze-inputs discipline is carried by this manifest instead of by git:
every recorder_*.jsonl.gz (plus MANIFEST.txt) is hashed byte-wise and the
result written to outputs/input_tape_manifest.json. Rerun to re-verify:

    python make_input_manifest.py [--raw-dir "G:/Meine Ablage/recorder_v2_raw"]
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-dir", default=r"G:\Meine Ablage\recorder_v2_raw")
    args = ap.parse_args()
    raw = Path(args.raw_dir)

    files = sorted(raw.glob("recorder_*.jsonl.gz")) + [raw / "MANIFEST.txt"]
    entries = [{"name": f.name, "bytes": f.stat().st_size,
                "sha256": sha256_file(f)} for f in files]
    out = {"source_dir": str(raw), "n_files": len(entries), "files": entries}

    dest = Path(__file__).resolve().parent / "outputs" / "input_tape_manifest.json"
    with open(dest, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, indent=2)
        fh.write("\n")
    print(f"pinned {len(entries)} files -> {dest}")


if __name__ == "__main__":
    main()
