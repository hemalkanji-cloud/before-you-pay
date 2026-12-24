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

    def test_watch_words_are_required(self):
        self.assertIn("no watch words", self.problems(watch=[])[0])

    def test_example_passes(self):
        import json
        messages = chat.parse(ROOT / "examples/chat.txt")[0]
        claims = json.loads((ROOT / "examples/terms.json").read_text(encoding="utf-8"))
        self.assertEqual(chat.check(messages, claims)[0], [])


if __name__ == "__main__":
    unittest.main()
