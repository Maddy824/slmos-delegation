# slmos-delegation

**How far may the assistant go?** Reading delegation limits and testing conditional instructions with their authors.

A phone assistant can understand a task and still go further than the person meant. *"Book it if a 2-hour slot is free."
"Put my groceries in the basket, I'll check it and pay." "Order the cake, only if it's under 800."* Each request carries
a limit: look only, prepare and stop, act only if a condition holds, or do it all. This repository holds the paper, the
algorithm, the data that can be shared, the tests that recompute every published number, and a demo you can open in a
browser.

> Status: **research preview.** No licence has been chosen yet, so all rights are reserved for now; please ask before reusing the code or data.

## The contribution in five minutes

**1. People state limits in their own words, and a small model reads them badly.** Seventeen people wrote 255 requests
and labelled the limit they meant on a six-level scale (refuse, look, approve each step, prepare, conditional, do).
Frozen code rules matched 181 labels; a prompted 1.7B on-device model matched 54. But the rules matched only 17 of the 55
requests that reserved a final step or imposed a condition, and 37 of their 99 readings of "do it all" went beyond what
the writer allowed. A cost frontier over five readers shows that error cost alone can favour a reader that never
prepares anything.

**2. Clarifying a condition is finite identification, and it has a clean answer.** "Under 800" may mean the item price
or the delivered total, with or without 800 itself; the condition may also have been dropped. Treat each reading as a
rule that acts on some concrete scenarios and skips others. Ask scenarios whose answers tell the readings apart, and
require every reading that can go either way to be shown both acting and not acting (problem P+).

* **Lemma 1.** P+ is ordinary test cover on the family with "never act" and "always act" added.
* **Theorem 1.** For independent conditions combined by "and", the readings multiply but the minimum fixed suite grows
  by a sum: it is `1 + sum_i d_i`, where `d_i` is the cost of separating condition `i`'s readings. The extra case is
  one where the strictest reading acts; every minimum separating suite leaves it out, so an executor that never acts
  passes all of them.
* **Corollary 2.** A suite can be certified on a small representative family of `1 + sum_i (|F_i| - 1)` readings.
* **Proposition 4.** Bounds on adaptive (one-at-a-time) questioning that coincide for some families.
* **Proposition 5.** Yes answers to price scenarios cannot establish that a limit should be removed when any finite cap
  is possible, so removal, and any reading wider than the strictest, needs an explicit confirmation. Its cost is
  bounded below by `ceil(log2 sum_h 2^c(h))` (Kraft's inequality).

Ten conditions with four readings each: 1,048,576 combined readings, 31 fixed scenarios, 21 adaptive questions.

**3. The limit has to be checked again when the app writes.** In tablet trials with stand-in apps, a limit checked from
outside the app let stale and wrong-actor writes through. Inside the app's write, version checks covering the decision
were safe but refused every write that was still permitted (43 of 43), while re-evaluating the limit let no over-limit
write through (0 of 15) and refused no permitted one (0 of 16).

* **Proposition 6.** A check can be exact only if what it observes determines the decision.
* **Corollary 3.** The smallest state summary that decides every combined reading has
  `prod_i (r_i - z_i) + max_i z_i` values: 20 bits for ten four-level conditions.

**What is proven, measured and proposed.** The theorems are proven and checked by exhaustive search. The reader
results and tablet trials are measured. The confirmation safeguard and the integrated pipeline, in which the confirmed
reading is what the app's write evaluates, are proposed and not yet built. No person has yet answered the stronger
suites, and no one's own task has been completed in a real app. See the paper's limitations.

## Try it

```sh
open demo/index.html                       # the demo: no server, no network
python3 -m unittest discover -s tests      # 29 tests, about a second; Python 3.8+, no dependencies
```

## What is here

| Path | Contents |
|---|---|
| [paper/](paper/) | The paper (PDF and LaTeX source). Proofs are in Sections 6 and 8. |
| [docs/results.md](docs/results.md) | Every result, where its proof is, and which test checks it. |
| [slmos_delegation/](slmos_delegation/) | The clarification algorithm: suites, adaptive questioning, product families, certificates, state summaries, confirmation cost (`suites.py`); the write-time guard analysis (`guards.py`); the worked example (`cake.py`). |
| [tests/](tests/) | Verification: the theory on random instances, the worked examples, and every published count recomputed from `data/`. |
| [data/](data/) | Anonymised data: the 255 writer labels with each reader's output, and the tablet trial logs. See [data/README.md](data/README.md). |
| [demo/](demo/) | The interactive demonstration. |
| [experiments/tablet/](experiments/tablet/) | The tablet harness that produced the trial logs (needs an Android tablet and adb). |
| [reference/](reference/) | The frozen condition compiler used in the held-out run, byte-identical to its recorded hash. |

## Citing

See [CITATION.cff](CITATION.cff), or use GitHub's "Cite this repository" button.
