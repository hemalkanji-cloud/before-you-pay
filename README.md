# before-you-pay

[![tests](https://github.com/hemalkanji-cloud/before-you-pay/actions/workflows/test.yml/badge.svg)](https://github.com/hemalkanji-cloud/before-you-pay/actions/workflows/test.yml)
[![licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

You pay suppliers by bank transfer. Often the deal was made in a WhatsApp chat, and the bill came by email.

One day a bill comes in that looks like all the others. Same logo, same amount, same friendly name. Only the bank account is new. You press Send, the money is gone, and your name is on the payment.

before-you-pay is for the person who presses Send, in a small business where nobody else checks. It gives Claude two jobs to do first:

| Before you... | Claude tells you |
|---|---|
| pay a bill | if the bank account is the one you know ([`check-payee`](skills/check-payee/SKILL.md)) |
| order or pay from a chat | what you really agreed, and which message proves it ([`agreed-terms`](skills/agreed-terms/SKILL.md)) |

![Two emails that look the same. The fake one is written with r and n in place of m, and check-payee says stop.](docs/lookalike.png)

**Why install it, when you could just ask Claude?** Because it remembers. Each time you confirm an account by phone, it can save it on your own computer. Months later a changed account is noticed, even if you've lost the old bill. In my test of that case it got 4 of 4 points, and Claude without it got 1 of 4. That was one run each. When the old bills were at hand, both did equally well.

**What it won't do:** tell you that a payment is safe. A changed account always ends in a phone call to a number you already had.

**Don't want to install anything?** Copy the short check from [free-checks.md](free-checks.md) into any AI you use.

It needs Claude and Python 3.10 or later. The scripts send nothing anywhere.

## Install

**Claude Code**

```
/plugin marketplace add hemalkanji-cloud/before-you-pay
/plugin install before-you-pay@before-you-pay
```

**Claude on the web or desktop:** open your [plugins page](https://claude.ai/customize/plugins), choose **Add**, then **Add marketplace**, and enter `hemalkanji-cloud/before-you-pay`.

**No terminal:** download `check-payee.zip` or `agreed-terms.zip` from the [latest release](https://github.com/hemalkanji-cloud/before-you-pay/releases/latest) and add it to Claude as a skill.

**Other agents** that read skills, such as Codex and Cursor:

```
npx skills add hemalkanji-cloud/before-you-pay
```

I tested that this puts the files in place for Codex. I haven't tested how well other agents follow the skills.

Then ask in your own words, for example "Fill in the transfer form for this invoice" or "Write the purchase order from this chat". Claude picks the skill.

## agreed-terms

You export the chat from WhatsApp and give Claude the file. This is part of [a made up one](examples/chat.txt):

```
02/03/2026, 09:41 - Marco Verde: Melhor preço 131 EUR, com 2 anos de garantia
02/03/2026, 09:43 - Dina (Baobab Agro): Fechado, 131 EUR
02/03/2026, 09:44 - Dina (Baobab Agro): Delivery before 20 April please, the season starts
02/03/2026, 10:15 - Marco Verde: Vou confirmar com a fábrica
05/03/2026, 16:07 - Marco Verde: Dina, a garantia fica em 1 ano neste modelo
```

And this is what comes out of it:

| Term | Value | Status | Proof |
|---|---|---|---|
| Price | 131 EUR | agreed | #5 Marco: "Melhor preço 131 EUR", #6 Dina: "Fechado, 131 EUR" |
| Delivery | before 20 April | **open** | #8 Marco only said "Vou confirmar com a fábrica" |
| Warranty | 2 years, then 1 | **disputed** | #6 Dina accepted 2 years, #13 Marco changed it alone |

Before Claude shows you the table, the script tests it against the chat. Every quote must exist word for word, the right person must have written it, and an agreed term needs an offer from one side and an accept from the other. It lists every message after the offer that touches an agreed term, so a price that changed two weeks later is not missed. It also points out voice notes, calls and deleted messages that nobody can read from the export.

It reads Android and iPhone exports, with the date orders used in different countries. Chats can be in any language. The labels for hidden media and deleted messages are known in English, Portuguese and Spanish.

## check-payee

A real supplier's mailbox gets broken into, and the next invoice looks perfect except for the bank account. Here is the check on [a made up invoice](examples/payee.json):

```
STOP (account ending 6819)
Do not pay. Call the supplier on a number you already used before this message arrived.

Red flags:
- the bank country moved from PT to GB
- the money would go to "Verde Trading Ltd", but the name on file is "Bombas Verde Lda"
- sender: verdepurnps.example is written to look like verdepumps.example
```

Look at the last line again. The fake address has `rn` where the real one has `m`.

When you confirm an account by phone, Claude can save it in a **supplier book** on your computer. Months later, in a new conversation, a changed account is noticed even if you did not bring the old invoice. The book keeps a fingerprint and the last 4 characters of each account, never the full number.

It also tells you when two suppliers use the same account, and it won't save a lookalike address just because the account was right.

The skill never says that a payment is safe. A thief with a real bank account passes every arithmetic test, so a changed account always ends in a phone call.

## Does it beat Claude on its own?

I tested each skill against the same Claude model without it, on made up cases with traps in them. Sometimes it made no difference, and those results are here too.

| Case | With | Without | What was different |
|---|--:|--:|---|
| Invoice from a hacked mailbox, no old papers at hand | 4 of 4 | 1 of 4 | With the supplier book it knew the account had changed. Without it, Claude advised a call but filled in the form with the new account |
| Purchase order from a chat of 4,351 messages | 7 of 7 | 6 of 7 | Without it, Claude warned about the disputed price and the unconfirmed date, but wrote both into the order |
| "What did we agree?" on 369 messages | 8 of 8 | 8 of 8 | Same answer. With the skill each term has its message number |
| Two new chats of 230 and 263 messages, with a voice note, a poll and people who may not decide | 24 of 24 | 24 of 24 | Same answers. With the skill each term has its message, tested by code |
| Payment run of six invoices | 8 of 8 | 8 of 8 | No real difference |
| Invoice from a lookalike address, old invoices in the folder | 5 of 5 | 5 of 5 | No real difference |

So a strong model already spots most problems when the evidence is in front of it. If you let it keep notes of its own, it may also remember an account, and I have not tested that here. These skills add what it cannot have: a memory of accounts you confirmed, quotes tested by code, and documents that leave disputed terms blank. Each case ran once per side, which is a small test. The cases, the scoring rules and the limits are in [evals](evals/README.md), so you can run them yourself.

## Limits

- It cannot tell who owns an account. Only a call can.
- It cannot read voice notes, photos or deleted messages.
- An export is a text file, and anyone can edit one. If a term matters, compare it with the chat on your phone.
- What a chat says and what a court accepts are different things. Ask a lawyer when it matters.
- The supplier book lives on one computer. In Claude on the web it does not last from one conversation to the next, so bring an old invoice.
- What you give Claude is handled under your own Claude plan's privacy terms. The scripts add no other service.

## Test your own AI

The papers I test with are open too. [trade-papers-test](https://github.com/hemalkanji-cloud/trade-papers-test) has 16 sets of made up trade papers with mistakes hidden in them, and the answers.

## Contributing

The most useful thing you can send is a chat export format that does not parse, or a lookalike domain that slips through, with every name and number changed. See [CONTRIBUTING.md](CONTRIBUTING.md). For a security problem, see [SECURITY.md](SECURITY.md).

Made by Hemal Kanji, who has worked in procurement and supply chain in Sub Saharan Africa for more than 20 years. [MIT licence](LICENSE).
