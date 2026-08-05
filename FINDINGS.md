# Findings index

*One page, no detail: which question each module answers, which reading it
pairs with, and where its report lives. The results themselves stay in the
per-module reports — one digestible file per topic.*
**✅ audited & published · 🔎 under audit · 🗓 planned** · *updated 2026-08-05*

| Reading | Question | Report | Status |
|---|---|---|---|
| Harris 1–10 | How do the windows behave? | [Market categorisation](research/01_Foundation/market_categorisation/MARKET_CATEGORISATION_2026-08-04.md) | ✅ |
| Harris 3–7 | What kind of market is this institutionally? | [Market structure](research/01_Foundation/market_structure/MARKET_STRUCTURE_2026-08-05.md) | 🔎 |
| Harris 13–14 *(reading next)* | What does the $0.01 spread compensate? | spread & depth study | 🗓 |
| Glosten–Milgrom 1985 | How toxic are the fills? | markout study | 🗓 |
| Kyle 1985 | Does flow move prices? | impact study | 🗓 |
| Ho–Stoll · Avellaneda–Stoikov · Guéant | How should inventory bend quotes? | quoting ladder | 🗓 |
| Cont · Huang | Do book events predict moves? How do queues fill? | OFI + queue models | 🗓 |
| Feil–Nendel · Bartlett–O'Hara | What changes for binary settlement? | prediction-market extension | 🗓 |

**One-line takeaways so far**

- *Categorisation* (✅): churning markets — 53%/63% of windows flip across
  50/50 ≥ 4 times; median decision at ~⅔ of the window; higher BTC vol ⇒
  earlier decisions.
- *Structure* (🔎): a 24/7 hybrid CLOB with no designated dealer, maker-free
  fees, tight $1-pair parity, a two-tier participant population — market
  making is structurally possible and visibly practiced; its economics for
  us are the open question.

*Infrastructure (not findings): the frozen measurement contract in
[`research/01_Foundation/measurement_contract/`](research/01_Foundation/measurement_contract/). Process
history: [`PROGRESS.md`](PROGRESS.md). Working rules: v10 data as raw input
only, every result re-derived, Sol audit before any push, forward data is
the only evidence.*
