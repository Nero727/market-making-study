# Does market making make sense here? — the MM-feasibility checkpoint

*Task 6 in [TASKS.md](../../../TASKS.md) — the rolling MM-feasibility
checkpoint (QMS #52/#53 approved design; the #54, #55, and #56 audit findings applied). Initial
checkpoint, 2026-08-14, over the certified outputs currently available
from tasks 1–5; later task outputs are admitted only once certified, and
each substantive revision of this one in-place report is audited.
Definitional amendment 2026-08-19 (operator-directed): §2 now spells out
what a CLOB is; no claim, number, or ledger change. Navigation amendment
2026-09-04 (operator-directed task-table change): the price-impact task was
retired and the later tasks renumbered, so §6 and the two task-16 references
now follow the renumbered table; no claim, number, or ledger change.*

*Claim discipline: every **empirical claim about the market** below
carries a bracketed claim ID and is present in
[`outputs/feasibility_claim_ledger.json`](outputs/feasibility_claim_ledger.json),
built and gated by
[`verify_feasibility_claims.py`](verify_feasibility_claims.py) from
pinned certified artifacts. Four statement classes are **declared
exempt** from ledger backing because they assert no market fact: the
Harris framing (§1), marked definitional statements (§2), task-table
navigation (§6), and study-status notes (§7, marked). Statuses: **documented** (an official source states it),
**measured** (a certified computation established it), **open** (no
certified result), **hypothesis** (interpretation only). Populations are
named per claim and never mixed: no co-occurrence or causal inference is
drawn across them.*

## 1. The question, and the Harris frame

The operator's question: **is market making possible on the m15 BTC
up/down market at all — and what are the currently visible points for
and against?** Harris (chs. 13–14) supplies the conceptual frame — a
dealer's spread must pay for adverse selection, inventory risk, and
order processing — and that frame organises §§3–4 as *interpretation
and hypotheses, never empirical confirmation* (exempt framing, not a
ledger claim). This checkpoint is explicitly **not** an EV or go/no-go
verdict: historical results are hypotheses and calibrations, and
confirmatory economic evidence can come only from the preregistered
untouched-forward evaluation (task 16).

## 2. Is it possible? Structural feasibility

Structurally, yes — and it was practiced:

- The venue is a continuous-auction, order-driven **central limit
  order book (CLOB)** — the exchange design in which participants'
  resting limit orders are collected into one shared book organized by
  price, and incoming marketable orders execute against that resting
  liquidity (a marked definitional statement, not a ledger claim: the
  definition itself establishes no visibility claim — the venue's
  public book is separately documented in the task-2 report's
  Transparency row — and matching/tie-breaking priority remains open) — here with signed
  orders, off-chain matching, and on-chain settlement [STRUCT_CLOB,
  documented]; post-only orders exist
  [STRUCT_POST_ONLY, documented];
  there is no designated dealer — liquidity provision is voluntary and
  open [STRUCT_NO_DEALER, documented].
- The study wallet ran **94.98% maker** across its 368,937 analytical
  fill rows (~$7.07M) [WALLET_MAKER_SHARE, WALLET_ANALYTICAL_ROWS,
  WALLET_ANALYTICAL_USDC — measured; population
  MARCH_WALLET_ANALYTICAL_FILLS_368937, window count unknown by
  construction]. This measures **that wallet's own behavior**, not
  venue-wide making [SYN_STRUCTURALLY_POSSIBLE, synthesis].
- Book data was present in every expected slot within observed capture:
  across the July capture's observed recorder spans (99.56% of the
  24.76-day wall span), all 2,363 full-session windows had book data,
  none missing; eight calendar slots inside the capture's one large
  inter-session gap are unobserved [SESSION_FULL_WINDOWS,
  SESSION_MISSING, SESSION_UNOBSERVED_SLOTS, SESSION_SPAN_SHARE,
  SESSION_WALL_DAYS — measured; population JULY_FULL_SESSION_2363].
  This establishes book-data presence, nothing more.

## 3. Potentially favourable historical findings

Each item ends with the economic link it does **not** establish.

1. **The documented March schedule is taker-only, funding the
   maker-rebate program** [FEE_MARCH_TAKER_ONLY, documented] —
   `fee = C × p × feeRate × (p × (1 − p))^exponent` [FEE_MARCH_FORMULA,
   documented] with a documented 1.5625% exact peak [FEE_MARCH_PEAK,
   documented] and a 20% maker-rebate program parameter
   [FEE_REBATE_PARAM, documented]; the post-window V2 page states
   "Makers are never charged fees. Only takers pay fees."
   [FEE_V2_MAKER_SENTENCE, documented — post-window]. *Missing link:
   these are documented schedule parameters — engine-applied charges
   and rebate receipts remain unverified [ENGINE_FEES_OPEN, open].*
2. **The measured median quoted spread is $0.01** on both bases
   [SPREAD_MEDIAN_POOLED, SPREAD_MEDIAN_PRIMARY — measured] and in
   every certified cut [SPREAD_EVERY_CUT, measured]; >2-cent snapshots
   are 2.0% [SPREAD_TAIL_GT2C, measured] (population
   MARCH_TAPE_SPREAD_468). *Missing link: a gross quoted spread is not
   realized or net spread capture — fills, adverse selection, and fees
   are not priced here.*
3. **Median within-a-cent displayed size is 1,797 shares, and the
   pooled time-to-resolution buckets place the deepest median books in
   the final three minutes.** Overall median 1,797
   [DEPTH_WITHIN1C_MEDIAN]; pooled bucket medians 1,640 at 9–12 min and
   2,365 in the final three minutes [DEPTH_TTR_EARLYDIP,
   DEPTH_TTR_LATE] (all measured; population MARCH_DEPTH_SOURCE_489;
   a pooled bucket association with composition caveats — not
   within-window dynamics). *Missing link: displayed depth says nothing
   about fill probability or queue value for a new quote.*
4. **Sub-cent quoting is overwhelmingly concentrated in extreme UP-mid
   price states** — 93.7% pooled / 96.0% primary of all off-cent
   observations sit in the two extreme bands [SUBCENT_REVERSE_POOLED,
   SUBCENT_REVERSE_PRIMARY — measured; population
   MARCH_TAPE_SPREAD_468]. *Missing link: this describes where
   fine-grid quoting occurred, not who wins it or what interior quoting
   earns.*
5. **The two legs price coherently.** Quote-centre pair parity within
   one cent in 98.9% of 343,682 both-legs-valid snapshots
   [PARITY_WITHIN_1C — measured; population MARCH_TAPE_SPREAD_468] — a
   complementarity fact, not arbitrage or profitability evidence;
   executable pair sums straddle $1 [PARITY_NOT_ARB, measured].

## 4. Potentially adverse or ambiguous considerations

1. **The market churns.** WHIPSAW windows are 62.1% of the July
   population [WHIPSAW_PCT_JULY] with 6.71 mean true side-changes
   [CROSSINGS_JULY] and a 0.596 median decision point
   [DECISION_MEDIAN_JULY]; the probability spends 24.4% of valid time
   in 0.40–0.60 [MIDDLE_TIME_JULY] (all measured; population
   JULY_FULL_SESSION_2363; March baseline 63.5% [WHIPSAW_PCT_MARCH,
   population MARCH_CATEGORISED_468]). Under Harris, churn is a
   *plausible inventory-risk pressure* on any resting quote — inventory
   risk is named but unmeasured in the certified record
   [INVENTORY_RISK_UNMEASURED, open; SYN_CHURN_INVENTORY_RISK,
   hypothesis].
2. **Depth is thinnest where the market is contested.** Within-a-cent
   pooled medians across all seven bands: 7,513 / 1,880 / 1,473 /
   1,475 / 1,449 / 1,828 / 7,473 [DEPTH_BAND_P0005, DEPTH_BAND_P0520,
   DEPTH_BAND_P2040, DEPTH_BAND_P4060, DEPTH_BAND_P6080,
   DEPTH_BAND_P8095, DEPTH_BAND_P95100 — measured; population
   MARCH_DEPTH_SOURCE_489; the U-shape: SYN_DEPTH_U_SHAPE,
   synthesis]. No claim is made that this reflects
   greater competition or an inventory-risk peak — those inferences are
   not certified.
3. **Deep tail queues are economically ambiguous.** Exact queue
   position is unavailable in this data [QUEUE_POSITION_OPEN, open], so
   large tail queues are not an established maker benefit
   [SYN_QUEUES_AMBIGUOUS, hypothesis].
4. **Imbalance quartiles are widely separated.** Top-of-book
   imbalance pooled quartiles −0.630 / +0.643 [IMBALANCE_P25,
   IMBALANCE_P75 — measured; population MARCH_DEPTH_SOURCE_489],
   stated as dispersion only; no one-sidedness interpretation is
   claimed.
5. **Adverse selection is unpriced** [ADVERSE_SELECTION_OPEN, open] —
   the task-7 markout study is the discriminator. **Terminal risk at
   expiry is an open mechanism** [TERMINAL_RISK_OPEN, open]. **The
   documented March taker-fee peak (1.5625% at p = 0.5) is a schedule
   parameter** [FEE_MARCH_PEAK, documented] — what taker-side inventory
   management would actually have cost is not measured.

## 5. What is not established

- **The economics.** "Economically, for us: not established" is the
  certified position [ECON_NOT_ESTABLISHED, open]. The study wallet's
  ledger shows **+$79,163.09 over 478 windows (287 strictly
  positive)**, re-derived in exact Decimal from the authoritative
  per-window ledger under the parsed certified manifest pin
  [WALLET_PNL, WALLET_PNL_ROWS, WALLET_PNL_POSITIVE — measured;
  population WALLET_LEDGER_478] — historical wallet ledger PnL,
  **unattributed to spread capture versus direction** [PNL_UNATTRIBUTED,
  open], and not MM EV.
- Engine-applied fees (any era) [ENGINE_FEES_OPEN, open]; per-market
  fee applicability [FEE_APPLICABILITY_OPEN, open]; exact queue
  position and therefore fill probability [QUEUE_POSITION_OPEN, open];
  adverse selection [ADVERSE_SELECTION_OPEN, open].

## 6. What would settle it *(task-table navigation — exempt)*

This section navigates the current task table (see
[TASKS.md](../../../TASKS.md)) and asserts no empirical fact: task 7
(markout — prices adverse selection), tasks 8–10 (inventory-skew,
baseline maker, model comparison), tasks 11–12 (OFI, queue-depletion/fill
probability), tasks 13–14 (binary-contract quoting, prediction-market
adverse selection), task 15 (queue-aware backtester with P&L
attribution), and task 16 — the preregistered untouched-forward
evaluation, the only source of confirmatory economic evidence under the
study's rules.

## 7. Honesty box

- Initial checkpoint over tasks 1–5's certified outputs only; one
  versioned in-place report; later task outputs enter only once
  certified; each substantive revision is audited. m15-only; no v10
  result, label, or conclusion is imported.
- *(Study-status note — exempt)* Task 3 is methodological (the
  measurement contract) and contributes definitions, not findings;
  task 4 has no completed certified outcome at this checkpoint —
  nothing here rests on it.
- Every empirical claim is ledger-backed with a pinned source, a
  code-derived population, a source-derived or witness-reconciled
  status, and denominators/basis where the source provides them;
  empirical claims are single-population; the four synthesis claims
  expose their dependencies, derive their population from them, and
  assert neither co-occurrence nor causality across populations.
- The wallet-behavior findings [WALLET_MAKER_SHARE,
  WALLET_ANALYTICAL_ROWS, WALLET_ANALYTICAL_USDC — measured; population
  MARCH_WALLET_ANALYTICAL_FILLS_368937] are the study wallet's own
  conduct seen through wallet-relative, phantom-excluded fills; they
  establish nothing about venue-wide making. The population's window
  count is recorded as unknown (null) rather than guessed.
- Historical findings are hypotheses and calibrations under the study's
  working rules — the word "evidence" is reserved for task 16's
  untouched-forward data, which does not exist yet.
