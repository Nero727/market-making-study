# Does market making make sense here? — the MM-feasibility checkpoint

> ⚠️ **REVISION 1 UNDER AUDIT (QMS #54)** — this initial checkpoint is
> not yet certified. *(This banner comes off in the post-approval
> commit.)*

*Task 6 in [TASKS.md](../../../TASKS.md) — the rolling MM-feasibility
checkpoint (QMS #52/#53 approved design). Initial checkpoint,
2026-08-14, over the certified outputs currently available from tasks
1–5; later task outputs are admitted only once certified, and each
substantive revision of this one in-place report is audited. Every
claim below carries a bracketed claim ID and is present in
[`outputs/feasibility_claim_ledger.json`](outputs/feasibility_claim_ledger.json),
built and gated by
[`verify_feasibility_claims.py`](verify_feasibility_claims.py) from
pinned certified artifacts — the report states nothing the ledger does
not carry. Statuses: **documented** (an official source states it),
**measured** (a certified computation established it), **open** (no
certified result), **hypothesis** (interpretation only). Populations
are named per claim and are never mixed: no co-occurrence or causal
inference is drawn across them.*

## 1. The question, and the Harris frame

The operator's question: **is market making possible on the m15 BTC
up/down market at all — and what are the currently visible points for
and against?** Harris (chs. 13–14) supplies the conceptual frame: a
dealer's spread must pay for adverse selection, inventory risk, and
order processing. That frame organises §§3–4; it supplies
interpretation and hypotheses, never empirical confirmation. This
checkpoint is explicitly **not** an EV or go/no-go verdict: historical
results are hypotheses and calibrations, and confirmatory economic
evidence can come only from the preregistered untouched-forward
evaluation (task 17).

## 2. Is it possible? Structural feasibility

Structurally, yes — and it was practiced:

- The venue is a continuous-auction, order-driven CLOB with signed
  orders, off-chain matching, and on-chain settlement [STRUCT_CLOB,
  documented]; post-only orders exist [STRUCT_POST_ONLY, documented];
  there is no designated dealer — liquidity provision is voluntary and
  open [STRUCT_NO_DEALER, documented].
- The study wallet ran **94.98% maker** across its 368,937 analytical
  fill rows (~$7.07M) [WALLET_MAKER_SHARE, WALLET_ANALYTICAL_ROWS,
  WALLET_ANALYTICAL_USDC — measured; population
  MARCH_WALLET_ANALYTICAL_FILLS_368937, window count unknown by
  construction]. This measures **that wallet's own behavior**, not
  venue-wide making [SYN_STRUCTURALLY_POSSIBLE, synthesis].
- The market to quote into was there to be quoted: within the July
  capture's observed recorder spans (99.56% of the 24.8-day wall time),
  every one of the 2,363 full-session windows had book data, none
  missing; eight calendar slots inside the capture's one large
  inter-session gap are unobserved [SESSION_FULL_WINDOWS,
  SESSION_MISSING, SESSION_UNOBSERVED_SLOTS, SESSION_SPAN_SHARE —
  measured; population JULY_FULL_SESSION_2363].

## 3. Potentially favourable historical findings

Each item ends with the economic link it does **not** establish.

1. **The fee design pays makers and charges takers.** The pinned March
   schedule is taker-only — `fee = C × p × feeRate × (p × (1 − p))^exponent`
   with a documented 1.5625% exact peak and a 20% maker-rebate program
   parameter [FEE_MARCH_FORMULA, FEE_MARCH_PEAK, FEE_REBATE_PARAM —
   documented]; the post-window V2 page states "Makers are never
   charged fees" [FEE_V2_MAKER_SENTENCE, documented]. *Missing link:
   these are documented schedule parameters, not measured engine
   charges or rebate receipts [ENGINE_FEES_OPEN, open].*
2. **The quoted spread is a one-cent constant.** Median $0.01 on both
   bases [SPREAD_MEDIAN_POOLED, SPREAD_MEDIAN_PRIMARY, measured] and in
   every certified cut [SPREAD_EVERY_CUT, measured]; >2-cent snapshots
   are 2.0% [SPREAD_TAIL_GT2C, measured; population
   MARCH_TAPE_SPREAD_468]. *Missing link: a gross quoted spread is not
   realized or net spread capture — fills, adverse selection, and fees
   are not priced here.*
3. **Displayed size is substantial and grows into expiry.** Median
   within-a-cent depth 1,797 shares, rising to 2,365 in the final three
   minutes after a 1,640 dip at 9–12 min [DEPTH_WITHIN1C_MEDIAN,
   DEPTH_TTR_LATE, DEPTH_TTR_EARLYDIP — measured; population
   MARCH_DEPTH_SOURCE_489]. *Missing link: displayed depth says nothing
   about fill probability or queue value for a new quote.*
4. **Sub-cent price competition is overwhelmingly concentrated in
   extreme UP-mid price states** — 93.7% pooled / 96.0% primary of all
   off-cent observations sit in the two extreme bands
   [SUBCENT_REVERSE_POOLED, SUBCENT_REVERSE_PRIMARY — measured;
   population MARCH_TAPE_SPREAD_468]. *Missing link: this describes
   where fine-grid quoting occurred, not who wins it or what interior
   quoting earns.*
5. **The two legs price coherently.** Quote-centre pair parity within
   one cent in 98.9% of 343,682 both-legs-valid snapshots [PARITY_WITHIN_1C,
   PARITY_N — measured; population MARCH_TAPE_SPREAD_468] — a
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
   *plausible inventory-risk pressure* on any resting quote — measured
   inventory loss exists in no certified result
   [SYN_CHURN_INVENTORY_RISK, hypothesis].
2. **Depth is thinnest where the market is contested.** Within-a-cent
   medians: ~7,513 / ~7,473 shares at the extreme bands versus ~1,475
   at p40–60 [DEPTH_TAIL_P0005, DEPTH_TAIL_P95100, DEPTH_MIDDLE_P4060 —
   measured; population MARCH_DEPTH_SOURCE_489; the ~5:1 U-shape:
   SYN_DEPTH_U_SHAPE, synthesis]. No claim is made that this reflects
   greater competition or an inventory-risk peak — those inferences are
   not certified.
3. **Deep tail queues are economically ambiguous.** Without queue
   position and fill probability (task 13), large tail queues are not
   an established maker benefit [SYN_QUEUES_AMBIGUOUS, hypothesis].
4. **The touch is usually one-sided.** Top-of-book imbalance pooled
   quartiles −0.630 / +0.643 [IMBALANCE_P25, IMBALANCE_P75 — measured;
   population MARCH_DEPTH_SOURCE_489], stated as dispersion only.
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
  per-window ledger under its certified manifest pin [WALLET_PNL,
  WALLET_PNL_ROWS, WALLET_PNL_POSITIVE — measured; population
  WALLET_LEDGER_478] — historical wallet ledger PnL, **unattributed to
  spread capture versus direction** [PNL_UNATTRIBUTED, open], and not
  MM EV.
- Engine-applied fees (any era) [ENGINE_FEES_OPEN, open]; queue
  position and fill probability (task 13); adverse selection (task 7);
  per-market fee applicability.

## 6. What would settle it

In order of the task table: task 7 (markout — prices adverse
selection), task 8 (price impact), tasks 9–11 (inventory-skew, baseline
maker, model comparison — turn the Harris frame into models), tasks
12–13 (OFI, queue-depletion/fill probability — price the queues of
§§3–4), tasks 14–15 (binary-contract quoting, prediction-market adverse
selection), task 16 (queue-aware backtester with P&L attribution), and
finally task 17 — the preregistered untouched-forward evaluation, the
only source of confirmatory economic evidence under the study's rules.

## 7. Honesty box

- Initial checkpoint over tasks 1–5's certified outputs only; one
  versioned in-place report; later task outputs enter only once
  certified; each substantive revision is audited. m15-only; no v10
  result, label, or conclusion is imported.
- Task 3 is methodological (the measurement contract) and contributes
  definitions, not findings; task 4 has no completed certified outcome
  at this checkpoint — nothing here rests on it.
- Every claim is ledger-backed with a pinned source and a named
  population; empirical claims are single-population; the four
  synthesis claims expose their dependencies and assert neither
  co-occurrence nor causality across populations.
- The wallet-behavior findings are the study wallet's own conduct seen
  through wallet-relative, phantom-excluded fills; they establish
  nothing about venue-wide making. Its window count is recorded as
  unknown rather than guessed.
- Historical findings are hypotheses and calibrations under the study's
  working rules — the word "evidence" is reserved for task 17's
  untouched-forward data, which does not exist yet.
