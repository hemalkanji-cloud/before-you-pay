import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "skills/agreed-terms/scripts"))
import chat  # noqa: E402


def parse(text, dates=None):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "chat.txt"
        path.write_text(text, encoding="utf-8")
        return chat.parse(path, dates)


DEAL = """14/03/2026, 09:00 - Ana: Can you do 500 bags at 12 USD?
14/03/2026, 09:05 - Rui: Yes, 12 USD is fine
14/03/2026, 09:06 - Rui: <Media omitted>
15/03/2026, 10:00 - Rui: Sorry, price is now 13 USD
"""


def terms(**extra):
    base = {"term": "price", "status": "agreed", "watch": ["USD"], "evidence": [
        {"id": 1, "role": "offer", "from": "Ana", "quote": "500 bags at 12 USD"},
        {"id": 2, "role": "accept", "from": "Rui", "quote": "12 USD is fine"}]}
    return {"terms": [{**base, **extra}]}


class Formats(unittest.TestCase):
    def one(self, line, sender="Ana", text="ola"):
        messages, _, _ = parse(line + "\n")
        self.assertEqual((messages[0]["from"], messages[0]["text"]), (sender, text))
        return messages[0]["when"]

    def test_phones_and_regions(self):
        self.assertEqual(self.one("14/03/2026, 14:05 - Ana: ola"), "2026-03-14 14:05")
        self.assertEqual(self.one("14/03/2026 14:05 - Ana: ola"), "2026-03-14 14:05")
        self.assertEqual(self.one("3/14/26, 2:05\u202fPM - Ana: ola"), "2026-03-14 14:05")
        self.assertEqual(self.one("[14/03/2026, 14:05:33] Ana: ola"), "2026-03-14 14:05")
        self.assertEqual(self.one("\u200e[14/03/26, 2:05:33 p.m.] Ana: ola"), "2026-03-14 14:05")
        self.assertEqual(self.one("14.03.26, 14:05 - Ana: ola"), "2026-03-14 14:05")
        self.assertEqual(self.one("2026-03-14, 14:05 - Ana: ola"), "2026-03-14 14:05")
        self.assertEqual(self.one("3/14/26, 12:05 AM - Ana: ola"), "2026-03-14 00:05")

    def test_long_message_and_colon_in_text(self):
        messages, _, _ = parse("14/03/2026, 09:00 - Ana: list:\n1 rice\n2 oil: 5L\n14/03/2026, 09:01 - Rui: ok\n")
        self.assertEqual(messages[0]["text"], "list:\n1 rice\n2 oil: 5L")
        self.assertEqual(len(messages), 2)

    def test_kinds(self):
        lines = ["Ana: <Media omitted>", "Ana: <Mídia oculta>", "Ana: audio omitted", "Ana: IMG-1.jpg (file attached)",
                 "Ana: This message was deleted", "Ana: Mensagem apagada", "Ana changed the group name",
                 "Ana: ok <This message was edited>"]
        messages, _, _ = parse("".join(f"14/03/2026, 09:00 - {x}\n" for x in lines))
        self.assertEqual([m["kind"] for m in messages], ["media"] * 4 + ["deleted"] * 2 + ["system", "text"])
        self.assertTrue(messages[-1]["edited"])
        self.assertEqual(messages[-1]["text"], "ok")

    def test_marks_found_with_made_up_exports_of_new_phones(self):
        messages, _, _ = parse("""10/19/26, 8:42\u202fAM - Missed group voice call
10/19/26, 8:43\u202fAM - Rui: null
10/19/26, 8:44\u202fAM - Rui: Waiting for this message. This may take a while.
10/19/26, 8:45\u202fAM - Rui: \u200eEsta mensagem foi eliminada.
10/19/26, 8:46\u202fAM - Rui: the voice call was null and void
""")
        self.assertEqual([m["kind"] for m in messages], ["call", "media", "media", "deleted", "text"])

    def test_dates_inside_a_message_do_not_start_a_new_one(self):
        messages, _, _ = parse("14/03/2026, 09:00 - Rui: plan\n15/04/2026 10:00 Truck 1: 200 bags\n2026-04-16 10:00 Truck 2: 9\n")
        self.assertEqual(len(messages), 1)

    def test_pasted_message_is_pointed_out(self):
        jumps = []
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "chat.txt"
            path.write_text("14/03/2026, 12:00 - Rui: see\n14/03/2026, 09:01 - Ana: ok deal\n", encoding="utf-8")
            chat.parse(path, warnings=jumps)
        self.assertEqual([m["id"] for m in jumps], [2])

    def test_iphone_files_and_calls(self):
        lines = ["offer.pdf • 2 pages document omitted", "Missed voice call", "Chamada de voz perdida"]
        messages, _, _ = parse("".join(f"[14/03/2026, 09:00:00] Ana: {x}\n" for x in lines))
        self.assertEqual([m["kind"] for m in messages], ["media", "call", "call"])

    def test_zip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "chat.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("_chat.txt", DEAL)
                archive.writestr("notes.txt", "a shared file")
            self.assertEqual(len(chat.parse(path)[0]), 4)

    def test_not_a_chat(self):
        with self.assertRaises(chat.InputError):
            parse("hello\n")


class Dates(unittest.TestCase):
    def order(self, *dates):
        return parse("".join(f"{d}, 09:00 - Ana: x\n" for d in dates))[1]

    def test_order(self):
        self.assertEqual(self.order("04/03/2026", "14/03/2026"), "dmy")
        self.assertEqual(self.order("3/4/2026", "3/14/2026"), "mdy")
        self.assertEqual(self.order("01/03/2026", "02/03/2026", "01/04/2026"), "dmy")
        self.assertIsNone(self.order("04/03/2026", "05/04/2026"))

    def test_a_run_of_days_beats_one_day_a_month(self):
        self.assertEqual(self.order(*[f"3/{d}/2026" for d in range(2, 8)]), "mdy")
        self.assertEqual(self.order(*[f"{d}/3/2026" for d in range(2, 8)]), "dmy")

    def test_unknown_order_prints_the_raw_date(self):
        messages, order, _ = parse("04/03/2026, 09:00 - Ana: x\n")
        self.assertIsNone(order)
        self.assertEqual(messages[0]["when"], "04/03/2026 09:00")
        self.assertEqual(parse("04/03/2026, 09:00 - Ana: x\n", "mdy")[0][0]["when"], "2026-04-03 09:00")


class Check(unittest.TestCase):
    def setUp(self):
        self.messages = parse(DEAL)[0]

    def problems(self, **extra):
        return chat.check(self.messages, terms(**extra))[0]

    def test_later_change_is_caught_until_it_is_dealt_with(self):
        self.assertIn("price is now 13 USD", self.problems()[0])
        self.assertEqual(self.problems(reviewed=[4]), [])

    def test_blind_spots(self):
        self.assertEqual([m["id"] for m in chat.check(self.messages, terms())[1]], [3])

    def test_invented_quote_wrong_person_wrong_message(self):
        for change, expected in (({"quote": "12 EUR"}, "does not say"), ({"from": "Rui"}, "was written by"),
                                 ({"id": 99}, "does not exist"), ({"quote": ""}, "does not say")):
            evidence = terms()["terms"][0]["evidence"]
            evidence[0].update(change)
            self.assertTrue(any(expected in p for p in self.problems(evidence=evidence)), expected)

    def test_one_person_cannot_agree_alone(self):
        evidence = [{"id": 2, "role": "offer", "from": "Rui", "quote": "12 USD"},
                    {"id": 4, "role": "accept", "from": "Rui", "quote": "13 USD"}]
        self.assertIn("accept from another", self.problems(evidence=evidence)[0])

    def deal(self, text, value, offer, accept, watch, **extra):
        messages = parse("".join(f"14/03/2026, 09:{i:02d} - {line}\n" for i, line in enumerate(text)))[0]
        evidence = [{"id": i, "role": role, "from": messages[i - 1]["from"], "quote": quote}
                    for role, (i, quote) in (("offer", offer), ("accept", accept))]
        return chat.check(messages, {"terms": [{"term": "price", "value": value, "status": "agreed", "watch": watch,
                                                "evidence": evidence, **extra}]})

    def test_counter_offer_before_the_accept_is_listed(self):
        text = ["Rui: 14 USD each", "Ana: too much, 12 USD?", "Rui: 13 USD, last price", "Ana: ok deal"]
        self.assertEqual(len(self.deal(text, "14 USD", (1, "14 USD each"), (4, "ok deal"), ["usd"])[0]), 2)
        self.assertEqual(self.deal(text, "13 USD", (3, "13 USD"), (4, "ok deal"), ["usd"])[0], [])

    def test_new_price_in_a_caption_and_without_accents(self):
        for late in ("Rui: PRO.pdf (file attached)\nnovo preço 14", "Rui: novo preco vai ser 14"):
            problems = self.deal(["Rui: 12 USD", "Ana: ok", late], "12 USD", (1, "12 USD"), (2, "ok"), ["preço"])[0]
            self.assertEqual(len(problems), 1, late)

    def test_quote_cannot_be_cut_out_of_a_word_or_number(self):
        text = ["Rui: 500 pumps, 131 EUR or 13.50 USD", "Ana: disagreed"]
        for offer, accept in (("31 EUR", "disagreed"), ("50 USD", "disagreed"), ("131 EUR", "agreed")):
            self.assertIn("does not say", self.deal(text, "", (1, offer), (2, accept), ["eur"])[0][0])

    def test_value_must_be_in_a_quote_or_explained(self):
        text = ["Ana: make it 32 instead", "Rui: ok"]
        args = (text, "32,000 bags", (1, "make it 32 instead"), (2, "ok"), ["bags"])
        self.assertIn("in no quote", self.deal(*args)[0][0])
        self.assertEqual(self.deal(*args, explain="32 means 32 thousand")[0], [])

    def test_full_proof_is_returned(self):
        proof = self.deal(["Rui: 12 USD if you pay today", "Ana: ok"], "12 USD", (1, "12 USD"), (2, "ok"), ["usd"])[2]
        self.assertIn("if you pay today", proof[0])

    def test_watch_words_are_required(self):
        self.assertIn("no watch words", self.problems(watch=[])[0])

    def test_example_passes(self):
        import json
        messages = chat.parse(ROOT / "examples/chat.txt")[0]
        claims = json.loads((ROOT / "examples/terms.json").read_text(encoding="utf-8"))
        self.assertEqual(chat.check(messages, claims)[0], [])


if __name__ == "__main__":
    unittest.main()
