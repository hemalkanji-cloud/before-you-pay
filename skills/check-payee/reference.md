# payee.json

```json
{
  "known": {
    "name": "Example Pumps Lda",
    "country": "PT",
    "emails": ["sales@examplepumps.example"],
    "accounts": [
      {"account": "PT50 0002 0123 1234 5678 9015 4", "bank_country": "PT", "name": "Example Pumps Lda"}
    ]
  },
  "new": {
    "name": "Example Pumps Trading",
    "account": "GB29 NWBK 6016 1331 9268 19",
    "bank_country": "GB",
    "bic": "NWBKGB2L",
    "sender": "sales@exarnplepumps.example",
    "reply_to": "accounts@examplepumps-billing.example"
  }
}
```

To check several payments at once, put these objects in a list and give each `new` a `"ref"` such as the invoice number.

Countries are two letter codes. `"routing"` is the bank or branch code where the country uses one. Give it or the `bic` whenever the account is not an IBAN, because two banks can use the same account number. Only `new` with an `account` is required. With nothing in `known` and no entry in the supplier book, the best result is `CALL FIRST`.

## The supplier book

`remember` saves the `new` part of the file to `~/.before-you-pay/suppliers.json`. Use `--book PATH` before the command to keep it somewhere else, such as a shared folder.

The book holds the supplier's name, country and email addresses, and for each account the last 4 characters, the bank country, the SWIFT and routing codes, the date, how it was confirmed, and a salted fingerprint. The full number is not in it. Anyone who can edit the book can change what you are compared with, so treat it like any other payment record.

A sender whose domain copies one in the book is not saved with the account, unless you add `--trust-sender`. An account that another supplier already uses, in the book or in the same payment run, is reported as a reason to call.

A supplier is found by name, then by exact address, then by a domain that only one supplier in the book uses. What is in the book counts for more than old papers. A sender whose domain imitates one in the book is reported too.

## What is tested

| Test | What it proves | What it does not prove |
|---|---|---|
| IBAN length and check digits | The number was not mistyped | That the account exists or who owns it |
| NIB check digits (Portugal, Mozambique, Angola, Cape Verde, São Tomé) | Same | Same |
| US routing number check digit | The bank code is well formed | Anything about the account number |
| SWIFT code shape and country | It fits the account's country | That the code is in use |
| Account, name and bank country against your records | Something changed or not | That your records are right |
| Account against your other suppliers | Two firms use one account | That it is fraud. Sister firms and factoring companies share accounts |
| Domain against your records | The sender uses a different or lookalike domain | That a matching mailbox was not broken into |

IBAN lengths come from the registry that SWIFT publishes. Angola, Cape Verde and Mozambique use the IBAN form without being in that registry, so a bank abroad may ask for the domestic number too.

A criminal who opens a real account gets a number that passes every arithmetic test. That is why a changed account always means a call, however clean it looks.
