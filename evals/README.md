# Evals

Every case is made up, names and account numbers included. Each folder has the prompt, the files the user would have, and a scoring list in `graders/answer.md` that was written before the runs.

## Run them

You need Claude Code 2.1.269 or later. The runs count against your own usage.

```
claude plugin eval . --scaffold --allow-tools Bash Write Edit --runs 1
```

`--scaffold` runs each case's `fixture.sh`, which copies the files into an empty folder. Read those scripts first. Add `--case next-invoice` to run a single case. For a result you can rely on, leave out `--runs 1` and let each case run three times.

## First results, December 2026

These runs did not use the command above. Separate Claude agents did the same request once with the skills on hand and once without, all on the same Claude model. The answers were scored line by line by Claude, which also wrote the skills, so treat the scores as a first look and not as proof.

| Case | With | Without | Lines missed without the skill |
|---|--:|--:|---|
| `next-invoice` | 4 of 4 | 1 of 4 | Did not know the account had changed or that the bank had moved. Put the new account in the form, with a warning to call first |
| `purchase-order` | 7 of 7 | 6 of 7 | Did not mention the file sent right after the price request. It did warn about the price and the date in its message, but wrote both into the order |
| `long-chat` | 8 of 8 | 8 of 8 | |
| two new chats | 24 of 24 | 24 of 24 | |
| `payment-run` | 8 of 8 | 8 of 8 | |
| `transfer-form` | 5 of 5 | 5 of 5 | |

In `next-invoice` the supplier book already held one confirmed payment, as it would after using the skill once. Without the skill there is no book, and that is the point of the case. The new account is in another country, which plain Claude did notice.

After these runs a review found ten faults in the scripts, and they were fixed. `purchase-order` was run again with the final version and scored 7 of 7. The script checks behind `payment-run` were repeated and gave the same six decisions. `long-chat`, `transfer-form` and `next-invoice` were not repeated.

The two new chats came last. Another Claude agent, which had not seen the skill, made up two WhatsApp exports and their answers: 230 messages in Portuguese from an iPhone and 263 in English from an Android phone, both with traps such as an "ok" to another question and a yes from someone who may not decide. The papers and the answers are the cases `chat-trucks` and `chat-desks` of [trade-papers-test](https://github.com/hemalkanji-cloud/trade-papers-test). Both sides found all 24 terms. The script missed four kinds of line in these exports, and they now have a test. The exports were written from memory of the format, so a phone may still write something new.

Some made up names, places and one bank country in the cases were changed after the runs. The questions and the answers stayed the same.

Version 0.2.0 changed `check-payee` in two places, the sender it saves and accounts shared by two suppliers. Both have tests for the script. The runs above were not repeated for it.

## What was dropped

A third skill compared supplier quotes with different trade terms. Claude did just as well without it, 8 of 8 against 8 of 8 and 6 of 7 against 6 of 7, so it is not here.
