#!/usr/bin/env python3
"""Compare new payment details with the ones you already trust.

  payee.py check FILE                  compare new details with the supplier book
  payee.py remember FILE --how "..."   save details that a person has confirmed
  payee.py list                        show the supplier book
  payee.py forget "SUPPLIER"           remove a supplier from the book

FILE is JSON (see ../reference.md). The book is a file on this computer. It
holds a scrambled fingerprint and the last 4 characters of each account, never
the full number. Nothing is sent anywhere, and no payment is ever called safe.
"""
import argparse
import hashlib
import json
import os
import re
import secrets
import sys
import tempfile
import unicodedata
from datetime import date
from pathlib import Path

BOOK = Path.home() / ".before-you-pay" / "suppliers.json"

# Total IBAN length by country, from the SWIFT IBAN registry.
IBAN_LENGTH = {
    "AD": 24, "AE": 23, "AL": 28, "AT": 20, "AZ": 28, "BA": 20, "BE": 16, "BG": 22, "BH": 22, "BI": 27, "BR": 29,
    "BY": 28, "CH": 21, "CR": 22, "CY": 28, "CZ": 24, "DE": 22, "DJ": 27, "DK": 18, "DO": 28, "EE": 20, "EG": 29,
    "ES": 24, "FI": 18, "FK": 18, "FO": 18, "FR": 27, "GB": 22, "GE": 22, "GI": 23, "GL": 18, "GR": 27, "GT": 28,
    "HN": 28, "HR": 21, "HU": 28, "IE": 22, "IL": 23, "IQ": 23, "IS": 26, "IT": 27, "JO": 30, "KW": 30, "KZ": 20,
    "LB": 28, "LC": 32, "LI": 21, "LT": 20, "LU": 20, "LV": 21, "LY": 25, "MC": 27, "MD": 24, "ME": 22, "MK": 19,
    "MN": 20, "MR": 27, "MT": 31, "MU": 30, "NI": 28, "NL": 18, "NO": 15, "OM": 23, "PK": 24, "PL": 28, "PS": 29,
    "PT": 25, "QA": 29, "RO": 24, "RS": 22, "RU": 33, "SA": 24, "SC": 31, "SD": 18, "SE": 24, "SI": 19, "SK": 24,
    "SM": 27, "SO": 23, "ST": 25, "SV": 28, "TL": 23, "TN": 24, "TR": 26, "UA": 29, "VA": 22, "VG": 24, "XK": 20,
    "YE": 30,
}
# Used by banks in these countries but not in the registry.
IBAN_UNREGISTERED = {"AO": 25, "CV": 25, "MZ": 25}
# In these countries the domestic number (NIB) carries its own check digits.
NIB_COUNTRIES = {"PT", "MZ", "AO", "CV", "ST"}
# Territories whose banks use the IBAN prefix of a larger country.
SAME_SYSTEM = {**dict.fromkeys(["GG", "JE", "IM"], "GB"), "AX": "FI",
               **dict.fromkeys(["GF", "GP", "MQ", "RE", "PF", "TF", "YT", "NC", "BL", "MF", "PM", "WF"], "FR")}
FREE_MAIL = {"gmail", "googlemail", "outlook", "hotmail", "live", "yahoo", "icloud", "aol", "proton", "protonmail",
             "gmx", "mail", "yandex", "qq", "163", "126", "sapo", "zoho"}
LOOKS_LIKE = [("rn", "m"), ("vv", "w"), ("cl", "d"), ("0", "o"), ("1", "l"), ("i", "l"), ("5", "s"), ("3", "e")]
# Letters from other alphabets that look the same as Latin ones.
FOREIGN = str.maketrans("абвеікмнорстухѕјԁɡıοανρτκ", "abbeikmhopctyxsjdgioavptk")
WORDS_IGNORED = {"ltd", "limited", "lda", "sa", "sarl", "gmbh", "inc", "llc", "co", "company", "corp", "bv", "ag",
                 "plc", "srl", "spa", "ltda", "pty", "the", "and", "e", "de"}


class InputError(Exception):
    pass


def compact(value):
    return re.sub(r"[\s.\-/]", "", str(value or "")).upper()


def mask(account):
    return f"ending {account[-4:]}" if len(account) > 4 else "too short to show"


def system(country):
    return SAME_SYSTEM.get(country, country)


def local_part(number):
    """The account without the IBAN wrapping, so both ways of writing it match."""
    return number[4:] if re.match(r"^[A-Z]{2}\d{2}", number) and len(number) >= 15 else number


def fingerprint(number, salt):
    return hashlib.pbkdf2_hmac("sha256", local_part(number).encode(), bytes.fromhex(salt), 200_000).hex()


def same_account(number, item):
    if not number:
        return False
    if "fingerprint" in item:
        return secrets.compare_digest(fingerprint(number, item["salt"]), item["fingerprint"])
    return local_part(number) == local_part(compact(item.get("account")))


def mod97(text):
    return int("".join(str(int(c, 36)) for c in text)) % 97


def check_account(details):
    """Return (compact number, country in the number, faults, notes)."""
    number, country = compact(details.get("account")), str(details.get("bank_country") or "").upper()
    faults, notes, inside = [], [], None
    if not number:
        return "", None, ["no account number was given"], notes
    if not re.fullmatch(r"[A-Z0-9]+", number):
        return number, None, ["the account number holds characters that no account number uses"], notes
    if re.match(r"^[A-Z]{2}\d{2}", number):
        inside = number[:2]
        length = IBAN_LENGTH.get(inside) or IBAN_UNREGISTERED.get(inside)
        if length is None:
            notes.append(f"it looks like an IBAN but {inside} is not in the IBAN registry, so its length was not checked")
        elif len(number) != length:
            faults.append(f"an IBAN from {inside} has {length} characters, this one has {len(number)}")
        if mod97(number[4:] + number[:4]) != 1:
            faults.append("the IBAN check digits are wrong, so a character is mistyped or the number is invented")
        if country and system(inside) != system(country):
            faults.append(f"the IBAN is from {inside} but the bank is said to be in {country}")
    elif country in NIB_COUNTRIES and number.isdigit() and len(number) == 21:
        if int(number) % 97 != 1:
            faults.append("the NIB check digits are wrong, so a digit is mistyped or the number is invented")
    elif country == "US" and details.get("routing"):
        notes.append("US account numbers have no check digits, only the routing number was checked")
    else:
        notes.append("this kind of account number has no check that can be done offline")
    routing = compact(details.get("routing"))
    if routing and country == "US":
        weights = (3, 7, 1) * 3
        if not re.fullmatch(r"\d{9}", routing) or sum(int(d) * w for d, w in zip(routing, weights)) % 10:
            faults.append("the US routing number fails its own check")
    bic = compact(details.get("bic"))
    if bic:
        if not re.fullmatch(r"[A-Z0-9]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?", bic):
            faults.append("the SWIFT code does not have the right shape (8 or 11 characters)")
        elif (inside or country) and system(bic[4:6]) != system(inside or country):
            faults.append(f"the SWIFT code belongs to {bic[4:6]} but the account is in {inside or country}")
    return number, inside or country or None, faults, notes


def domain_of(email):
    text = str(email or "").strip().strip("<>").lower()
    if "@" in text:
        text = text.rsplit("@", 1)[1]
    text = text.strip(". ")
    try:
        text = ".".join(p.encode().decode("idna") if p.startswith("xn--") else p for p in text.split("."))
    except UnicodeError:
        pass
    return text


def brand(domain):
    """The part someone registers, without the ending: acme.co.mz gives acme."""
    parts = domain.split(".")
    if len(parts) >= 3 and len(parts[-1]) == 2 and parts[-2] in {"co", "com", "org", "net", "gov", "ac", "edu"}:
        return parts[-3], ".".join(parts[-3:])
    return (parts[-2] if len(parts) >= 2 else domain), ".".join(parts[-2:])


def skeleton(text):
    text = unicodedata.normalize("NFKD", text.translate(FOREIGN))
    text = "".join(c for c in text if not unicodedata.combining(c)).replace("-", "")
    for fake, real in LOOKS_LIKE:
        text = text.replace(fake, real)
    return text


def distance(a, b):
    """Edits between two words. Swapping two neighbours counts as one."""
    rows = [list(range(len(b) + 1))]
    for i, x in enumerate(a, 1):
        row = [i]
        for j, y in enumerate(b, 1):
            best = min(rows[-1][j] + 1, row[-1] + 1, rows[-1][j - 1] + (x != y))
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                best = min(best, rows[-2][j - 2] + 1)
            row.append(best)
        rows.append(row)
    return rows[-1][-1]


def compare_domain(new, known):
    """Return None when the domain is on file, or (is lookalike, words)."""
    known = {brand(k)[1]: brand(k)[0] for k in known if k}
    name, registered = brand(new)
    if registered in known:
        return None
    for real, real_name in known.items():
        if new.startswith(real + ".") or f".{real}." in f".{new}.":
            return True, f"{new} only contains {real}. The real owner of that address is {registered}"
        if name == real_name:
            return True, f"{registered} has the same name as {real} but a different ending"
        if skeleton(name) == skeleton(real_name):
            return True, f"{registered} is written to look like {real}"
        if len(real_name) >= 4 and distance(name, real_name) <= (1 if len(real_name) < 8 else 2):
            return True, f"{registered} is almost the same as {real}"
        fake, true = skeleton(name), skeleton(real_name)
        if len(real_name) >= 4 and (fake.startswith(true) or fake.endswith(true)):
            return True, f"{registered} is {real} with something added"
    if name in FREE_MAIL:
        return False, f"{registered} is a free mail service, not the company's own domain"
    return False, f"{registered} is not a domain on file"


def words(name):
    plain = "".join(c for c in unicodedata.normalize("NFKD", str(name or "")) if not unicodedata.combining(c))
    return {w for w in re.findall(r"\w+", re.sub(r"[.'’]", "", plain).lower()) if w not in WORDS_IGNORED}


def find(book, new):
    """Find the supplier in the book by name or by the sender's real domain."""
    for entry in book.get("suppliers", []):
        if words(new.get("name")) and words(new.get("name")) == words(entry["name"]):
            return entry
    for entry in book.get("suppliers", []):
        mine = {brand(domain_of(e))[1] for e in entry.get("emails", []) if brand(domain_of(e))[0] not in FREE_MAIL}
        if brand(domain_of(new.get("sender")))[1] in mine:
            return entry
    return None


def imitates(book, new):
    """Return the supplier whose domain this sender copies, or None."""
    for entry in book.get("suppliers", []):
        real = {d for d in map(domain_of, entry.get("emails", [])) if brand(d)[0] not in FREE_MAIL}
        result = compare_domain(domain_of(new["sender"]), real) if new.get("sender") and real else None
        if result and result[0]:
            return entry
    return None


def review(data, book=None):
    known, new = dict(data.get("known") or {}), data.get("new")
    if not isinstance(new, dict):
        raise InputError("the file has no new payment details")
    red, changed, notes = [], [], []
    number, country, faults, account_notes = check_account(new)
    red += faults
    notes += account_notes

    entry = find(book, new) or imitates(book, new) if book else None
    if entry:
        known["accounts"] = list(known.get("accounts") or []) + entry["accounts"]
        known["emails"] = list(known.get("emails") or []) + entry.get("emails", [])
        known.setdefault("name", entry["name"])
        known.setdefault("country", entry.get("country"))
        latest = entry["accounts"][-1]
        notes.append(f"compared with {entry['name']} in your supplier book, account ending {latest['ending']}, "
                     f"saved {latest['saved']} ({latest['how']})")
    elif book and book.get("suppliers"):
        notes.append("this supplier is not in your supplier book")

    accounts = known.get("accounts") or []
    old_countries = {check_account(i)[1] if "account" in i else i.get("bank_country") for i in accounts} - {None}
    same = any(same_account(number, item) for item in accounts)
    if not accounts:
        changed.append("there is no earlier account on file to compare with")
    elif not same:
        old = ", ".join(sorted({f"ending {i['ending']}" if "ending" in i else mask(compact(i.get("account"))) for i in accounts}))
        changed.append(f"the account {mask(number)} is not the one on file ({old})")
        if country and old_countries and country not in old_countries:
            red.append(f"the bank country moved from {'/'.join(sorted(old_countries))} to {country}")
    home = str(known.get("country") or "").upper()
    if country and home and country != home and not same:
        changed.append(f"the supplier is in {home} but the bank is in {country}. It can be normal, so ask why")

    names = [known.get("name")] + [a.get("name") for a in accounts]
    names = [n for n in names if n]
    if new.get("name") and names:
        if not any(words(new["name"]) == words(n) for n in names):
            red.append(f"the money would go to \"{new['name']}\", but the name on file is \"{names[0]}\"")
    else:
        notes.append("the account holder's name could not be compared")

    domains = {domain_of(e) for e in known.get("emails") or []}
    for label in ("sender", "reply_to"):
        if not new.get(label):
            continue
        what = "sender" if label == "sender" else "reply address"
        if not domains:
            changed.append(f"there is no earlier email address on file to compare the {what} with")
            continue
        addresses = {str(e).strip().lower() for e in known["emails"]}
        if str(new[label]).strip().lower() in addresses:
            continue
        domain = domain_of(new[label])
        result = compare_domain(domain, {d for d in domains if brand(d)[0] not in FREE_MAIL})
        if domain in domains and brand(domain)[0] in FREE_MAIL:
            result = False, "it is a different address at a free mail service"
        if result is None:
            continue
        (red if result[0] or label == "reply_to" else changed).append(f"{what}: {result[1]}")
    if not new.get("sender"):
        notes.append("no sender address was given, so the domain was not checked")
    else:
        notes.append("a matching sender does not prove much. A real mailbox can be broken into")

    if red:
        verdict = "STOP"
        action = "Do not pay. Call the supplier on a number you already used before this message arrived."
    elif changed:
        verdict = "CALL FIRST"
        action = "Do not pay yet. Call the supplier on a number you already used before this message arrived."
    else:
        verdict = "SAME AS ON FILE"
        action = "Nothing changed from your records. This does not prove the invoice itself is right."
    return {"verdict": verdict, "action": action, "red_flags": red, "changes": changed, "notes": notes,
            "account": mask(number)}


def show(result):
    lines = [f"{result['verdict']} (account {result['account']})", result["action"]]
    for title, key in (("Red flags", "red_flags"), ("Changed or new", "changes"), ("Limits of this check", "notes")):
        if result[key]:
            lines += ["", title + ":"] + [f"- {line}" for line in result[key]]
    return "\n".join(lines)


def load_book(path):
    if not path.exists():
        return {"suppliers": []}
    book = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(book.get("suppliers"), list):
        raise InputError(f"{path} is not a supplier book")
    return book


def save_book(book, path):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Write beside the old file first, so a crash cannot leave half a book.
    handle, temporary = tempfile.mkstemp(dir=path.parent)
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        json.dump(book, out, indent=2, ensure_ascii=False)
    os.replace(temporary, path)


def remember(new, how, book):
    """Add confirmed details to the book. Return the entry."""
    if not words(new.get("name")):
        raise InputError("the supplier's name is needed to save it")
    if len(how.split()) < 2:
        raise InputError("say how the account was confirmed, for example: called Ana on the number in the 2024 contract")
    number, country, faults, _ = check_account(new)
    if faults:
        raise InputError("not saved, because " + "; ".join(faults))
    entry = find(book, new)
    if entry is None:
        entry = {"name": new["name"], "country": None, "emails": [], "accounts": []}
        book["suppliers"].append(entry)
    entry["country"] = str(new.get("country") or entry["country"] or country or "").upper() or None
    if new.get("sender") and new["sender"] not in entry["emails"]:
        entry["emails"].append(new["sender"])
    entry["accounts"] = [a for a in entry["accounts"] if not same_account(number, a)]
    salt = secrets.token_hex(16)
    entry["accounts"].append({"salt": salt, "fingerprint": fingerprint(number, salt), "ending": number[-4:],
                              "bank_country": country, "name": new["name"], "saved": date.today().isoformat(), "how": how})
    return entry


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--book", type=Path, default=BOOK, help=f"supplier book (default {BOOK})")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check")
    check.add_argument("file")
    check.add_argument("--json", action="store_true")
    save = sub.add_parser("remember")
    save.add_argument("file")
    save.add_argument("--how", required=True, help="how a person confirmed this account")
    sub.add_parser("list")
    drop = sub.add_parser("forget")
    drop.add_argument("supplier")
    args = parser.parse_args()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    try:
        book = load_book(args.book)
        if args.command == "list":
            for entry in book["suppliers"]:
                for account in entry["accounts"]:
                    print(f"{entry['name']}: ending {account['ending']}, {account['bank_country'] or 'country unknown'}, "
                          f"saved {account['saved']} ({account['how']})")
            if not book["suppliers"]:
                print("The supplier book is empty.")
            return 0
        if args.command == "forget":
            left = [e for e in book["suppliers"] if words(e["name"]) != words(args.supplier)]
            if len(left) == len(book["suppliers"]):
                raise InputError(f"{args.supplier} is not in the book")
            save_book({**book, "suppliers": left}, args.book)
            print(f"Removed {args.supplier}.")
            return 0
        data = json.loads(Path(args.file).read_text(encoding="utf-8"))
        cases = data if isinstance(data, list) else [data]
        if not cases:
            raise InputError("the file is empty")
        if args.command == "remember":
            for case in cases:
                entry = remember(case["new"], args.how, book)
                print(f"Saved {entry['name']}, account ending {entry['accounts'][-1]['ending']}.")
            save_book(book, args.book)
            return 0
        results = [review(case, book) for case in cases]
    except (InputError, OSError, ValueError, AttributeError, KeyError, TypeError) as error:
        print(f"Cannot do this: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(results if isinstance(data, list) else results[0], indent=2, ensure_ascii=False))
        return 0
    for number, (case, result) in enumerate(zip(cases, results), 1):
        if len(cases) > 1:
            print(f"{chr(10) if number > 1 else ''}== {number}. {case['new'].get('ref') or case['new'].get('name') or 'payment'}")
        print(show(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
