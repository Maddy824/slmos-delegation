# Results, proofs and checks

Every result in the paper, where its proof is, and the test that checks it. Section numbers refer to
`paper/how-far-may-the-assistant-go.pdf`. "Exhaustive" means every suite or tree was searched, so the stated minimum
is certified, not estimated.

## Clarification (Section 6)

| Result | Statement | Check |
|---|---|---|
| Lemma 1 (reduction) | With at least one two-sided reading, a suite is feasible for P+ iff it separates the family plus never-act and always-act. | `test_theory.Reduction.test_lemma_1`: 300 random families, every suite |
| Proposition 1 (identification) | A separating suite answered truthfully singles out the intended reading if it is in the family; readings outside it are not ruled out. | definitional; the free-delivery and 850-cap examples in `test_examples` show the second half |
| Proposition 2 (counting bounds) | With k >= 2 outcomes, a separating suite has at least ceil(log_k N) cases; with binary outcomes and at least one two-sided class, a P+ suite has at least ceil(log2(N2 + 2)). | `test_proposition_2_bounds`; `test_proposition_2_needs_a_two_sided_reading` shows the condition is needed |
| Proposition 3 (nested readings) | A chain of M classes needs M - 1 fixed cases and ceil(log2 M) adaptive questions. | `test_proposition_3_chains` |
| Theorem 1 (additive suite size) | On a product family whose blocks contain the whole block and a non-empty least member, minimum separation is sum d_i and minimum P+ is 1 + sum d_i. | `Products.test_theorem_1`: random product families, exhaustive |
| Corollary 1 | Ten four-level conditions: 31 fixed cases for 4^10 readings. | `test_corollary_1` |
| Corollary 2 (certificate) | A suite is P+ on the product iff it is P+ on the representative family of 1 + sum(\|F_i\| - 1) readings iff the anchored certificate holds. | `test_corollary_2_certificate`: three tests agree on every random suite |
| Proposition 4 (adaptive) | ceil(log2(\|H\| + 1)) <= D+ <= min_j(E_j + sum_{i != j} D_i) <= 1 + sum D_i; three three-level conditions need 6 against a bound of 5; ten four-level conditions need exactly 21. | `test_proposition_4_bounds`, `test_proposition_4_examples` |
| Stopping rule | Stop when the answers fit one reading and, if it is two-sided, include each answer; a constant reading is identified by consistency; no fit means hand back. | `test_examples.Cake`; the demo |
| Proposition 5 (yes answers) | With unbounded amounts and any finite cap possible, no finite run of yes answers to price scenarios shows that a limit should be removed. | `test_all_yes_path_cannot_rule_out_a_cap`, `test_unlisted_cap_answers_like_the_dropped_condition` |
| Confirmation cost | Any strategy needs at least ceil(log2 sum_h 2^c(h)) steps counting one per confirmation; the cake needs 4, attained. "Questions plus one" is not exact in general. | `ConfirmationCost.test_kraft_bound`, `Confirmation.test_cake_bound_is_attained`, `test_questions_plus_one_is_not_exact_in_general` |
| Free-delivery reading | The published four-case suite cannot tell "total at most 800" from "at most 800 with free delivery"; with that reading the fixed suite is 5 and adaptive stays 3. | `FreeDelivery` |

## The check at the write (Section 8)

| Result | Statement | Check |
|---|---|---|
| Proposition 6 (what a guard must observe) | An exact guard exists iff equal observations imply equal decisions; version checks covering the decision are safe but not exact, re-evaluation is exact. | `test_data.TabletTrials.test_proposition_6_on_the_guards` |
| Corollary 3 (smallest state summary) | The smallest summary deciding every product reading has prod(r_i - z_i) + max z_i values; with whole blocks, prod r_i. | `Summary.test_corollary_3_exhaustive` (all 16,129 pairs of three-point families), `test_corollary_3_whole_block` |

## Measured results (Sections 4, 5 and 8)

| Result | Check |
|---|---|
| Table 2: exact, over and under counts for five readers; Wilson intervals | `test_data.Readers.test_table_2`, `test_wilson_intervals` |
| 17 of 55 middle-level requests; 37 of the rules' 99 "do" readings | `test_middle_levels`, `test_do_readings` |
| Cost frontier break-evens 4/63, 19/9, 47/8, and 16/5 for the capped baseline | `test_cost_frontier` (exact fractions) |
| Stale-write and change-of-mind tables | `TabletTrials.test_stale_writes`, `test_change_of_mind` |
| The planned permission-change trial: 450 trials, 188 contested, every cell of Table 10 | `test_permission_change` |

Not checkable from the released data: the 20 parsed conditions (Tables 4 and 5), the held-out run, and the detector
analysis, which need the writers' request text. They were computed by scripts kept with the private data.
