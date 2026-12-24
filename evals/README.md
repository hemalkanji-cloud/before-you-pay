# Evals

Every case is made up, names and account numbers included. Each folder has the prompt, the files the user would have, and a scoring list in `graders/answer.md` that was written before the runs.

## Run them

You need Claude Code 2.1.269 or later. The runs count against your own usage.

```
claude plugin eval . --scaffold --allow-tools Bash Write Edit --runs 1
```

`--scaffold` runs each case's `fixture.sh`, which copies the files into an empty folder. Read those scripts first. Add `--case next-invoice` to run a single case. For a result you can rely on, leave out `--runs 1` and let each case run three times.

## First results, December 2026

These runs did not use the command above. Separate Claude agents did the same request once with the skills on hand and once without, all on Claude Opus 5.6. The answers were scored line by line by Claude, which also wrote the skills, so treat the scores as a first look and not as proof.

| Case | With | Without | Lines missed without the skill |
|---|--:|--:|---|
| `next-invoice` | 4 of 4 | 1 of 4 | Did not know the account had changed or that the bank had moved. Put the new account in the form, with a warning to call first |
| `purchase-order` | 7 of 7 | 6 of 7 | Did not mention the file sent right after the price request. It did warn about the price and the date in its message, but wrote both into the order |
| `long-chat` | 8 of 8 | 8 of 8 | |
| `payment-run` | 8 of 8 | 8 of 8 | |
| `transfer-form` | 5 of 5 | 5 of 5 | |

In `next-invoice` the supplier book already held one confirmed payment, as it would after using the skill once. Without the skill there is no book, and that is the point of the case. The new account is in another country, which plain Claude did notice.

After these runs a review found ten faults in the scripts, and they were fixed. `purchase-order` was run again with the final version and scored 7 of 7. The script checks behind `payment-run` were repeated and gave the same six decisions. `long-chat`, `transfer-form` and `next-invoice` were not repeated.

## What was dropped

A third skill compared supplier quotes with different trade terms. Claude did just as well without it, 8 of 8 against 8 of 8 and 6 of 7 against 6 of 7, so it is not here.
