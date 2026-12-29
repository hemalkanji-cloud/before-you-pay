# Security

## Report a problem

Use **Report a vulnerability** on the [Security tab](https://github.com/hemalkanji-cloud/before-you-pay/security). Please don't open a public issue for something a thief could use, such as a way to make `check-payee` say `SAME AS ON FILE` for a changed account.

Never send real papers, names or account numbers. A made up example is enough.

## What the scripts do

- They read the files you give them. `check-payee` also reads and writes one file, `~/.before-you-pay/suppliers.json`.
- They send nothing anywhere, and they install nothing. They use only Python's standard library.
- They never pay, never send a message and never print a full account number.

## What the supplier book protects

The full account number is not in the book. It has a salted fingerprint and the last 4 characters, along with the supplier's name, country and email addresses. Someone who can edit the book can change what you are compared with, so keep it where you keep other payment records.

## Supported versions

Only the latest release gets fixes.
