"""Generate outputs/admission.json MECHANICALLY from a certified full-archive QA run (report §3.8 / §7).

Authority: the operator's DATA_MAP listing of 2026-10-05 (no second operator sign-off; Astra QMS #89
accepted this). The certifying QMS number is the independent review that certified the full QA.

usage: python make_admission.py <qa_out_dir> <report.md> <DATA_MAP.md> <archive_dir> <certifying_qms> <out_admission.json>

As run on 2026-10-06 (from the task folder, before the folder reorganisation, which moved the outputs
but not their bytes): qa_out_dir = the full-archive QA output, report = the r6 report version (now
outputs/admission/admission_bound_report_r6.md), certifying_qms = 90. The record it wrote is
outputs/admission/admission.json.

Binds: report canonical-LF sha, input-manifest canonical-LF sha, DATA_MAP canonical-LF sha, every v3
recorder file named in the manifest with its raw sha256 (cross-checked against the archive's
SHA256SUMS), and EVERY (cid, window_ts) that appears in any daily window ledger — including prefetched
and excluded context windows, because E1 refuses any encountered window that is not listed. Listing a
window never overrides an exclusion; the shared eligibility path applies the §4.3 exclusions again.
Refuses on any inconsistency (a cid with two window_ts, a manifest/archive hash mismatch, a v3 file
without a hash, a missing ledger). Writes with O_EXCL (never overwrites)."""
import hashlib, json, os, re, sys
from pathlib import Path

HEX = re.compile(r"^[0-9a-f]{64}$")


def lf_sha(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def main(qa_dir, report, data_map, archive, qms, out):
    qa_dir, archive = Path(qa_dir), Path(archive)
    manifest_path = qa_dir / "input_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    sums = {}
    for line in (archive / "SHA256SUMS").read_bytes().replace(b"\r\n", b"\n").decode("utf-8").splitlines():
        if line.strip():
            h, name = line.split(None, 1)
            sums[name.lstrip("*").strip()] = h.lower()
    files = []
    for f in manifest["files"]:
        if f.get("class") != "v3_recorder":
            continue
        h = f.get("sha256")
        if not (isinstance(h, str) and HEX.match(h)) or sums.get(f["name"]) != h:
            sys.exit(f"REFUSED: v3 file {f['name']} hash missing or not equal to the archive SHA256SUMS")
        files.append({"name": f["name"], "sha256": h})
    if not files:
        sys.exit("REFUSED: no v3 recorder files in the manifest")
    windows = {}
    days = sorted((qa_dir / "qa").glob("qa_*.json"))
    if not days:
        sys.exit("REFUSED: no daily QA reports")
    for p in days:
        c7 = json.loads(p.read_text(encoding="utf-8"))["7_contract_eligibility_diagnostics"]
        for w in c7["window_ledger"]:
            cid, wts = w["cid"], w["window_ts"]
            if not isinstance(wts, int) or isinstance(wts, bool):
                sys.exit(f"REFUSED: window {cid} has no integer window_ts ({wts!r}) in {p.name}")
            if windows.setdefault(cid, wts) != wts:
                sys.exit(f"REFUSED: cid {cid} has two window_ts ({windows[cid]} and {wts})")
    record = {
        "status": "granted",
        "qms": int(qms),
        "operator_directive_date": "2026-10-05",
        "authority": ("Operator directive 2026-10-05 listing the Task 7 capture as AUTHORITATIVE in DATA_MAP.md; "
                      "no second operator population sign-off (Astra QMS #89). qms = the independent review that "
                      "certified the full-archive QA. Generated mechanically by make_admission.py."),
        "data_map_sha256": lf_sha(data_map),
        "report_sha256": lf_sha(report),
        "input_manifest_sha256": lf_sha(manifest_path),
        "recorder_files": sorted(files, key=lambda x: x["name"]),
        "windows": [{"cid": c, "window_ts": t} for c, t in sorted(windows.items(), key=lambda kv: (kv[1], kv[0]))],
    }
    data = (json.dumps(record, indent=1, sort_keys=False) + "\n").encode("utf-8")
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    print(f"wrote {out}: {len(files)} recorder files, {len(windows)} windows, sha256 {hashlib.sha256(data).hexdigest()}")


if __name__ == "__main__":
    if len(sys.argv) != 7:
        sys.exit(__doc__)
    main(*sys.argv[1:])
