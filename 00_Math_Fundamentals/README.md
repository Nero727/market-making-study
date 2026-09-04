# Mathematics Fundamentals Preparation Plan

This is the prerequisite mathematics track for the stochastic-processes
lecture and the market-making projects in this repository. It is a learning
plan, not a second project tracker: [TASKS.md](../TASKS.md) remains the only
authoritative list of research deliverables and their status.

## Objective

Build enough probability, calculus, linear algebra, and simulation fluency to
enter the lecture without being overwhelmed, then connect its stochastic-
process material to the later market-making models.

The target is not to prove every theorem before the semester. By the end of
this preparation track, you should be able to:

- manipulate conditional probabilities and expectations;
- recognise common discrete and continuous distributions;
- calculate with vectors, matrices, derivatives, and basic integrals;
- explain Poisson arrivals and finite-state Markov chains;
- understand the intuition behind filtrations, martingales, Brownian motion,
  and stochastic differential equations;
- implement and evaluate simple stochastic simulations in Python; and
- identify which assumptions in a market-making model are mathematical
  conveniences and which are empirically testable.

## How to use the plan

Allow about **5–7 focused hours per week for eight weeks**. A useful weekly
rhythm is:

1. Study the concept for 90 minutes.
2. Work problems by hand for 2–3 hours.
3. Build the small Python lab for 1–2 hours.
4. Explain one result in plain language without looking at the source.

Exercises matter more than page counts. If a readiness check is difficult,
repeat the week rather than rushing into the next textbook.

## Core resources

Choose one main probability course; do not try to read every source cover to
cover.

| Role | Resource | How to use it |
|---|---|---|
| Primary preparation | [Harvard Stat 110: Introduction to Probability](https://stat110.hsites.harvard.edu/) | Follow the lectures and strategic-practice problems for Weeks 1–4. |
| Gentler written alternative | [Grinstead and Snell, *Introduction to Probability*](https://chance.dartmouth.edu/teaching_aids/books_articles/probability_book/pdf.html) | Use when Stat 110 moves too quickly; it is legally available online. |
| Structured course and exercises | [MIT 6.041SC: Probabilistic Systems Analysis](https://ocw.mit.edu/courses/6-041sc-probabilistic-systems-analysis-and-applied-probability-fall-2013/) | Use its notes and problem sets, especially for conditioning, Poisson processes, and Markov chains. |
| Finance bridge | Steven Shreve, *Stochastic Calculus for Finance I* | Read selected discrete-time chapters after Weeks 4–6, not as the first probability book. |
| Lecture reference | J. R. Norris, *Markov Chains* | Consult alongside the university's Markov-chain lectures. |
| Lecture reference | Bernt Øksendal, *Stochastic Differential Equations* | Consult during the SDE part of the lecture; do not front-load it. |
| Later market-making bridge | Cartea, Jaimungal, and Penalva, *Algorithmic and High-Frequency Trading* | Use after the fundamentals when implementing arrival, inventory, and control models. |

Obtain commercial books through the university library or another legal
source. The lecture's own notes and exercise sheets take priority once they
are available.

## Local PDF pack

Run the repository downloader from the project root:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\download_math_fundamentals.ps1
```

It places the following openly hosted study copies in this folder. PDFs are
ignored by Git, so the source links and downloader are the reproducible record;
the files themselves remain local.

| Local file | Role in this plan | Official source |
|---|---|---|
| `01_Etheridge_Elementary_Probability.pdf` | Concise core for Weeks 2–4; Sections 7–8 also introduce Markov and birth/death processes | [Oxford lecture notes](https://www.stats.ox.ac.uk/~etheridg/finmath/2yprobn.pdf) |
| `02_Grinstead_Snell_Introduction_to_Probability.pdf` | Gentler full reference; read selected chapters, not all 510 pages | [Dartmouth author-hosted book](https://chance.dartmouth.edu/teaching_aids/books_articles/probability_book/chapters1-12.pdf) |
| `03_MIT_6.041SC_Poisson_Process_I.pdf` | Week 5 definition, counts, and inter-arrival times | [MIT OpenCourseWare](https://www.ocw.mit.edu/courses/6-041sc-probabilistic-systems-analysis-and-applied-probability-fall-2013/9135c378ced3fd5f2709ab80d7d67818_MIT6_041SCF13_L14.pdf) |
| `04_MIT_6.041SC_Poisson_Process_II.pdf` | Week 5 merging, splitting, and applications | [MIT OpenCourseWare](https://www.ocw.mit.edu/courses/6-041sc-probabilistic-systems-analysis-and-applied-probability-fall-2013/92100e282f5ebf4991bb732cdf9d6902_MIT6_041SCF13_L15.pdf) |
| `05_MIT_6.041SC_Markov_Chains_I.pdf` | Week 6 models and transition probabilities | [MIT OpenCourseWare](https://www.ocw.mit.edu/courses/6-041sc-probabilistic-systems-analysis-and-applied-probability-fall-2013/290daad9889bbffb3b9c1c29f5028f98_MIT6_041SCF13_L16.pdf) |
| `06_MIT_6.041SC_Markov_Chains_II.pdf` | Week 6 state classification and recurrence | [MIT OpenCourseWare](https://www.ocw.mit.edu/courses/6-041sc-probabilistic-systems-analysis-and-applied-probability-fall-2013/0c0f13321d15596341420d11ce07fcc7_MIT6_041SCF13_L17.pdf) |
| `07_MIT_6.041SC_Markov_Chains_III.pdf` | Week 6 steady-state behaviour | [MIT OpenCourseWare](https://www.ocw.mit.edu/courses/6-041sc-probabilistic-systems-analysis-and-applied-probability-fall-2013/3dd39ef98a1da35dbe78dfbd702a4748_MIT6_041SCF13_L18.pdf) |
| `08_Etheridge_Brownian_Motion.pdf` | Week 8 Brownian motion, reflection, and hitting-time intuition | [Oxford lecture notes](https://www.stats.ox.ac.uk/~etheridg/finmath/finan45.pdf) |
| `09_Etheridge_Martingales_and_Ito.pdf` | Weeks 7–8 continuous-time martingales, stochastic integration, and Itô's formula | [Oxford lecture notes](https://www.stats.ox.ac.uk/~etheridg/finmath/finan67.pdf) |
| `10_Etheridge_Problem_Sheets.pdf` | Exercises after the corresponding Etheridge sections | [Oxford problem sheets](https://www.stats.ox.ac.uk/~etheridg/finmath/finanq.pdf) |

Suggested minimum reading order:

1. Weeks 2–4: Etheridge elementary probability, Sections 1–6. Use
   Grinstead–Snell Chapters 3–9 only where you need another explanation or
   more exercises.
2. Week 5: the two MIT Poisson-process notes.
3. Week 6: Etheridge elementary probability, Sections 7–8; the three MIT
   Markov-chain notes; then Grinstead–Snell Chapter 11 for reinforcement.
4. Week 7: Grinstead–Snell Chapter 12, followed by the opening martingale
   material in the Etheridge Sections 6–7 notes.
5. Week 8: the Etheridge Brownian-motion and martingale/Itô notes. Treat the
   formal proofs as previews; the lecture will supply the rigorous treatment.

The PDFs are intentionally a compact preparation set. Shreve, Norris,
Øksendal, and Cartea remain later library references and are not copied here.

## Eight-week preparation sequence

### Week 1 — algebra, calculus, and counting refresh

Study functions, logarithms, exponentials, sums, derivatives, simple
integrals, permutations, and combinations.

Practice:

- differentiate polynomial, exponential, and logarithmic functions;
- integrate simple densities over an interval;
- calculate combinations and interpret a finite sum; and
- use Python/NumPy to evaluate a function over a grid and plot it.

Ready when: you can explain why a probability density must integrate to one
and can differentiate $e^{-\lambda t}$.

### Week 2 — probability rules and conditioning

Study sample spaces, events, complements, unions, intersections,
independence, conditional probability, the law of total probability, and
Bayes' rule.

Practice:

- solve at least 15 conditioning problems by hand;
- draw a probability tree before applying a formula; and
- simulate repeated Bernoulli trials and compare empirical with theoretical
  probabilities.

Ready when: you can distinguish $P(A\mid B)$ from $P(B\mid A)$ and explain
why independent events satisfy $P(A\mid B)=P(A)$ when $P(B)>0$.

### Week 3 — random variables and expectation

Study probability mass/density functions, cumulative distributions,
expectation, variance, covariance, and the Bernoulli, binomial, geometric,
Poisson, exponential, and normal distributions.

Practice:

- derive the mean and variance of simple discrete variables;
- transform a small discrete distribution;
- simulate each named distribution and compare sample moments with theory;
  and
- interpret expectation as a probability-weighted average, not a guaranteed
  outcome.

Ready when: you can choose a plausible distribution for counts, waiting
times, and noisy continuous measurements—and state why.

### Week 4 — joint distributions, conditional expectation, and limits

Study joint and marginal distributions, conditional expectation, covariance,
the law of large numbers, and the central limit theorem.

Practice:

- obtain marginals from a small joint table;
- calculate $E[X\mid Y]$ in a discrete example;
- demonstrate the law of large numbers by simulation; and
- bootstrap the uncertainty of a simulated sample mean.

Ready when: you can explain why, under appropriate sampling and dependence
assumptions, more effective observations reduce sampling error; they do not
remove selection bias, and dependence must be modelled.

### Week 5 — Poisson processes and waiting times

Study counting processes, independent and stationary increments, arrival
rates, exponential inter-arrival times, superposition, and thinning.

Practice:

- derive the probability of $k$ arrivals in a fixed interval;
- simulate inter-arrival times and reconstruct a counting path;
- estimate an arrival rate with an uncertainty interval; and
- test whether a simulated or supplied arrival series visibly violates a
  constant-rate Poisson assumption.

Ready when: you can move between a Poisson count model and exponential
waiting times and can name at least two reasons order arrivals may not be
Poisson.

### Week 6 — Markov chains

Study transition matrices, the Markov property, communication classes,
irreducibility, recurrence and transience, invariant distributions, and
ergodic long-run behaviour. Treat the strong Markov property as lecture-level
material after the basic chain is comfortable.

Practice:

- verify that a transition matrix is valid;
- calculate one-step and multi-step transition probabilities;
- solve for a stationary distribution in a small finite chain; and
- simulate a three-state order-book model such as thin/normal/deep.

Ready when: you can explain the difference between a stationary distribution
and the distribution of the chain at a particular finite time.

### Week 7 — filtrations, random walks, and martingales

Study information sets over time, adapted processes, conditional expectation,
random walks, stopping times, and the martingale idea. Focus on intuition and
small discrete examples before formal proofs.

Practice:

- determine whether simple random-walk transformations are martingales;
- simulate fair and biased random walks;
- compare a stopped process with the unstopped paths; and
- describe precisely what information is available at each time step.

Ready when: you can say what “fair given current information” means without
equating a martingale with a constant or riskless process.

### Week 8 — Brownian motion, SDE intuition, and simulation

Study Brownian increments and scaling, quadratic variation at an intuitive
level, the form $dX_t=\mu(X_t,t)dt+\sigma(X_t,t)dW_t$, Euler–Maruyama
simulation, and the Ornstein–Uhlenbeck process. Leave rigorous Itô calculus,
Girsanov's theorem, and SDE existence proofs for the lecture.

Practice:

- simulate Brownian motion at two time resolutions;
- simulate an Ornstein–Uhlenbeck process and vary its mean-reversion speed;
- check whether simulated increments have the intended mean and variance;
  and
- write down every assumption behind the simulation.

Ready when: you can distinguish drift from diffusion and explain why a finer
simulation grid does not make an inappropriate model correct.

## Connection to the market-making portfolio

This track supports the existing tasks; it does not create duplicate
deliverables.

| Mathematics | Later use in [TASKS.md](../TASKS.md) |
|---|---|
| Conditional probability, expectation, and uncertainty | Factsheet, markouts, impact, and forward evaluation |
| Poisson processes and waiting times | Inventory-skew, baseline market maker, and queue/fill models |
| Markov chains | Snapshot-OFI and queue-depletion models |
| Martingales and Brownian motion | Ho–Stoll and Avellaneda–Stoikov model assumptions |
| SDEs and mean reversion | Inventory and fair-value dynamics; model-comparison work |
| Simulation and bootstrap reasoning | Backtester calibration, sensitivity analysis, and honest uncertainty reporting |
| Calculus and linear algebra | Optimisation, regression, transition matrices, and later HJB work |

The advanced optimisation reading already stored in
[`06_Mathematics`](../06_Mathematics/) remains a later reference. This folder
exists to make that material—and the stochastic-processes lecture—reachable.

## Minimum pre-lecture checkpoint

Before the course starts, aim to be able to complete these without notes:

- calculate a conditional probability using Bayes' rule;
- compute the expectation and variance of a simple random variable;
- explain the relationship between a homogeneous Poisson process and
  independent, identically distributed exponential inter-arrival times;
- multiply a probability vector by a transition matrix;
- simulate a random walk and summarise its outcomes; and
- read a short Python simulation and identify its states, parameters, random
  inputs, and reported statistic.

If some items are still difficult, that is diagnostic—not failure. Begin with
the relevant week and use the lecture exercises as the next feedback loop.

## Working standard

For every mathematical model, record four things:

1. What is random?
2. What information is available at the time of the decision?
3. Which assumptions make the calculation valid?
4. What observation would show that the model is inadequate?

That habit is the direct bridge from classroom mathematics to defensible
market-making research.
