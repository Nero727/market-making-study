"""March 2026 documented taker-fee schedule from pinned archived sources
(Task 2, rev. 4; QMS #41 design ruling, all binding amendments applied).

Establishes ONLY what archived official documentation STATES. It does not
establish per-market applicability (deployment time / feesEnabled of
individual March markets) and does not establish actual engine charges —
no fills, transaction hashes, contract events, or fee_usdc are read.

Sources (committed under sources/wayback/, network-free at run time):
five Wayback Machine `id_`-mode payloads, each gated by (a) its committed
payload sha256 and (b) reproduction of archive.org's own CDX digest
(base32 SHA-1 over the payload bytes) BEFORE any decompression, then
(c) its decoded sha256 after decompression. Per-source payload form is
recorded: the three fee pages and the Apr 14 changelog are stored
gzip-encoded (CDX digest covers the gzip bytes); the Mar 11 changelog is
stored identity (CDX digest covers the HTML bytes). CDX `length` is the
index's compressed-record length — recorded separately from payload byte
length; they are different quantities.

Gates (refuse-on-mismatch, never a silent summary):
  - all five payload/CDX/decoded pins;
  - the committed provenance.json must equal the hard-coded source map;
  - exact semantic equality of the Mar 5 and Mar 11 parsed schedules;
  - the 21-price crypto fee-table roster (exact, unique) with C=100
    trade-value reconciliation;
  - Decimal-only recomputation of every fee cell at that cell's displayed
    precision and every effective-rate cell at two-decimal percent;
  - Jan 5 activation entry (Mar 11 changelog) and Mar 30 Fee Structure V2
    entry (Apr 14 changelog) extraction;
  - the Apr 1 post-V2 page's normalized schedule projection (formula,
    maker sentence, full category table).

Output (deterministic bytes, no run timestamps):
    outputs/march_fee_schedule.json

Run:  python parse_march_fee_docs.py
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import html as html_mod
import json
import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

HERE = Path(__file__).parent
WAYBACK_DIR = HERE / "sources" / "wayback"
FETCHED_UTC_DATE = "2026-08-14"   # fixed literal: the date the payloads were fetched

# The complete expected source map (QMS #41: hard-coded; provenance.json
# must equal it). cdx_length = archive.org's compressed-record length,
# NOT the payload byte count.
SOURCES = {
    "fees_20260305": {
        "file": "fees_20260305182223.html.gz",
        "capture_ts": "20260305182223",
        "original_url": "https://docs.polymarket.com/trading/fees",
        "raw_mode_url": "https://web.archive.org/web/20260305182223id_/https://docs.polymarket.com/trading/fees",
        "cdx_digest": "NGVMQJMZR2PXE2V6WSN456RZZVI6IFH2",
        "cdx_length": 71258,
        "mimetype": "text/html",
        "payload_form": "gzip",
        "payload_bytes": 70417,
        "payload_sha256": "22c3b34c1e8bdb90c8dabdd799cac7e32e67bcd994c2b6a66b10205b2fa17832",
        "decoded_sha256": "0591de2356a776aa49f39045c4f7dd1e31bd2631db32695cb00b489c63fe586e",
        "fetched_utc_date": FETCHED_UTC_DATE,
    },
    "fees_20260311": {
        "file": "fees_20260311034939.html.gz",
        "capture_ts": "20260311034939",
        "original_url": "https://docs.polymarket.com/trading/fees",
        "raw_mode_url": "https://web.archive.org/web/20260311034939id_/https://docs.polymarket.com/trading/fees",
        "cdx_digest": "H3VIRSPHO5GHFGCV4W4AGUSX5AEVIWSY",
        "cdx_length": 73646,
        "mimetype": "text/html",
        "payload_form": "gzip",
        "payload_bytes": 71644,
        "payload_sha256": "8fed3d157450bb211d4a3bfe3d89f31a42f5241156bc3d0072ea1b19b73abfdd",
        "decoded_sha256": "99cdd96652b79d963832ee596e46ccedbad5aa7022a2a3bd3aacd9729232a6f0",
        "fetched_utc_date": FETCHED_UTC_DATE,
    },
    "fees_20260401": {
        "file": "fees_20260401214533.html.gz",
        "capture_ts": "20260401214533",
        "original_url": "https://docs.polymarket.com/trading/fees",
        "raw_mode_url": "https://web.archive.org/web/20260401214533id_/https://docs.polymarket.com/trading/fees",
        "cdx_digest": "73B2DXZS65WPAFHRJ6VWMU637GGF5H4U",
        "cdx_length": 75595,
        "mimetype": "text/html",
        "payload_form": "gzip",
        "payload_bytes": 75206,
        "payload_sha256": "533cf4c8f357b6d303f5ed3cba643ce57b166a915d7d938b5ce4a9cced1ba930",
        "decoded_sha256": "2f0959c56847a7262a60374be86365ebdbc20c5f2320d0306ea9cc634e4e305d",
        "fetched_utc_date": FETCHED_UTC_DATE,
    },
    "changelog_20260311": {
        "file": "changelog_20260311071831.html",
        "capture_ts": "20260311071831",
        "original_url": "https://docs.polymarket.com/changelog",
        "raw_mode_url": "https://web.archive.org/web/20260311071831id_/https://docs.polymarket.com/changelog",
        "cdx_digest": "EDVQR5QSJUJF2ZXU66XLXY2CF237FYFV",
        "cdx_length": 67473,
        "mimetype": "text/html",
        "payload_form": "identity",
        "payload_bytes": 482336,
        "payload_sha256": "6d729053438f1a33f9e35499820e9f19bfd7b36fa79cc8afc6f4abc5d2306a74",
        "decoded_sha256": "6d729053438f1a33f9e35499820e9f19bfd7b36fa79cc8afc6f4abc5d2306a74",
        "fetched_utc_date": FETCHED_UTC_DATE,
    },
    "changelog_20260414": {
        "file": "changelog_20260414210910.html.gz",
        "capture_ts": "20260414210910",
        "original_url": "https://docs.polymarket.com/changelog",
        "raw_mode_url": "https://web.archive.org/web/20260414210910id_/https://docs.polymarket.com/changelog",
        "cdx_digest": "3CY67TRO7CFXVECSCPYBAJAX2IARRVKY",
        "cdx_length": 71019,
        "mimetype": "text/html",
        "payload_form": "gzip",
        "payload_bytes": 69017,
        "payload_sha256": "6766364a4fc09f89af806d25a6dccdc111eb16b47d92a05589d7431b7cb255ce",
        "decoded_sha256": "3d74e256562fd034e0651baa8436d34580837fcd14afbff30dc36a3bbe492d39",
        "fetched_utc_date": FETCHED_UTC_DATE,
    },
}

# The 21-price crypto fee-table roster the archived pages display.
EXPECTED_PRICES = (["0.01"] + [f"{i / 100:.2f}" for i in range(5, 100, 5)] + ["0.99"])

CRYPTO_FEE_RATE = Decimal("0.25")
CRYPTO_EXPONENT = 2


class FeeDocsRefused(RuntimeError):
    """A source failed a pin or a structural gate; nothing is derived."""


def _b32sha1(b: bytes) -> str:
    return base64.b32encode(hashlib.sha1(b).digest()).decode().rstrip("=")


def load_source(name: str, base_dir: Path = WAYBACK_DIR) -> str:
    """Pin-gate one committed payload and return its decoded HTML text.
    base_dir only points at bytes; every gate always applies."""
    meta = SOURCES[name]
    payload = (base_dir / meta["file"]).read_bytes()
    if hashlib.sha256(payload).hexdigest() != meta["payload_sha256"]:
        raise FeeDocsRefused(f"{name}: payload sha256 mismatch")
    if _b32sha1(payload) != meta["cdx_digest"]:
        raise FeeDocsRefused(f"{name}: CDX base32-SHA1 digest mismatch")
    decoded = gzip.decompress(payload) if meta["payload_form"] == "gzip" else payload
    if hashlib.sha256(decoded).hexdigest() != meta["decoded_sha256"]:
        raise FeeDocsRefused(f"{name}: decoded sha256 mismatch")
    return decoded.decode("utf-8")


def verify_provenance_manifest(base_dir: Path = WAYBACK_DIR) -> None:
    """The committed provenance.json must equal the hard-coded map."""
    on_disk = json.loads((base_dir / "provenance.json").read_text(encoding="utf-8"))
    if on_disk != SOURCES:
        raise FeeDocsRefused("provenance.json does not equal the hard-coded source map")


def _text(html: str) -> str:
    t = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    return html_mod.unescape(re.sub(r"\s+", " ", t)).replace("​", "")


def extract_fee_page(html: str) -> dict:
    """Parse one archived pre-V2 fee page into its stated schedule."""
    t = _text(html)
    m = re.search(r"calculated using the following formula: (?:Copy Ask AI )?"
                  r"(fee = [^ ].*?) Where C = number of shares traded", t)
    if not m:
        raise FeeDocsRefused("formula sentence not found")
    formula = m.group(1).strip()
    m = re.search(r"Parameter Sports \(NCAAB, Serie A\) Crypto "
                  r"Fee Rate ([0-9.]+) ([0-9.]+) Exponent (\d+) (\d+) "
                  r"Maker Rebate % (\d+%) (\d+%)", t)
    if not m:
        raise FeeDocsRefused("parameter table not found")
    params = {
        "sports": {"fee_rate": m.group(1), "exponent": m.group(3), "maker_rebate": m.group(5)},
        "crypto": {"fee_rate": m.group(2), "exponent": m.group(4), "maker_rebate": m.group(6)},
    }
    collection = ("Taker fees are calculated in USDC and vary based on the share "
                  "price. However, fees are collected in shares on buy orders and "
                  "USDC on sell orders.")
    if collection not in t:
        raise FeeDocsRefused("collection-asymmetry sentence not found")
    m = re.search(r"The maximum effective fee rate is ([0-9.]+)% at (\d+)% "
                  r"probability", t)
    if not m:
        raise FeeDocsRefused("maximum-effective-rate statement not found")
    max_statement = {"displayed_peak_pct": m.group(1),
                     "at_probability_pct": m.group(2)}
    m = re.search(r"Fees are rounded to (\d+) decimal places\. The smallest fee "
                  r"charged is ([0-9.]+) USDC", t)
    if not m:
        raise FeeDocsRefused("fee-precision statement not found")
    precision = {"rounding_decimal_places": m.group(1),
                 "smallest_fee_usdc": m.group(2)}
    i = t.find("Fee Table")
    head = "Price Trade Value Fee (USDC) Effective Rate"
    j = t.find(head, i)
    k = t.find("The maximum effective fee rate", j)
    if min(i, j, k) < 0:
        raise FeeDocsRefused("crypto fee table not delimited")
    rows = re.findall(r"\$([0-9.]+) \$([0-9.]+) \$([0-9.]+) ([0-9.]+)%", t[j:k])
    table = [{"price": p, "trade_value_usd": v, "fee_usd": f, "effective_rate_pct": r}
             for p, v, f, r in rows]
    return {"formula": formula, "parameters": params,
            "collection_sentence": collection,
            "max_rate_statement": max_statement,
            "precision_statement": precision,
            "crypto_fee_table": table}


def gate_fee_schedule(parsed: dict) -> dict:
    """Structural + arithmetic gates on one parsed pre-V2 schedule.
    Returns the DERIVED peak facts (never literals), reconciled three ways:
    formula, table maximum, and the page's own maximum statement."""
    if parsed["formula"] != "fee = C × p × feeRate × (p × (1 - p))^exponent":
        raise FeeDocsRefused(f"unexpected formula: {parsed['formula']!r}")
    c = parsed["parameters"]["crypto"]
    if (Decimal(c["fee_rate"]), int(c["exponent"]), c["maker_rebate"]) != \
            (CRYPTO_FEE_RATE, CRYPTO_EXPONENT, "20%"):
        raise FeeDocsRefused(f"unexpected crypto parameters: {c}")
    # the page's own precision rule governs the arithmetic below
    prec = parsed["precision_statement"]
    if prec["rounding_decimal_places"] != "4" or \
            Decimal(prec["smallest_fee_usdc"]) != Decimal("0.0001"):
        raise FeeDocsRefused(f"unexpected precision statement: {prec}")
    q4 = Decimal(1).scaleb(-int(prec["rounding_decimal_places"]))
    table = parsed["crypto_fee_table"]
    prices = [row["price"] for row in table]
    if len(prices) != len(set(prices)):
        raise FeeDocsRefused("duplicate price rows in crypto fee table")
    if prices != EXPECTED_PRICES:
        raise FeeDocsRefused(
            f"crypto fee-table roster mismatch: {len(prices)} rows, "
            f"missing {sorted(set(EXPECTED_PRICES) - set(prices))}, "
            f"extra {sorted(set(prices) - set(EXPECTED_PRICES))}")
    C = Decimal(100)
    for row in table:
        p = Decimal(row["price"])
        # C=100 trade-value reconciliation (page displays whole dollars)
        if C * p != Decimal(row["trade_value_usd"]):
            raise FeeDocsRefused(f"trade value mismatch at p={p}")
        # Decimal-only fee recomputation under the page's stated rule:
        # round to 4 decimals FIRST, then compare at the cell's displayed
        # precision (the $0.05 row displays three decimals; most show two)
        exact = C * p * CRYPTO_FEE_RATE * (p * (1 - p)) ** CRYPTO_EXPONENT
        fee_4dp = exact.quantize(q4, rounding=ROUND_HALF_UP)
        shown = Decimal(row["fee_usd"])
        q_cell = Decimal(1).scaleb(shown.as_tuple().exponent)
        if fee_4dp.quantize(q_cell, rounding=ROUND_HALF_UP) != shown:
            raise FeeDocsRefused(
                f"fee cell mismatch at p={p}: 4dp {fee_4dp} vs shown {shown}")
        # effective rate vs trade value, at displayed two-decimal percent
        rate_pct = (CRYPTO_FEE_RATE * (p * (1 - p)) ** CRYPTO_EXPONENT
                    * Decimal(100))
        if rate_pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) != \
                Decimal(row["effective_rate_pct"]):
            raise FeeDocsRefused(f"effective-rate cell mismatch at p={p}")
    # --- peak facts: derived and reconciled three ways ---------------------
    stmt = parsed["max_rate_statement"]
    p_star = Decimal(stmt["at_probability_pct"]) / Decimal(100)
    peak_exact_pct = (CRYPTO_FEE_RATE * (p_star * (1 - p_star)) ** CRYPTO_EXPONENT
                      * Decimal(100))
    table_max = max(Decimal(r["effective_rate_pct"]) for r in table)
    argmax = [r["price"] for r in table
              if Decimal(r["effective_rate_pct"]) == table_max]
    if Decimal(stmt["displayed_peak_pct"]) != table_max:
        raise FeeDocsRefused(
            f"page maximum statement {stmt['displayed_peak_pct']}% != table "
            f"maximum {table_max}%")
    if argmax != [f"{p_star:.2f}"]:
        raise FeeDocsRefused(
            f"table maximum at prices {argmax}, statement says p={p_star}")
    if peak_exact_pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) != table_max:
        raise FeeDocsRefused(
            f"formula peak {peak_exact_pct}% does not round to the "
            f"displayed maximum {table_max}%")
    return {"exact_peak_pct": str(peak_exact_pct.normalize()),
            "displayed_peak_pct": str(table_max)}


def extract_changelog_entry(html: str, which: str) -> str:
    """Extract one load-bearing entry's body text from an archived changelog."""
    t = _text(html)
    if which == "jan5_activation":
        idx = [m.start() for m in re.finditer(r"Jan 5, 2026", t)]
        if not idx:
            raise FeeDocsRefused("Jan 5, 2026 entry not found")
        seg = t[idx[-1]:]                      # last occurrence = body entry
        end = seg.find("Sept 24, 2025")
    elif which == "mar30_v2":
        i = t.find("Mar 30, 2026 Fee Structure V2")
        if i < 0:
            raise FeeDocsRefused("Mar 30, 2026 Fee Structure V2 entry not found")
        seg = t[i:]
        end = seg.find("Mar 17, 2026")
    else:
        raise FeeDocsRefused(f"unknown changelog entry key {which!r}")
    if end < 0:
        raise FeeDocsRefused(f"{which}: entry not delimited by the next dated entry")
    return seg[:end].strip()


# The Apr 1 page's complete V2 category table, in page order (the gate
# enforces every row, not just Crypto).
EXPECTED_V2_FORMULA = "fee = C × feeRate × p × (1 - p)"
EXPECTED_V2_CATEGORIES = [
    {"category": "Crypto", "taker_fee_rate": "0.072", "maker_fee_rate": "0", "maker_rebate": "20%"},
    {"category": "Sports", "taker_fee_rate": "0.03", "maker_fee_rate": "0", "maker_rebate": "25%"},
    {"category": "Finance", "taker_fee_rate": "0.04", "maker_fee_rate": "0", "maker_rebate": "25%"},
    {"category": "Politics", "taker_fee_rate": "0.04", "maker_fee_rate": "0", "maker_rebate": "25%"},
    {"category": "Economics", "taker_fee_rate": "0.05", "maker_fee_rate": "0", "maker_rebate": "25%"},
    {"category": "Culture", "taker_fee_rate": "0.05", "maker_fee_rate": "0", "maker_rebate": "25%"},
    {"category": "Weather", "taker_fee_rate": "0.05", "maker_fee_rate": "0", "maker_rebate": "25%"},
    {"category": "Other / General", "taker_fee_rate": "0.05", "maker_fee_rate": "0", "maker_rebate": "25%"},
    {"category": "Mentions", "taker_fee_rate": "0.04", "maker_fee_rate": "0", "maker_rebate": "25%"},
    {"category": "Tech", "taker_fee_rate": "0.04", "maker_fee_rate": "0", "maker_rebate": "25%"},
    {"category": "Geopolitics", "taker_fee_rate": "0", "maker_fee_rate": "0", "maker_rebate": "—"},
]


def extract_v2_page(html: str) -> dict:
    """Parse the Apr 1 post-V2 page (no gating here — see gate_v2_projection)."""
    t = _text(html)
    m = re.search(r"calculated using the following formula: (?:Copy Ask AI )?"
                  r"(fee = [^ ].*?) Where C = number of shares traded", t)
    if not m:
        raise FeeDocsRefused("V2 formula sentence not found")
    maker_sentence = "Makers are never charged fees. Only takers pay fees."
    if maker_sentence not in t:
        raise FeeDocsRefused("V2 maker sentence not found")
    i = t.find("Category Taker Fee Rate Maker Fee Rate Maker Rebate")
    j = t.find("Taker fees are calculated", i)
    if min(i, j) < 0:
        raise FeeDocsRefused("V2 category table not delimited")
    rows = re.findall(r"([A-Za-z][A-Za-z/ ]*?) (0(?:\.\d+)?) (0) (\d+%|—)",
                      t[i + len("Category Taker Fee Rate Maker Fee Rate Maker Rebate"):j])
    categories = [{"category": name.strip(), "taker_fee_rate": taker,
                   "maker_fee_rate": maker, "maker_rebate": rebate}
                  for name, taker, maker, rebate in rows]
    return {"formula": m.group(1).strip(), "maker_sentence": maker_sentence,
            "categories": categories}


def gate_v2_projection(parsed: dict) -> None:
    """The full approved V2 gate: formula AND the ordered values of every
    category row (QMS #42 finding 2)."""
    if parsed["formula"] != EXPECTED_V2_FORMULA:
        raise FeeDocsRefused(f"unexpected V2 formula: {parsed['formula']!r}")
    if parsed["categories"] != EXPECTED_V2_CATEGORIES:
        exp = {(r["category"]) for r in EXPECTED_V2_CATEGORIES}
        got = {(r["category"]) for r in parsed["categories"]}
        diffs = [f"{e['category']}: {g} != expected {e}"
                 for e, g in zip(EXPECTED_V2_CATEGORIES, parsed["categories"])
                 if e != g]
        raise FeeDocsRefused(
            "V2 category table mismatch: "
            f"missing {sorted(exp - got)}, extra {sorted(got - exp)}, "
            f"row diffs {diffs}")


def derive(base_dir: Path = WAYBACK_DIR) -> dict:
    verify_provenance_manifest(base_dir)
    mar5 = extract_fee_page(load_source("fees_20260305", base_dir))
    mar11 = extract_fee_page(load_source("fees_20260311", base_dir))
    if mar5 != mar11:
        raise FeeDocsRefused("Mar 5 and Mar 11 parsed schedules are not identical")
    peaks = gate_fee_schedule(mar11)
    jan5 = extract_changelog_entry(load_source("changelog_20260311", base_dir),
                                   "jan5_activation")
    if "Enabled on 15-minute crypto markets" not in jan5 or "1.56%" not in jan5:
        raise FeeDocsRefused(f"Jan 5 entry lacks the activation facts: {jan5!r}")
    mar30 = extract_changelog_entry(load_source("changelog_20260414", base_dir),
                                    "mar30_v2")
    v2 = extract_v2_page(load_source("fees_20260401", base_dir))
    gate_v2_projection(v2)
    return {
        "march_documented_schedule": {
            **mar11,
            "effective_rate_formula": "0.25·[p(1−p)]^2 of trade value C·p",
            "exact_peak_pct": peaks["exact_peak_pct"],
            "displayed_peak_pct": peaks["displayed_peak_pct"],
            "semantic_equality_mar5_mar11": True,
            "stated_by_sources": ["fees_20260305", "fees_20260311"],
        },
        "changelog_pins": {
            "jan5_activation_entry": jan5,
            "jan5_source": "changelog_20260311",
            "mar30_v2_entry": mar30,
            "mar30_source": "changelog_20260414",
        },
        "v2_projection_20260401": v2,
        "provenance": SOURCES,
        "claim_boundary": (
            "Archived official documentation captured on March 5 and March 11, "
            "2026 states the pre-V2 crypto taker-fee schedule recorded here. "
            "The Jan 5 changelog entry documents activation for 15-minute "
            "crypto markets with a 1.56% displayed peak, and the Mar 30 entry "
            "announces Fee Structure V2. Together they support the "
            "documented-regime inference for the March 2-22 window; direct "
            "fee-page captures exist only on Mar 5 and Mar 11. This does not "
            "establish per-market applicability or actual engine charges."),
    }


def main() -> None:
    result = derive()
    out = HERE / "outputs" / "march_fee_schedule.json"
    out.parent.mkdir(exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(result, fh, indent=2, sort_keys=True, ensure_ascii=False)
        fh.write("\n")
    s = result["march_documented_schedule"]
    print(f"wrote {out.relative_to(HERE)}")
    print(f"formula: {s['formula']} (crypto feeRate "
          f"{s['parameters']['crypto']['fee_rate']}, exponent "
          f"{s['parameters']['crypto']['exponent']}, rebate "
          f"{s['parameters']['crypto']['maker_rebate']})")
    print(f"peak effective rate {s['exact_peak_pct']}% exact "
          f"({s['displayed_peak_pct']}% displayed); 21-row table reconciled; "
          f"Mar5==Mar11 verified")
    print(f"changelog pins: Jan 5 activation + Mar 30 V2; "
          f"Apr 1 V2 projection: {result['v2_projection_20260401']['formula']} "
          f"(crypto {result['v2_projection_20260401']['categories'][0]['taker_fee_rate']})")


if __name__ == "__main__":
    main()
