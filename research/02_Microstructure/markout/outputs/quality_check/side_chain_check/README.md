# On-chain check of the trade-side labels (QMS #93 plan, QMS #94 independent decoder)

**Result: PASS.** In 2,050 sampled trade notifications the recorded BUY/SELL label agrees with the
side of the taker order recorded on the blockchain in every case; none is unresolved.

## Why this check exists

Every task-7 result is signed by the BUY/SELL label in Polymarket's live trade feed, read as the
taker's side. Before this check the label had been compared only with Polymarket's own trade API,
and the two agree in all 1,225,111 unambiguous matched pairs. Both feeds come from Polymarket, so
the operator asked on 2026-10-08 for a check against the chain. Astra agreed the plan at QMS #93,
with changes, and wrote the independent decoder blind at QMS #94.

## What was done

1. **Frame.** Every PM_TRADE row of the 22 pinned recorder files: 1,535,441 notifications,
   1,376,101 BUY and 159,340 SELL. These and every daily and side-by-token count reproduce the
   delivered QA exactly. Applying the QA's trade-API status definition to every row also reproduces
   its aggregate status counts exactly. Each notification
   carries its settlement transaction hash, and no hash occurs twice.
2. **Samples**, sealed before any chain data was requested. Each sample is the k identities with
   the smallest seeded sha256 keys, seed 20261008; the algorithm is described in `census.json`.
   - **R:** 1,000 notifications drawn at random from the whole frame.
   - **S:** 1,000 further SELL-labelled notifications.
   - **D:** 25 BUY and 25 SELL from the 442 notifications whose trade-API match is ambiguous.
     D is a diagnostic only and is excluded from rates and bounds.
3. **Chain data.** One receipt per transaction and its block header, read-only, from a public
   Polygon node: chain id 137, every block finalized, no failures. The exchange contract's code at
   the first and last sampled blocks equals the code audited in July.
4. **Two decoders.**
   - **Decoder A** is in `code/quality_check/task7_side_chain_check.py`.
   - **Decoder B** was written by Astra independently and run blind. It saw only opaque case IDs,
     transaction hashes and tokens, never the labels or the sample membership.
   - Both decoded every settlement event and agree on all nine compared fields in all 2,050 cases.
5. **Matching rule**, frozen before unblinding:
   - Link the notification to the settlement group of its token.
   - With one candidate, its share amount must equal the notification's size exactly, in integer
     base units.
   - With several candidates, only an exact share amount may choose between them.
   - The recorded side is never used to choose. Then compare the sides.

## Results

| Sample | Selected | Agree | Disagree | Unresolved |
|---|---:|---:|---:|---:|
| R, random | 1,000 | 1,000 | 0 | 0 |
| S, SELL-labelled | 1,000 | 1,000 | 0 | 0 |
| D, ambiguous trade-API match (diagnostic) | 50 | 50 | 0 | 0 |

- **Linkage.** Every transaction contains exactly one settlement group for the notification's
  token, and its share amount equals the recorded size exactly in all 2,050 cases.
- **Coverage.** All 19 dates appear. Agreement is complete in both eras, both tokens, and both
  trade-API statuses: 783 shared and 217 feed-only in R.
- **One-sided 95% upper bounds on the mislabelled share** (Clopper–Pearson):
  - 0.30% overall, from R;
  - 0.33% for BUY labels, from R's 904 buys;
  - 0.27% for SELL labels, from R's 96 sells plus S's 1,000.

  These bound notification labels. They are not bounds on window-weighted E1 means or on
  individual result cells.
- **Buy share.** In R, 90.4% of notifications are buys on the chain (Wilson 95% interval
  88.4–92.1%). The full frame's 89.6% lies inside it.
- **Settlement route in R** (descriptive only):
  - 80.1% contain a mint, where a buyer of one token is matched with buyers of the other and a new
    token pair is created;
  - 17.4% are direct only;
  - 2.5% contain a merge.

  This is consistent with the buy share but does not establish its cause.
- **Timing and price.** Block time minus the feed's venue timestamp is 0.66–4.51 s (median 2.26 s).
  The terminal gross amount ratio differs from the feed price by at most 0.005.

## What this does not show

The check found no side-label disagreements in the **sampled recorded** notifications and gives
error-rate bounds for the captured frame. It cannot find trades that the capture missed, so it
says nothing about the capture's completeness. That would need a separate
enumeration that starts from the chain. Nor does it explain why buys dominate.

## Files

| File | Content |
|---|---|
| `census.json` | Pins verified, exact census, trade-API status, hash multiplicity, sampling algorithm, sample hashes |
| `sample_full.csv` | The sealed sample, unblinded after both decoders were frozen (sha256 `5a1a4dcb…`) |
| `blind_cases.json` | What decoder B saw: case ID, transaction, token (sha256 `b3d79f62…`) |
| `fetch_manifest.json`, `exchange_code_provenance.json` | RPC provenance and sha256 of every cached receipt and block header |
| `decoded_A.json`, `decoded_B.json`, `decoder_B.py` | The two independent decodings and Astra's decoder |
| `decoder_comparison.json` | Field-by-field comparison: 0 differences |
| `result.json`, `cases.csv` | Verdict, tables, intervals and bounds; one row per sampled notification |

The raw receipts (40 MB) and block headers (24 MB) are outside git, in
`C:\polybot_recorder\task7_runs\side_chain_check_2026-10-08\`, with Astra's full decoder package
(tests, diagnostics, seal). Each file is pinned in `fetch_manifest.json` or the package's
`SHA256SUMS`.

From the task folder, invoke one subcommand per command:

    python code/quality_check/task7_side_chain_check.py SUBCOMMAND

The sequence is `frame`, `fetch`, `decode`, `packet`, `compare`, then `match`; `compare` also requires
`--decoder-b PATH`. For the existing sealed run, retain the sample and cached decodings and start at `compare`, then `match`.
`frame` refuses to redraw a sealed sample.
