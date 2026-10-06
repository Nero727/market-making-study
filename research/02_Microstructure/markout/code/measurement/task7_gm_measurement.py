"""Task 7 E1: admitted notification-level signed reference-midpoint descriptions.

QMS 86 builder implementation, not independently certified. Eligibility, complete-window
input, clocks, lifecycle and the sole CONTRACT live in task7_eligibility. This module
adds revisions, statistics and deterministic tables. It never infers source admission.

CLI requires --manifest, --archive-pin, --out-dir; --admission, --report and --data-map
default to admission.json, report.md and DATA_MAP.md beside the manifest. Admission cites
the operator's source directive and the certifying QA review, and binds report and manifest
canonical-LF hashes, explicit recorder files and explicit (cid, window_ts) windows.
--days restricts admitted file dates. A validated context is required by Engine itself.
No output directory is created until gates and measurement-input validation pass.
All inputs are read-only. Outputs are UTF-8 LF; run_log.json alone is nondeterministic.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import math
import os
import re
import sys
import time
from array import array
from collections import Counter, defaultdict
from datetime import datetime, timezone, date
from fractions import Fraction
from pathlib import Path
from dataclasses import dataclass
from decimal import Decimal
# Folder layout (operator request 2026-10-06): the shared section-4 module lives in code/shared/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "shared"))
import task7_eligibility as eligibility  # noqa: E402
from task7_eligibility import (
    CONTRACT, RULES, LEGS, SIDES, UNDEFINED, HORIZONS, HORIZON_KEYS,
    PRICE_BAND_LABELS, TTE_BAND_LABELS, ERA_LABELS, PRECEDENCE,
)
# Compatibility re-exports for pure-selector callers; implementations exist only in eligibility.
for _name in eligibility.__all__:
    if _name not in globals():
        globals()[_name] = getattr(eligibility, _name)
BASES = CONTRACT['eligibility_basis']
WEIGHTINGS = CONTRACT['weighting']
STATISTICS = CONTRACT['statistics']
BASELINE_REASONS = PRECEDENCE['baseline']
HORIZON_REASONS = tuple(dict.fromkeys(PRECEDENCE['clock'] + PRECEDENCE['event']))
ENDPOINT_CODES = (None,) + tuple(dict.fromkeys(BASELINE_REASONS + HORIZON_REASONS))
ENDPOINT_CODE_OF = {x:i for i,x in enumerate(ENDPOINT_CODES)}
EXCL_OUTSIDE_NOMINAL, EXCL_TS_MISSING = 1, 2
REQUIRED_MANIFEST_KEYS = (
    "archive_path_resolved",
    "sha256sums.canonical_lf_sha256",
    "files",
    "files[].name",
    "files[].class",
    "files[].sha256",
    "files[].session_id",
    "files[].date",
    "sessions",
)
ADMITTED_FILE_CLASS = "v3_recorder"
ADMISSION_GRANTED = "granted"
ADMISSION_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
SHA256SUMS_LINE_RE = re.compile(r"^([0-9a-fA-F]{64})\s+\*?(.+?)\s*$")
DAY_RE = re.compile(r"^\d{8}$")
GENERATOR = "task7_gm_measurement.py"


class Refused(Exception):
    """Raised when a gate refuses the run (manifest, admission, pin, archive,
    selection or output location).  Nothing has been written when it is raised."""


# --------------------------------------------------------------------------
# elementary predicates
# --------------------------------------------------------------------------
def sign_of(side):
    """Section 4.4: "sign s_i = +1 (BUY) or -1 (SELL)"; None for any other side value."""
    if side == "BUY":
        return 1
    if side == "SELL":
        return -1
    return None


def rev(side, m0, mh):
    """Section 4.4: "rev_i(h) = s_i * (m_h - m_0)" for a notification with sign s_i, eligible
    reference mid m_0 and a defined m_h; None when any of the three is undefined.

    Float convenience form only.  The measurement uses rev_from_rows (QMS #91 B1): binary midpoints
    such as (0.39 + 0.44) / 2 = 0.41500000000000004 turn an exactly-zero revision into a tiny
    signed value, which a strict `rev > 0` would count as positive."""
    s = sign_of(side)
    if s is None or m0 is None or mh is None:
        return None
    return s * (mh - m0)


def _price(x) -> Decimal:
    """The recorded quote price as an exact decimal.  Recorder prices are JSON numbers parsed to
    Python floats; repr() of such a float is the shortest decimal that round-trips, i.e. the price as
    written (0.39 -> '0.39', 0.991 -> '0.991').  Callers pass only book-eligible (finite, numeric,
    non-boolean) prices."""
    return Decimal(repr(x))


def rev_from_rows(side, row0, rowh):
    """Section 4.4: "rev_i(h) = s_i * (m_h - m_0)", computed in EXACT decimal arithmetic from the
    recorded bid/ask of the baseline row and the horizon row (QMS #91 B1).  m = (bid + ask) / 2 is
    exact in decimal, so equal midpoints give exactly 0.0 and every non-zero revision keeps its exact
    sign; the result is converted to the nearest float only after the subtraction.  None when the
    side has no sign or a row is missing."""
    s = sign_of(side)
    if s is None or row0 is None or rowh is None:
        return None
    twice = (_price(rowh["bid"]) + _price(rowh["ask"])) - (_price(row0["bid"]) + _price(row0["ask"]))
    return s * float(twice / 2) + 0.0      # + 0.0 turns a signed zero (-0.0) into 0.0


def spread_from_row(row):
    """Section 4.1: "spread = ask - bid", in exact decimal arithmetic from the recorded prices, then
    converted to the nearest float (0.44 - 0.39 = 0.05, not 0.04999999999999999)."""
    return float(_price(row["ask"]) - _price(row["bid"]))


# --------------------------------------------------------------------------
# statistics (section 4.5) -- one function per statistic, exact weights
# --------------------------------------------------------------------------
def window_equal_weights(window_ids):
    """Section 4.5: "window_equal -- each notification weighted 1 / (W * n_w) where W is the number of
    contributing windows in the cell and n_w the number of eligible notifications of its window in
    the cell".  Returns (integer weights, integer total) with weight_i / total == 1 / (W * n_w_i)
    exactly: L = lcm of the n_w, weight_i = L / n_w_i, total = W * L.
    The integers are exact but unbounded: unequal window sizes make L huge (QMS #85: 750 windows of
    1..750 notifications give L = lcm(1..750), 1077 bits, beyond float range).  So they are never
    converted to float on their own: the quantile and share_positive stay in integer arithmetic and
    the means use only the exact ratio total / weight_i = W * n_w_i (see _normalized_fsum).  The
    notifications of one window share one int object.
    """
    n_w = Counter(window_ids)
    W = len(n_w)
    L = math.lcm(*n_w.values()) if n_w else 1
    per_window = {w: L // n for w, n in n_w.items()}
    weights = [per_window[w] for w in window_ids]
    return weights, W * L


def pooled_weights(n):
    """Section 4.5: "pooled -- 1 / N with N the cell's eligible notifications". """
    return [1] * n, n


def _normalized_fsum(xs, weights, total):
    """sum_i (weight_i / total) * x_i from normalized weights, never converting a weight or the total
    to float on its own (QMS #85: w * x with a 1077-bit int w raised OverflowError).  Observations that
    share a weight are summed with math.fsum and each group sum is divided by total / weight -- a ratio
    of two Python ints, correctly rounded at any size, and exactly W * n_w under window_equal and N
    under pooled.  Under window_equal the groups are the window-size classes, so the result is the
    mean of per-window means, sum_w mean_w / W; under pooled it is fsum(xs) / N, as before.
    Zero-weight observations contribute nothing."""
    groups = defaultdict(list)
    for x, w in zip(xs, weights):
        groups[w].append(x)
    return math.fsum(math.fsum(g) / (total / w) for w, g in groups.items() if w)


def weighted_mean(values, weights, total):
    """Weighted mean sum(w_i v_i) / total of the cell's revisions (section 4.5 `mean`), from
    normalized weights (_normalized_fsum)."""
    return _normalized_fsum(values, weights, total)


def weighted_quantile(values, weights, total, q: Fraction):
    """Section 4.5: "Quantiles use the weighted inverse empirical CDF: Q(q) = the smallest observed
    value whose cumulative normalized weight is >= q."  Exact: the cumulative integer weight of all
    observations <= v is compared with q * total in rational arithmetic (no float rounding)."""
    by_value = defaultdict(int)
    for v, w in zip(values, weights):
        by_value[v] += w
    cum = 0
    for v in sorted(by_value):
        cum += by_value[v]
        if cum * q.denominator >= q.numerator * total:
            return v
    return None                                   # unreachable for a non-empty cell


def share_positive(values, weights, total):
    """Section 4.5: "share_positive = weighted share of rev > 0 (zeros count as not positive)."  The
    numerator is an exact integer sum and int / int true division rounds the exact ratio once, at any
    size."""
    return sum(w for v, w in zip(values, weights) if v > 0) / total


def mean_rev_over_spread(values, spreads, weights, total):
    """Section 4.5: "mean_rev_over_spread = weighted mean of rev_i / spread_i (a mean of ratios;
    spread_i is the baseline spread of the MEASUREMENT rule -- the rule whose revision is reported --
    and is never replaced by R's spread under rule_common, where only the band labels come from R)."
    The ratios are averaged with normalized weights (_normalized_fsum)."""
    return _normalized_fsum([v / s for v, s in zip(values, spreads)], weights, total)


def cell_statistics(values, spreads, window_ids, weighting):
    """Section 4.5 statistics of one cell under one weighting.  "A cell with n_notifications < 20 or
    n_windows < 5 is counts_only: the two counts are reported and the other statistics are blank. An
    empty cell is reported with zeros for the counts and blanks elsewhere."  Returns
    ({statistic: value or None}, cell_status).
    """
    n = len(values)
    W = len(set(window_ids))
    out = {s: None for s in STATISTICS}
    out["n_notifications"] = n
    out["n_windows"] = W
    if n == 0:
        return out, "empty"
    if n < CONTRACT["counts_only_if_n_notifications_below"] or W < CONTRACT["counts_only_if_n_windows_below"]:
        return out, "counts_only"                 # section 4.5 counts_only rule
    if weighting == "window_equal":
        weights, total = window_equal_weights(window_ids)
    elif weighting == "pooled":
        weights, total = pooled_weights(n)
    else:
        raise ValueError(f"unknown weighting {weighting!r}")
    out["mean"] = weighted_mean(values, weights, total)
    for name, (num, den) in CONTRACT["quantile_points"].items():
        out[name] = weighted_quantile(values, weights, total, Fraction(num, den))
    out["share_positive"] = share_positive(values, weights, total)
    out["mean_rev_over_spread"] = mean_rev_over_spread(values, spreads, weights, total)
    return out, "ok"


# --------------------------------------------------------------------------
# serialization (section 4.5)
# --------------------------------------------------------------------------
def fmt_value(x) -> str:
    """Section 4.5: counts as exact integers; derived statistics as decimal strings with 6
    significant digits (format(x, '.6g'), -0 normalized to 0); blanks as the empty string."""
    if x is None:
        return ""
    if isinstance(x, bool):
        return "1" if x else "0"
    if isinstance(x, int):
        return str(x)
    if isinstance(x, float):
        if not math.isfinite(x):
            return ""
        s = format(x, f".{CONTRACT['sig_digits']}g")
        return "0" if s == "-0" else s
    return str(x)


def fmt_stamp(x) -> str:
    """A raw input timestamp (never a derived statistic): full precision, or blank."""
    if x is None:
        return ""
    if isinstance(x, float):
        return repr(x) if math.isfinite(x) else ""
    return str(x)


def utc(t):
    if t is None:
        return ""
    return datetime.fromtimestamp(float(t), timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def open_exclusive(path: Path):
    """Create an output file that must not exist yet (O_CREAT | O_EXCL), UTF-8, LF, no BOM."""
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0))
    return os.fdopen(fd, "w", encoding="utf-8", newline="")


def write_csv(path: Path, columns, rows):
    """Rows are lists of already-formatted strings; LF line endings."""
    with open_exclusive(path) as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(columns)
        for r in rows:
            w.writerow(r)


def write_json(path: Path, obj):
    with open_exclusive(path) as fh:
        fh.write(json.dumps(obj, sort_keys=True, indent=1, ensure_ascii=True, allow_nan=False) + "\n")


# --------------------------------------------------------------------------
# gates: manifest keys, admission interlock, pins, archive hashes
# --------------------------------------------------------------------------
def sha256_bytes_of_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_canonical_lf(data: bytes) -> str:
    """sha256 of text bytes with CRLF normalised to LF (the SHA256SUMS self-pin)."""
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def read_manifest(path: Path):
    """Return (raw bytes, parsed dict).  The bytes are copied verbatim into the outputs."""
    if not path.is_file():
        raise Refused(f"manifest not found: {path}")
    raw = path.read_bytes()
    try:
        obj = json.loads(raw)
    except ValueError as exc:
        raise Refused(f"manifest is not valid JSON: {path}: {exc}")
    if not isinstance(obj, dict):
        raise Refused(f"manifest is not a JSON object: {path}")
    return raw, obj


def missing_manifest_keys(manifest) -> list:
    """Every entry of REQUIRED_MANIFEST_KEYS that the manifest lacks (dotted = nested,
    'files[].k' = required in every entry of the files list)."""
    missing = []
    for key in REQUIRED_MANIFEST_KEYS:
        if key.startswith("files[]."):
            sub = key[len("files[]."):]
            files = manifest.get("files")
            if not isinstance(files, list):
                if "files" not in missing:
                    missing.append("files")
                continue
            for i, f in enumerate(files):
                if not isinstance(f, dict) or sub not in f:
                    missing.append(f"files[{i}].{sub}")
            continue
        node = manifest
        ok = True
        for part in key.split("."):
            if isinstance(node, dict) and part in node:
                node = node[part]
            else:
                ok = False
                break
        if not ok:
            missing.append(key)
    return missing


def gate_manifest_keys(manifest):
    missing = missing_manifest_keys(manifest)
    if missing:
        raise Refused("manifest lacks required key(s): " + ", ".join(missing)
                      + f" (required: {', '.join(REQUIRED_MANIFEST_KEYS)})")


_CONTEXT_SEAL = object()


@dataclass(frozen=True)
class AdmissionContext:
    """Validator-issued accidental-misuse guard, not a Python security boundary."""

    archive: Path
    files: tuple
    windows: frozenset
    manifest: dict
    record: dict
    manifest_bytes: bytes
    seal: object


def validate_admission(manifest_path, admission_path, report_path, archive_pin, days=None,
                       data_map_path=None, archive_path=None):
    raw, manifest = read_manifest(Path(manifest_path))
    gate_manifest_keys(manifest)
    names = [f["name"] for f in manifest["files"]]
    if len(names) != len(set(names)):
        raise Refused("manifest lists a file twice")
    try:
        adm = json.loads(Path(admission_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Refused(f"admission record absent or invalid: {e}") from e
    if not isinstance(adm, dict) or adm.get("status") != "granted":
        raise Refused("source admission.status not granted")
    if not eligibility.is_strict_int(adm.get("qms")) or adm["qms"] <= 0:
        raise Refused("admission qms must be a positive integer")
    try:
        d = adm["operator_directive_date"]
        parsed = date.fromisoformat(d)
        if parsed.isoformat() != d:
            raise ValueError("noncanonical date")
    except (KeyError, TypeError, ValueError) as e:
        raise Refused("admission operator_directive_date must be an actual YYYY-MM-DD date") from e
    # The operator authorized this source in DATA_MAP; qms names the independent
    # full-QA certification, not a second operator decision on the retained windows.
    try:
        listing = Path(data_map_path or Path(manifest_path).parent / "DATA_MAP.md").read_bytes()
    except OSError as e:
        raise Refused(f"admission DATA_MAP listing unavailable: {e}") from e
    if adm.get("data_map_sha256") != sha256_canonical_lf(listing):
        raise Refused("admission data_map_sha256 does not bind supplied DATA_MAP listing")
    try:
        report_bytes = Path(report_path).read_bytes()
    except OSError as e:
        raise Refused(f"approval report unavailable: {e}") from e
    if adm.get("report_sha256") != sha256_canonical_lf(report_bytes):
        raise Refused("admission report_sha256 does not bind supplied report")
    if adm.get("input_manifest_sha256") != sha256_canonical_lf(raw):
        raise Refused("input_manifest_sha256 does not bind supplied manifest")
    pin = gate_pin_equality(manifest, archive_pin)
    # A location override does not alter approved manifest bytes or source identity.
    archive = Path(archive_path or manifest["archive_path_resolved"]).resolve(strict=True)
    verified = gate_archive(archive, pin)
    records = adm.get("recorder_files")
    if not isinstance(records, list) or not records:
        raise Refused("explicit admitted recorder files required; classification is not admission")
    byname = {f["name"]: f for f in manifest["files"]}
    approved = []
    seen = set()
    for x in records:
        if not isinstance(x, dict):
            raise Refused("invalid admitted recorder file")
        name = x.get("name")
        f = byname.get(name)
        if name in seen:
            raise Refused("admission lists a file twice")
        seen.add(name)
        if (
            not f
            or f.get("class") != "v3_recorder"
            or name not in verified
            or not isinstance(x.get("sha256"), str)
            or not SHA256_HEX_RE.fullmatch(x["sha256"])
            or not isinstance(f.get("sha256"), str)
            or not SHA256_HEX_RE.fullmatch(f["sha256"])
            or x["sha256"] != verified[name]
            or f["sha256"] != verified[name]
        ):
            raise Refused(f"admitted recorder file manifest sha256 / archive identity mismatch: {name}")
        approved.append(f)
    if days is not None:
        if set(days) - {f["date"] for f in approved}:
            raise Refused(f"requested inputs outside admitted file population: {sorted(days)}")
        approved = [f for f in approved if f["date"] in days]
    windows = adm.get("windows")
    if not isinstance(windows, list) or not windows:
        raise Refused("explicit admitted windows required")
    pairs = set()
    for w in windows:
        if (
            not isinstance(w, dict)
            or not isinstance(w.get("cid"), str)
            or not w["cid"]
            or not eligibility.is_strict_int(w.get("window_ts"))
        ):
            raise Refused("invalid admitted window identity")
        pair = (w["cid"], w["window_ts"])
        if pair in pairs:
            raise Refused("admission lists a window twice")
        pairs.add(pair)
    if len({p[0] for p in pairs}) != len(pairs):
        raise Refused("conflicting admitted cid identities")
    # Both clients use exactly the same file ordering and validate file-name session identity.
    inputs = eligibility.contract_file_order(
        [eligibility.InputFile(archive / f["name"], f["name"], str(f["session_id"]), verified[f["name"]]) for f in approved]
    )
    return AdmissionContext(archive, tuple(inputs), frozenset(pairs), manifest, adm, raw, _CONTEXT_SEAL)


def gate_pin_equality(manifest, archive_pin_arg) -> str:
    pin = archive_pin_arg.strip().lower()
    if not SHA256_HEX_RE.match(pin):
        raise Refused(f"--archive-pin is not a 64-hex sha256: {archive_pin_arg!r}")
    manifest_pin = str(manifest["sha256sums"]["canonical_lf_sha256"]).strip().lower()
    if manifest_pin != pin:
        raise Refused(f"--archive-pin {pin} does not equal the manifest's SHA256SUMS self-pin {manifest_pin}")
    return pin


def read_sha256sums(archive: Path):
    """Parse SHA256SUMS -> (ordered list of (name, sha256), raw bytes); refuses names that
    escape the directory and names listed twice."""
    path = archive / "SHA256SUMS"
    if not path.is_file():
        raise Refused(f"SHA256SUMS not found in {archive}")
    raw = path.read_bytes()
    entries, seen = [], {}
    for lineno, line in enumerate(raw.replace(b"\r\n", b"\n").decode("utf-8").split("\n"), 1):
        if not line.strip():
            continue
        m = SHA256SUMS_LINE_RE.match(line)
        if not m:
            raise Refused(f"SHA256SUMS line {lineno} is not '<sha256> *<name>': {line!r}")
        digest, name = m.group(1).lower(), m.group(2)
        if "/" in name or "\\" in name or name in ("", ".", ".."):
            raise Refused(f"SHA256SUMS entry escapes the archive directory: {name!r}")
        if name in seen:
            raise Refused(f"SHA256SUMS lists {name!r} twice (lines {seen[name]} and {lineno})")
        seen[name] = lineno
        entries.append((name, digest))
    return entries, raw


def gate_archive(archive: Path, pin: str):
    """Section 7: "inputs read only from a directory whose SHA256SUMS self-pin equals the configured
    frozen-archive pin ... a directory failing the pin is refused"; then every listed file is
    rehashed.  Returns {name: sha256}."""
    if not archive.is_dir():
        raise Refused(f"archive directory named by the manifest not found: {archive}")
    entries, raw = read_sha256sums(archive)
    actual = sha256_canonical_lf(raw)
    if actual != pin:
        raise Refused(f"SHA256SUMS self-pin mismatch: expected {pin} but the archive's SHA256SUMS hashes to {actual}")
    verified = {}
    for name, digest in entries:
        p = archive / name
        if not p.is_file():
            raise Refused(f"file listed in SHA256SUMS is missing: {name}")
        got = sha256_bytes_of_file(p)
        if got != digest:
            raise Refused(f"hash mismatch for {name}: SHA256SUMS says {digest}, file bytes hash to {got}")
        verified[name] = digest
    return verified


def gate_out_dir(out_dir: Path, archive: Path):
    """The output directory must not exist, and must not be the archive, inside it or a parent of it."""
    if out_dir.exists():
        raise Refused(f"--out-dir already exists: {out_dir} (outputs are created exclusively; choose a new directory)")
    # resolve through the deepest EXISTING ancestor (links followed), then re-append the new tail
    q = Path(os.path.abspath(str(out_dir)))
    tail = []
    while not q.exists() and q.parent != q:
        tail.append(q.name)
        q = q.parent
    out_res = os.path.normcase(str(q.resolve().joinpath(*reversed(tail))))
    arch_res = os.path.normcase(str(archive.resolve()))
    if out_res == arch_res or out_res.startswith(arch_res.rstrip("\\/") + os.sep):
        raise Refused(f"--out-dir {out_dir} lies in the read-only archive {archive}")
    if arch_res.startswith(out_res.rstrip("\\/") + os.sep):
        raise Refused(f"--out-dir {out_dir} is a parent of the archive {archive}")


# --------------------------------------------------------------------------
# streaming engine: sessions, windows, per-window measurement
# --------------------------------------------------------------------------
class NotificationStore:
    """Columnar per-notification results (bounded: a few bytes per notification per rule/horizon)."""

    def __init__(self):
        self.n = 0
        self.win = array("i")
        self.side = array("b")               # index into SIDES, -1 undefined
        self.leg = array("b")                # index into LEGS, -1 undefined
        self.inversion = array("b")          # 1 present, 0 absent, -1 undetermined
        self.retro = array("b")              # V only: 1 retrospective, 0 not, 2 undetermined, -1 no baseline
        self.excl = {r: array("B") for r in RULES}
        self.era = {r: array("b") for r in RULES}
        self.band = {r: array("b") for r in RULES}
        self.tte = {r: array("b") for r in RULES}
        self.spread = {r: array("d") for r in RULES}
        self.base_reason = {r: array("b") for r in RULES}
        self.pre_window = {r: array("b") for r in RULES}
        self.rev = {r: [array("d") for _ in HORIZONS] for r in RULES}
        self.h_reason = {r: [array("b") for _ in HORIZONS] for r in RULES}


def _index_or_minus1(value, vocab):
    try:
        return vocab.index(value)
    except ValueError:
        return -1


class Engine:
    """Revision computation over the validator-bound population and shared complete windows."""

    def __init__(self, context, quiet=False):
        if not isinstance(context, AdmissionContext) or context.seal is not _CONTEXT_SEAL:
            raise Refused("Engine requires a validated AdmissionContext")
        self.context = context
        self.quiet = quiet
        self.store = NotificationStore()
        self.windows = []
        self.counts = Counter()
        self.population = eligibility.population_counts([])
        self.window_ledger = []
        self.ledger = None
        self._has_run = False

    def run(self):
        """One-shot engine; failed or successful attempts cannot be accumulated/reused."""
        if self._has_run:
            raise Refused("Engine.run is one-shot; create a newly validated context for another run")
        self._has_run = True
        try:
            return self._run()
        except eligibility.IncompleteInput as exc:
            raise Refused(str(exc)) from exc

    def _run(self):
        c = self.context
        session_files = defaultdict(list)
        for f in json.loads(c.manifest_bytes)["files"]:
            if f.get("class") == "v3_recorder":
                session_files[str(f["session_id"])].append(f["name"])
        idx = eligibility.index_last_rows(c.files, session_files)
        self.ledger = idx.ledger
        approved = dict(c.windows)
        for w in eligibility.iter_complete_windows(c.files, idx, self.counts):
            # A file may contain prefetched/context windows. They must be explicitly listed too:
            # no unapproved window is passed to the revision computation, even if later excluded.
            if w.cid not in approved:
                raise Refused(f"window outside admitted population: {w.cid}")
            if w.identity.valid and w.identity.window_ts != approved[w.cid]:
                raise Refused(f"window_ts outside admitted population: {w.cid}")
            e = eligibility.evaluate_window(w, idx.ledger)
            # Invalid sign/leg has no E1 interpretation. QA exposes it; refuse measurement rather
            # than inventing a signed value or silently losing shared-population parity.
            for nt in e["notifications"]:
                if not e["excluded"] and (nt["side"] not in SIDES or nt["leg"] not in LEGS):
                    raise Refused("invalid notification side/leg requires QA resolution before E1")
            self.population = eligibility.merge_population_counts(
                [self.population, eligibility.population_counts([e])]
            )
            self._append(w, e)
        if self.counts["malformed_lines"] or self.counts["pm_trade_rows_without_window"]:
            raise Refused(
                "malformed rows or notifications without window identity: resolve QA before E1"
            )
        return self

    def _append(self, w, e):
        st = self.store
        wi = len(self.windows)
        ident = e["identity"]
        summary = {
            "cid": w.cid,
            "wts": ident.window_ts,
            "end_ts": ident.end_ts,
            "excluded_window": e["excluded"],
            **e["flags"],
        }
        self.windows.append(summary)
        self.window_ledger.append(
            {
                **summary,
                "identity_reasons": list(ident.reasons),
                "end_ts_source": ident.end_ts_source,
                "session_boundary_reasons": e["session_boundary_reasons"],
                "session_boundary_detail": e["session_boundary_detail"],
                "reaps": e["reaps"],
                "silence": e["silence"],
                "book_counts": e["book_counts"],
                "late": e["late"],
                "n_notifications": len(e["notifications"]),
                "n_reaps": len(w.reaps),
                "n_sessions": len(w.observation_sessions),
                "sessions": "|".join(w.observation_sessions),
                "silence_legs": "|".join(
                    leg for leg in LEGS if e["silence"] and e["silence"][leg]["breach"]
                ),
                "reap_reconciled": len(w.observation_sessions) == 1
                and not any(x.startswith("reap_") for x in e["session_boundary_reasons"]),
                **{
                    f"n_eligible_{r}": eligibility.population_counts([e])["rules"][r]["eligible"]
                    for r in RULES
                },
                **{
                    f"{leg}_{key}": (e["silence"][leg].get(key) if e["silence"] else None)
                    for leg in LEGS
                    for key in (
                        "rows_in_interval",
                        "first_gap_s",
                        "longest_gap_s",
                        "trailing_gap_s",
                        "breach",
                    )
                },
            }
        )
        for nt in e["notifications"]:
            st.n += 1
            st.win.append(wi)
            st.side.append(_index_or_minus1(nt["side"], SIDES))
            st.leg.append(_index_or_minus1(nt["leg"], LEGS))
            st.inversion.append(-1 if nt["inversion_present"] is None else int(nt["inversion_present"]))
            retro = -1
            for r in RULES:
                x = nt["rules"][r]
                base = x["baseline"]
                st.excl[r].append(
                    (EXCL_TS_MISSING if x["ts_missing"] else 0)
                    | (EXCL_OUTSIDE_NOMINAL if x["outside_nominal"] else 0)
                )
                for dest, value, vocab in [
                    (st.era[r], x["era"], ERA_LABELS),
                    (st.band[r], x["price_band"], PRICE_BAND_LABELS),
                    (st.tte[r], x["tte_band"], TTE_BAND_LABELS),
                ]:
                    dest.append(_index_or_minus1(value, vocab))
                st.spread[r].append(spread_from_row(base.row) if base and base.defined else math.nan)   # exact (QMS #91 B1)
                st.base_reason[r].append(ENDPOINT_CODE_OF[base.reason] if base else -1)
                st.pre_window[r].append(
                    int(x["pre_window_reference"]) if x["pre_window_reference"] is not None else -1
                )
                if r == "V" and base and base.defined:
                    retro = 2 if x["retrospective"] is None else int(x["retrospective"])
                for hi, key in enumerate(HORIZON_KEYS):
                    ep = x["horizons"][key] if x["horizons"] else None
                    st.h_reason[r][hi].append(ENDPOINT_CODE_OF[ep.reason] if ep else -1)
                    usable = (
                        not e["excluded"]
                        and not st.excl[r][-1]
                        and base
                        and base.defined
                        and ep
                        and ep.defined
                    )
                    # section 4.4 revision in exact decimal arithmetic from the recorded quotes (QMS #91 B1)
                    st.rev[r][hi].append(rev_from_rows(nt["side"], base.row, ep.row) if usable else math.nan)
            st.retro.append(retro)


LEDGER_KEY = ("rule", "horizon_type", "horizon", "side", "leg", "price_band", "tte_band", "era", "eligibility_basis")
LEDGER_COUNTS = (
    "n_notifications_archive",
    "n_outside_nominal", "n_ts_missing", "n_session_boundary", "n_cutover", "n_observation_silence", "n_identity_conflict",
    "n_excluded_union", "n_eligible",
    "n_inversion_present", "n_inversion_undetermined", "n_retrospective_reference", "n_retrospective_undetermined",
    "n_pre_window_reference",
    "n_baseline_undefined", *[f"baseline_undefined_{x}" for x in BASELINE_REASONS],
    "n_baseline_defined",
    "n_h_undefined", *[f"h_undefined_{x}" for x in HORIZON_REASONS],
    "n_rev_defined", "n_not_in_basis", "n_in_cell",
)
E1_COLUMNS = ("rule", "horizon_type", "horizon", "side", "leg", "price_band", "tte_band", "era",
              "eligibility_basis", "weighting", "statistic", "value", "cell_status")


def label(vocab, idx):
    return vocab[idx] if 0 <= idx < len(vocab) else UNDEFINED


def sort_rank(vocab):
    return {v: i for i, v in enumerate(vocab)}


_RANK = {
    "rule": sort_rank(RULES), "horizon_type": sort_rank(CONTRACT["horizon_types"]),
    "side": sort_rank(SIDES + (UNDEFINED,)), "leg": sort_rank(LEGS + (UNDEFINED,)),
    "price_band": sort_rank(PRICE_BAND_LABELS + (UNDEFINED,)), "tte_band": sort_rank(TTE_BAND_LABELS + (UNDEFINED,)),
    "era": sort_rank(ERA_LABELS + (UNDEFINED,)), "eligibility_basis": sort_rank(BASES),
    "weighting": sort_rank(WEIGHTINGS), "statistic": sort_rank(STATISTICS),
}


STRATUM_COLUMNS = ("side", "leg", "price_band", "tte_band", "era")


def stratum_rank(stratum):
    """Sort rank of a stratum in the declared order of each vocabulary (`undefined` last)."""
    return tuple(_RANK[c].get(v, len(_RANK[c])) for c, v in zip(STRATUM_COLUMNS, stratum))


def grid_strata():
    """The declared stratum grid: side x leg x (price band + undefined) x (TTE band + undefined) x era."""
    for side in SIDES:
        for leg in LEGS:
            for band in PRICE_BAND_LABELS + (UNDEFINED,):
                for tte in TTE_BAND_LABELS + (UNDEFINED,):
                    for era in ERA_LABELS:
                        yield (side, leg, band, tte, era)


def aggregate_pass(engine: Engine, rule, basis, hidx, defined_masks, eligible_masks):
    """One pass over every notification for (rule, basis, horizon): the exclusion-ledger counts per
    stratum and the cell members (rev, spread, window) per stratum.

    Section 4.5 bases: `own` -- "each rule's and horizon's own eligible population, banded on that
    rule's baseline"; `rule_common` -- "the intersection of R- and V-eligibility at the same horizon,
    banded on the R baseline for both rules"; `horizon_common` -- "within one rule, the intersection
    of eligibility across all seven declared horizons, banded on that rule's baseline".
    """
    st = engine.store
    windows = engine.windows
    banding_rule = "R" if basis == "rule_common" else rule
    other = "V" if rule == "R" else "R"
    counts = defaultdict(lambda: Counter())
    cells = defaultdict(lambda: (array("d"), array("d"), array("i")))
    excl_r, era_r = st.excl[rule], st.era[rule]
    band_b, tte_b = st.band[banding_rule], st.tte[banding_rule]
    base_r = st.base_reason[rule]
    rev_rh, hres_rh = st.rev[rule][hidx], st.h_reason[rule][hidx]
    spread_r = st.spread[rule]
    pre_r = st.pre_window[rule]
    defined_own = defined_masks[rule][hidx]
    if basis == "own":
        in_basis = defined_own
    elif basis == "rule_common":
        d_other = defined_masks[other][hidx]
        in_basis = bytes(a & b for a, b in zip(defined_own, d_other))
    else:
        in_basis = defined_own
        for hj in range(len(HORIZONS)):
            in_basis = bytes(a & b for a, b in zip(in_basis, defined_masks[rule][hj]))
    for n in range(st.n):
        key = (label(SIDES, st.side[n]), label(LEGS, st.leg[n]), label(PRICE_BAND_LABELS, band_b[n]),
               label(TTE_BAND_LABELS, tte_b[n]), label(ERA_LABELS, era_r[n]))
        c = counts[key]
        c["n_notifications_archive"] += 1
        wsum = windows[st.win[n]]
        e = excl_r[n]
        flags = ((e & EXCL_OUTSIDE_NOMINAL) != 0, (e & EXCL_TS_MISSING) != 0, wsum["session_boundary"],
                 wsum["cutover"], wsum["observation_silence"], wsum["identity_conflict"])
        for name, on in zip(("n_outside_nominal", "n_ts_missing", "n_session_boundary", "n_cutover",
                             "n_observation_silence", "n_identity_conflict"), flags):
            if on:
                c[name] += 1
        if any(flags):
            c["n_excluded_union"] += 1
            continue
        c["n_eligible"] += 1
        inv = st.inversion[n]
        if inv == 1:
            c["n_inversion_present"] += 1
        elif inv == -1:
            c["n_inversion_undetermined"] += 1
        if rule == "V":
            if st.retro[n] == 1:
                c["n_retrospective_reference"] += 1
            elif st.retro[n] == 2:
                c["n_retrospective_undetermined"] += 1
        if pre_r[n] == 1:
            c["n_pre_window_reference"] += 1
        br = base_r[n]
        if br != 0:
            c["n_baseline_undefined"] += 1
            c[f"baseline_undefined_{ENDPOINT_CODES[br]}"] += 1
            continue
        c["n_baseline_defined"] += 1
        hr = hres_rh[n]
        v = rev_rh[n]
        if hr != 0 or math.isnan(v):
            c["n_h_undefined"] += 1
            c[f"h_undefined_{ENDPOINT_CODES[hr] if hr > 0 else 'no_row'}"] += 1
            continue
        c["n_rev_defined"] += 1
        if not in_basis[n]:
            c["n_not_in_basis"] += 1
            continue
        c["n_in_cell"] += 1
        cell = cells[key]
        cell[0].append(v)
        cell[1].append(spread_r[n])
        cell[2].append(st.win[n])
    return counts, cells


def eligibility_masks(engine: Engine):
    """eligible[rule][n] (no exclusion flag) and defined[rule][h][n] (eligible, baseline defined,
    rev(h) defined) as byte masks."""
    st = engine.store
    windows = engine.windows
    eligible, defined = {}, {}
    win_excl = bytes(int(w["excluded_window"]) for w in windows)
    for r in RULES:
        excl = st.excl[r]
        el = bytearray(st.n)
        for n in range(st.n):
            el[n] = 0 if (excl[n] or win_excl[st.win[n]]) else 1
        eligible[r] = bytes(el)
        defined[r] = []
        base = st.base_reason[r]
        for hi in range(len(HORIZONS)):
            revs, hres = st.rev[r][hi], st.h_reason[r][hi]
            d = bytearray(st.n)
            for n in range(st.n):
                d[n] = 1 if (el[n] and base[n] == 0 and hres[n] == 0 and not math.isnan(revs[n])) else 0
            defined[r].append(bytes(d))
    return eligible, defined


def build_tables(engine: Engine):
    """All E1 tables and exclusion ledgers: {(rule, basis): (e1_rows, excl_rows)}.

    Section 4.5: "rows are sorted by the full output key ... The output key for every number is
    (rule, horizon_type, horizon, side, leg, price_band, tte_band, era, eligibility_basis, weighting,
    statistic) and is unique per table."  Rows are generated in that key order -- each component in
    its declared vocabulary order, horizons in declared numeric order within their type, `undefined`
    last -- and every key is asserted unique.  Every declared grid cell is written; a stratum outside
    the grid (an undefined side, leg or era) is appended only when it holds notifications.
    """
    eligible, defined = eligibility_masks(engine)
    grid = list(grid_strata())
    grid_set = set(grid)
    retro_blank = {"n_retrospective_reference", "n_retrospective_undetermined"}
    out = {}
    for rule in RULES:
        for basis in BASES:
            e1_rows, excl_rows = [], []
            seen_keys = set()
            for hidx, (htype, h) in enumerate(HORIZONS):
                counts, cells = aggregate_pass(engine, rule, basis, hidx, defined, eligible)
                extra = sorted((set(counts) | set(cells)) - grid_set, key=stratum_rank)
                strata = sorted(grid + extra, key=stratum_rank) if extra else grid
                prefix = [rule, htype, str(h)]
                for stratum in strata:
                    key_cols = prefix + list(stratum) + [basis]
                    c = counts.get(stratum)
                    if c is None:
                        c = Counter()
                    excl_rows.append(key_cols + [fmt_value(None if (name in retro_blank and rule != "V") else c[name])
                                                 for name in LEDGER_COUNTS])
                    cell = cells.get(stratum)
                    values = list(cell[0]) if cell else []
                    spreads = list(cell[1]) if cell else []
                    wins = list(cell[2]) if cell else []
                    for weighting in WEIGHTINGS:
                        stats, status = cell_statistics(values, spreads, wins, weighting)
                        for statistic in STATISTICS:
                            kt = (*key_cols, weighting, statistic)
                            if kt in seen_keys:
                                raise RuntimeError(f"duplicate output key in e1_{rule}_{basis}: {kt}")
                            seen_keys.add(kt)
                            e1_rows.append([*kt, fmt_value(stats[statistic]), status])
            out[(rule, basis)] = (e1_rows, excl_rows)
    return out


def parse_args(argv):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--manifest", required=True)
    p.add_argument("--archive-pin", required=True)
    p.add_argument("--admission")
    p.add_argument("--report")
    p.add_argument("--data-map")
    p.add_argument("--archive", help="identical pinned copy at a different location; manifest bytes stay bound")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--days", nargs="*")
    p.add_argument("--quiet", action="store_true")
    return p.parse_args(argv)


def run_measurement(argv):
    args = parse_args(argv)
    started = time.time()
    mp = Path(args.manifest)
    context = validate_admission(
        mp,
        args.admission or mp.parent / "admission.json",
        args.report or mp.parent / "report.md",
        args.archive_pin,
        set(args.days) if args.days else None,
        data_map_path=args.data_map,
        archive_path=args.archive,
    )
    out = Path(args.out_dir)
    gate_out_dir(out, context.archive)
    engine = Engine(context, quiet=args.quiet).run()
    tables = build_tables(engine)
    # Per-stratum table ledger totals must equal the shared population ledger, for every basis/horizon.
    for (rule, basis), (_values, rows) in tables.items():
        for ht, h in HORIZONS:
            selected = [
                dict(zip(LEDGER_KEY + LEDGER_COUNTS, row))
                for row in rows
                if row[1] == ht and row[2] == str(h)
            ]
            L = engine.population["rules"][rule]
            H = L["horizons"][f"{ht}_{h}"]
            expected = {
                "n_notifications_archive": L["archive"],
                "n_excluded_union": L["excluded_union"],
                "n_eligible": L["eligible"],
                "n_baseline_defined": L["baseline_defined"],
                "n_baseline_undefined": L["baseline_undefined"],
                "n_h_undefined": H["h_undefined"],
                "n_rev_defined": H["h_defined"],
                "n_in_cell": H[basis],
            }
            for key, value in expected.items():
                if sum(int(row[key]) for row in selected) != value:
                    raise Refused(f"shared population/table mismatch: {rule} {basis} {ht} {h} {key}")
    out.mkdir(exist_ok=False)
    (out / "csv").mkdir()
    for (rule, basis), (values, counts) in tables.items():
        write_csv(out / "csv" / f"e1_{rule}_{basis}.csv", E1_COLUMNS, values)
        write_csv(out / "csv" / f"excl_{rule}_{basis}.csv", LEDGER_KEY + LEDGER_COUNTS, counts)
    write_json(out / "population_counts.json", engine.population)
    write_json(out / "ledger_windows.json", engine.window_ledger)
    write_json(out / "ledger_sessions.json", engine.ledger.summary())
    # Compact CSV navigation to the complete machine-readable window/session ledgers.
    cols = (
        "cid",
        "wts",
        "end_ts",
        "excluded_window",
        "session_boundary",
        "identity_conflict",
        "cutover",
        "observation_silence",
        "n_notifications",
        "n_reaps",
        "n_sessions",
        "sessions",
        "session_boundary_reasons",
        "silence_legs",
        "reap_reconciled",
        "n_eligible_R",
        "n_eligible_V",
        *[
            f"{leg}_{key}"
            for leg in LEGS
            for key in ("rows_in_interval", "first_gap_s", "longest_gap_s", "trailing_gap_s", "breach")
        ],
    )
    write_csv(
        out / "csv/ledger_windows.csv",
        cols,
        [
            [
                (
                    "|".join(w[k])
                    if isinstance(w[k], list)
                    else (fmt_stamp(w[k]) if k in ("wts", "end_ts")
                          else (fmt_value(w[k]) if not isinstance(w[k], str) else w[k]))
                )
                for k in cols
            ]
            for w in engine.window_ledger
        ],
    )
    cols = (
        "session_id",
        "first_row_t",
        "last_row_t",
        "provenance",
        "n_session_start",
        "n_session_stop",
        "t_backsteps",
    )
    write_csv(
        out / "csv/ledger_sessions.csv",
        cols,
        [
            [sid, *[fmt_stamp(v[k]) if k.endswith("_t") else v[k] for k in cols[1:]]]
            for sid, v in engine.ledger.summary().items()
        ],
    )
    with (out / "input_manifest.json").open("xb") as f:
        f.write(context.manifest_bytes)
    write_json(
        out / "run_log.json",
        {
            "generator": GENERATOR,
            "elapsed_s": time.time() - started,
            "counts": dict(engine.counts),
            "admission": context.record,
            "files_processed": [f.name for f in context.files],
            "n_notifications": engine.store.n,
            "n_windows": len(engine.windows),
            "contract": CONTRACT,
            "days_processed": sorted({f.name.split("_")[2].split(".")[0] for f in context.files}),
            "lines_processed": engine.counts["lines"],
            "lines_per_second": engine.counts["lines"] / max(time.time() - started, 1e-9),
        },
    )
    return 0


def main(argv=None):
    try:
        return run_measurement(sys.argv[1:] if argv is None else argv)
    except (Refused, eligibility.IncompleteInput) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2


if __name__=='__main__': sys.exit(main())
