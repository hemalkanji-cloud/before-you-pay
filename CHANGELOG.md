# Changelog

## 0.2.0

- `check-payee` no longer saves a lookalike sender together with a confirmed account. Before this, one phone call about the account also made the fake address trusted. If you used `remember` with an older version, run `forget` and save again for any supplier whose address you are not sure of.
- `check-payee` tells you when the account already belongs to another supplier, in your book or in the same payment run.
- Both skills say what to do in agents that do not fill in the script path.
- Each release has the skills as zip files, for people who do not use a terminal.

## 0.1.1

- `agreed-terms` now marks these as things nobody can read: photos that open once, messages that never arrived, missed group calls, and messages deleted on a phone in European Portuguese.

## 0.1.0

First version.

- `agreed-terms`: reads a WhatsApp export, sorts terms into agreed, open and disputed, and tests every quote against the chat.
- `check-payee`: tests account numbers, compares details with earlier records, spots lookalike domains, and keeps a supplier book of confirmed accounts.
