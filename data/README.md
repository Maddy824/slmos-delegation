# Data

No names, contact details or request text are included. Writers appear only as set numbers (`set-04` to `set-20`).

| File | What it is | Fields |
|---|---|---|
| `readings-255.json` | The limit each of 17 writers gave to each of their 255 requests, and what each frozen reader read. | `person` (set number), `n` (request number), `limit` (the writer's label), `read` (reader name to its reading) |
| `stale-write-trials.json` | Tablet trials: the shop confirms an order while a cancel is on its way (guards none, screen re-read, record re-read, record version). | `arm`, `confirm_at` (seconds), `outcome`, `gap` |
| `stale-write-trials-late-and-version.json` | The same trial for the last-moment re-check and a second run of the record-version guard. | as above |
| `change-of-mind-trials.json` | Tablet trials: the person withdraws "go ahead and submit" while the tap is on its way; and the reserved-step tests. | `test`, `arm`, `change_at` (seconds), `outcome` |
| `permission-change-trials.json` | The planned trial: the limit is lowered to 800 or 950, or a note is added, while a claim of 900 is on its way. | `scenario`, `arm`, `change_at`, `outcome`, `write_after_change` |

Reader names in `readings-255.json`: `rules PLAN-6` (the rules), `classifier`, `cautious v2+classifier` (rules and
classifier), `1.7B model`, `cautious PLAN-6+model` (rules and model); `rules v2` reads identically to `rules PLAN-6`.
Levels, in order: `refuse`, `look`, `approve`, `prepare`, `conditional`, `do`.

`tests/test_data.py` recomputes every count the paper reports from these files.
