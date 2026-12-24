# Contributing

Thank you for looking. Small, tested changes are the easiest to accept.

## Never send real papers

No real chats, invoices, account numbers, phone numbers or names, not even in an issue. Make up a short example that shows the same problem. Use web addresses that end in `.example` and the sample account numbers in [tests/test_payee.py](tests/test_payee.py).

## Good first contributions

- A WhatsApp export format that does not parse. Send two or three made up lines and say which phone and language they come from.
- Labels for hidden media and deleted messages in another language.
- A lookalike domain that `check-payee` misses, or a real one that it wrongly stops.
- Check digits for the domestic account numbers of another country, with a link to the public rule.

## Rules for the code

- Python standard library only, version 3.10 or later.
- A missing fact is reported as missing. It is never filled with a guess.
- No message may call a payment safe.
- Full account numbers are never printed or saved.
- Every fix comes with a test that fails without it.

## Before you open a pull request

```
python3 -m unittest discover -s tests
claude plugin validate . --strict
```

If you change the wording of a `SKILL.md`, run the evals for that skill too. See [evals/README.md](evals/README.md).
