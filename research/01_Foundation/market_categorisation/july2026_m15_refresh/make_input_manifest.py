"""Pin the July-2026 recorder_v2 input tape: per-file sha256 + size.

The tape lives outside the repository (a Google-Drive folder), so the
freeze-inputs discipline is carried by this manifest instead of by git:
every recorder_*.jsonl.gz (plus MANIFEST.txt) is hashed byte-wise and the
result written to outputs/input_tape_manifest.json.

CREATION ONLY — verification lives in
categorise_m15_july2026.verify_input_tape, which checks the tape against
the COMMITTED manifest and refuses mismatches at analysis time.
Re-pinning over an existing manifest requires --force:

    python make_input_manifest.py [--raw-dir ...] [--force]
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


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-dir", default=r"G:\Meine Ablage\recorder_v2_raw")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent
                                         / "outputs" / "input_tape_manifest.json"))
    ap.add_argument("--force", action="store_true",
                    help="allow overwriting an existing manifest")
    args = ap.parse_args(argv)
    raw = Path(args.raw_dir)
    dest = Path(args.out)

    # CREATION is a distinct operation from VERIFICATION (which lives in
    # categorise_m15_july2026.verify_input_tape and refuses mismatches);
    # a creator that silently overwrites the committed expectation would
    # let a changed tape re-pin itself, so overwrite needs --force.
    if dest.exists() and not args.force:
        raise SystemExit(f"REFUSED: {dest} exists; pass --force to re-pin")

    files = sorted(raw.glob("recorder_*.jsonl.gz")) + [raw / "MANIFEST.txt"]
    entries = [{"name": f.name, "bytes": f.stat().st_size,
                "sha256": sha256_file(f)} for f in files]
    out = {"source_dir": str(raw), "n_files": len(entries), "files": entries}

    dest.parent.mkdir(parents=True, exist_ok=True)
    with open(dest, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, indent=2)
        fh.write("\n")
    print(f"pinned {len(entries)} files -> {dest}")


if __name__ == "__main__":
    main()
