#!/usr/bin/env python3
"""Read a WhatsApp chat export and check claims made about it.

  chat.py read EXPORT [--match REGEX] [--context N] [--from N] [--to N]
  chat.py check EXPORT TERMS.json

EXPORT is the .txt file or the .zip that WhatsApp makes. Nothing leaves your
computer and nothing is unpacked to disk.
"""
import argparse
import io
import json
import re
import sys
import unicodedata
import zipfile
from datetime import datetime

# iPhone lines start with [date, time]. Android lines have " - " after the time.
HEAD = re.compile(
    r"^(\[)?(\d{1,4})([./-])(\d{1,2})\3(\d{1,4}),?\s+(?:às\s+|at\s+)?"
    r"(\d{1,2})[:.](\d{2})(?:[:.](\d{2}))?(?:\s*([ap])\.?\s?m\.?)?(?(1)\]\s*|\s+[-\u2013]\s)(.*)$", re.I)
INVISIBLE = dict.fromkeys(map(ord, "\u200e\u200f\u202a\u202b\u202c\u2066\u2067\u2068\u2069\ufeff"))
MEDIA = re.compile(
    r"<media omitted>|<m[ií]dia oculta>|<multimedia omitido>|<ficheiro n[aã]o revelado>|<attached: |<anexado: |<adjunto: "
    r"|\((?:file attached|arquivo anexado|ficheiro anexado|archivo adjunto)\)"
    r"|(?:^|\s)(?:image|video|audio|sticker|gif|document|contact card) omitted$"
    r"|(?:^|\s)(?:imagem|v[ií]deo|[aá]udio|figurinha|documento|imagen|sticker) (?:ocultad[ao]|omitid[ao])$"
    r"|^null$|^waiting for this message\b|^aguardando (?:esta )?mensagem\b", re.I)
CALL = re.compile(r"^(?:missed )?(?:group )?(?:voice|video) call\b|^chamada de (?:voz|v[ií]deo)\b|^llamada\b.*\bperdida\b"
                  r"|^(?:video)?llamada de voz\b", re.I)
DELETED = re.compile(
    r"^(?:this message was deleted|you deleted this message|(?:esta )?mensagem (?:foi )?(?:apagada|eliminada)|(?:apagou|eliminou) esta mensagem"
    r"|voc[eê] apagou esta mensagem|se elimin[oó] este mensaje|eliminaste este mensaje)\.?$", re.I)
EDITED = re.compile(r"\s*<(?:this message was edited|(?:esta )?mensagem (?:foi )?editada|se edit[oó] este mensaje\.?)>\s*$", re.I)
MAX_BYTES = 100_000_000


class InputError(Exception):
    pass


def load(path):
    try:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as archive:
                texts = [i for i in archive.infolist() if i.filename.lower().endswith(".txt")]
                chats = [i for i in texts if re.search(r"(_chat|whatsapp).*\.txt$", i.filename, re.I)] or texts
                if len(chats) != 1:
                    raise InputError(f"expected one chat .txt in the zip, found {len(chats)}")
                if chats[0].file_size > MAX_BYTES:
                    raise InputError("the chat is over 100 MB")
                raw = archive.read(chats[0])
        else:
            with open(path, "rb") as handle:
                raw = handle.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise InputError("the chat is over 100 MB")
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise InputError("the file is not UTF-8 text. Export the chat again and use the file as WhatsApp made it")


def split(text):
    """Return raw messages: (date parts, time parts, rest of the text)."""
    found = []
    for line in io.StringIO(text):
        line = line.rstrip("\r\n").translate(INVISIBLE).replace("\u202f", " ").replace("\u00a0", " ")
        match = HEAD.match(line)
        if match:
            _, a, _, b, c, hour, minute, second, half, rest = match.groups()
            found.append([(a, b, c), (int(hour), int(minute), int(second or 0), (half or "").lower()), rest])
        elif found:
            found[-1][2] += "\n" + line
    if not found:
        raise InputError("no WhatsApp messages found. Use Export chat in WhatsApp, not a copy and paste")
    return found


def stamp(date, time, order):
    a, b, c = (int(x) for x in date)
    if order == "ymd":
        year, month, day = a, b, c
    else:
        year = c + 2000 if c < 100 else c
        day, month = (a, b) if order == "dmy" else (b, a)
    hour, minute, second, half = time
    if half:
        hour = hour % 12 + (12 if half == "p" else 0)
    return datetime(year, month, day, hour, minute, second)


def date_order(found, forced=None):
    """Work out whether 04/03 is 4 March or 3 April. Return (order, how we know)."""
    if forced:
        return forced, "you chose it"
    if any(len(d[0]) == 4 for d, _, _ in found):
        return "ymd", "the year comes first"
    valid = []
    for order in ("dmy", "mdy"):
        try:
            stamps = [stamp(d, t, order) for d, t, _ in found]
        except ValueError:
            continue
        back = sum(1 for x, y in zip(stamps, stamps[1:]) if (x - y).days >= 1)
        days = {x.date() for x in stamps}
        valid.append((back, (max(days) - min(days)).days, order))
    if not valid:
        raise InputError("the dates fit neither day first nor month first. Say which with --dates")
    if len(valid) == 1:
        return valid[0][2], "a date in the chat only works this way"
    valid.sort()
    if valid[0][0] < valid[1][0]:
        return valid[0][2], "the messages only run in order this way"
    # 3/2, 3/3, 3/4 is three days in a row, or the 3rd of three months. Many dates in a row settle it.
    different = len({d for d, _, _ in found})
    if different >= 4 and valid[0][1] * 5 <= valid[1][1]:
        return valid[0][2], "very likely, the other way spreads the chat over many months. Confirm with the user"
    return None, "every date works both ways"


def parse(path, forced=None, warnings=None):
    found = split(load(path))
    order, reason = date_order(found, forced)
    messages, stamps = [], []
    for number, (date, time, rest) in enumerate(found, 1):
        sender, colon, body = rest.partition(": ")
        if not colon and rest.endswith(":"):
            sender, colon, body = rest[:-1], ":", ""
        if not colon or "\n" in sender:
            sender, body = None, rest
        edited = bool(EDITED.search(body))
        body = EDITED.sub("", body).strip()
        try:
            when = stamp(date, time, order or "dmy")
        except ValueError:
            raise InputError(f"message {number} has a date that does not fit {order}. Try another --dates value")
        stamps.append(when)
        shown = when.strftime("%Y-%m-%d %H:%M") if order else f"{'/'.join(date)} {when:%H:%M}"
        kind = ("call" if CALL.match(body) else "system" if sender is None else "deleted" if DELETED.match(body)
                else "media" if MEDIA.search(body) else "text")
        messages.append({"id": number, "when": shown, "from": sender, "text": body, "kind": kind, "edited": edited})
    if warnings is not None:
        warnings += out_of_order(messages, stamps)
    return messages, order, reason


def show(message):
    flags = "".join(f" [{f}]" for f in ([message["kind"]] if message["kind"] != "text" else [])
                    + (["edited"] if message["edited"] else []))
    body = message["text"].replace("\n", "\n      ")
    return f"#{message['id']} {message['when']} {message['from'] or 'WhatsApp'}{flags}: {body}"


def flat(text):
    return re.sub(r"\s+", " ", text.translate(INVISIBLE).replace("\u202f", " ").replace("\u00a0", " ")).strip()


def plain(text):
    """Drop accents, because people often type without them."""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def says(quote, text):
    """True when the quote is in the text and is not cut out of a longer word or number."""
    before = r"(?<!\w)(?<!\d[.,])" if quote[0].isalnum() else ""
    after = r"(?!\w)(?![.,]\d)" if quote[-1].isalnum() else ""
    return re.search(before + re.escape(quote) + after, text) is not None


def numbers(text):
    found = set()
    for item in re.findall(r"\d+(?:[.,]\d+)*", text):
        thousands = re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", item)
        item = re.sub("[.,]", "", item) if thousands else item.replace(",", ".")
        found.add(float(item) if item.count(".") < 2 else item)
    return found


def out_of_order(messages, stamps):
    """Messages dated before the one above them. Often text that was pasted into a message."""
    return [m for m, x, y in zip(messages[1:], stamps, stamps[1:]) if (x - y).total_seconds() > 120]


def compile_pattern(pattern):
    try:
        return re.compile(plain(pattern), re.I)
    except re.error as error:
        raise InputError(f"bad search pattern {pattern!r}: {error}")


def check(messages, claims):
    """Test every claim against the chat. Return (problems, blind spots, proof in full)."""
    by_id = {m["id"]: m for m in messages}
    problems, proof, first_used = [], [], None
    terms = claims.get("terms")
    if not terms:
        raise InputError("the terms file has no terms")
    for term in terms:
        name, status = term.get("term", "unnamed term"), term.get("status")
        if status not in ("agreed", "open", "disputed"):
            problems.append(f"{name}: status must be agreed, open or disputed, not {status!r}")
        evidence = term.get("evidence") or []
        if not evidence:
            problems.append(f"{name}: no message is cited")
        good = []
        for item in evidence:
            message = by_id.get(item.get("id"))
            quote = flat(str(item.get("quote", "")))
            if message is None:
                problems.append(f"{name}: message #{item.get('id')} does not exist")
            elif not quote or not says(quote, flat(message["text"])):
                problems.append(f"{name}: #{message['id']} does not say \"{quote}\"")
            elif item.get("from") != message["from"]:
                problems.append(f"{name}: #{message['id']} was written by {message['from']}, not {item.get('from')}")
            else:
                good.append((item.get("role"), message, quote))
        if good:
            first_used = min([first_used or 10**12] + [m["id"] for _, m, _ in good])
        if status != "agreed":
            continue
        offers = [m for role, m, _ in good if role == "offer"]
        accepts = [m for role, m, _ in good if role == "accept"]
        pairs = [(o, a) for o in offers for a in accepts if o["from"] != a["from"] and o["id"] < a["id"]]
        if not pairs:
            problems.append(f"{name}: marked agreed, but the evidence has no offer from one person "
                            "followed by an accept from another")
            continue
        unproven = numbers(str(term.get("value", ""))) - {n for _, _, q in good for n in numbers(q)}
        if unproven and not term.get("explain"):
            problems.append(f"{name}: the value has {', '.join(f'{n:g}' if isinstance(n, float) else n for n in sorted(unproven, key=str))}"
                            ", which is in no quote. Cite the message, or say in explain how you got it")
        watch = term.get("watch")
        if not watch:
            problems.append(f"{name}: no watch words, so later changes were not searched for")
            continue
        pattern = compile_pattern("|".join(f"(?:{w})" for w in watch))
        cited = {m["id"] for _, m, _ in good} | set(term.get("reviewed", []))
        # Start at the offer, not at the accept: a counter offer in between changes what was accepted.
        start = max(o["id"] for o, _ in pairs)
        for message in messages:
            if message["id"] > start and message["id"] not in cited and pattern.search(plain(message["text"])):
                problems.append(f"{name}: this message came after the offer and may change it. {show(message)}")
        for role, message in sorted({(r, m["id"]) for r, m, _ in good if r in ("offer", "accept")}, key=lambda x: x[1]):
            proof.append(f"{name}, {role}: {show(by_id[message])}")
    blind = [m for m in messages if m["kind"] in ("media", "deleted", "call") and first_used and m["id"] >= first_used]
    return problems, blind, proof


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    read = sub.add_parser("read", help="print numbered messages")
    read.add_argument("--match", help="only messages matching this pattern")
    read.add_argument("--context", type=int, default=0, help="messages to show either side of a match")
    read.add_argument("--from", dest="start", type=int, default=1)
    read.add_argument("--to", dest="end", type=int)
    test = sub.add_parser("check", help="test a terms file against the chat")
    for command in (read, test):
        command.add_argument("export")
        command.add_argument("--dates", choices=["dmy", "mdy", "ymd"], help="use this date order")
    test.add_argument("terms")
    args = parser.parse_args()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    try:
        jumps = []
        messages, order, reason = parse(args.export, args.dates, jumps)
        if args.command == "read":
            people = sorted({m["from"] for m in messages if m["from"]})
            count = {k: sum(m["kind"] == k for m in messages) for k in ("media", "call", "deleted")}
            print(f"{len(messages)} messages, {messages[0]['when']} to {messages[-1]['when']}")
            print(f"People: {', '.join(people)}")
            print(f"Date order: {order or 'UNKNOWN, ask the user'} ({reason})")
            print(f"Cannot be read from the text: {count['media']} media, {count['call']} calls, {count['deleted']} deleted")
            if jumps:
                print("Dated before the message above, so maybe pasted text and not a real message: "
                      + ", ".join(f"#{m['id']}" for m in jumps))
            print()
            wanted = set(range(args.start, (args.end or len(messages)) + 1))
            if args.match:
                pattern = compile_pattern(args.match)
                hits = [m["id"] for m in messages if m["id"] in wanted and pattern.search(plain(m["text"]))]
                wanted = {n for h in hits for n in range(h - args.context, h + args.context + 1)}
            for message in messages:
                if message["id"] in wanted:
                    print(show(message))
            return 0
        with open(args.terms, encoding="utf-8") as handle:
            problems, blind, proof = check(messages, json.load(handle))
    except BrokenPipeError:
        sys.stderr.close()
        return 0
    except (InputError, OSError, json.JSONDecodeError) as error:
        print(f"Cannot read this: {error}", file=sys.stderr)
        return 2
    if blind:
        print("Not readable, and sent after talks on these terms began:")
        print("\n".join("  " + show(m) for m in blind))
    suspect = {m["id"] for m in jumps} & {int(n) for line in proof for n in re.findall(r": #(\d+) ", line)}
    if suspect:
        print("Dated before the message above, so maybe pasted text and not real proof: "
              + ", ".join(f"#{n}" for n in sorted(suspect)))
    if order is None:
        print("Date order is unknown. Ask the user before giving any date.")
    if problems:
        print(f"{len(problems)} to fix or review:")
        print("\n".join("  " + p for p in problems))
        return 1
    print("Every quote is in the chat, every agreed term has an offer and an accept, and every later message that matches "
          "the watch words was cited or reviewed.")
    if proof:
        print("Read the proof once more in full. A quote can leave out a \"not\" or an \"if\":")
        print("\n".join("  " + p for p in proof))
    return 0


if __name__ == "__main__":
    sys.exit(main())
