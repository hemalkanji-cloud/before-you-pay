import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "skills/check-payee/scripts"))
import payee  # noqa: E402

# Published sample numbers, not real accounts.
GB, DE, PT = "GB29 NWBK 6016 1331 9268 19", "DE89370400440532013000", "PT50000201231234567890154"
MZ = "MZ59000301080016367102371"


def case(new=None, **known):
    old = {"name": "Acme Tools GmbH", "country": "DE", "emails": ["ana@acmetools.example"], "accounts": [{"account": DE}]}
    fresh = {"name": "ACME Tools", "account": DE, "sender": "ana@acmetools.example"}
    return payee.review({"known": {**old, **known}, "new": {**fresh, **(new or {})}})


class Numbers(unittest.TestCase):
    def faults(self, **details):
        return payee.check_account(details)[2]

    def test_good_numbers(self):
        for details in ({"account": GB}, {"account": DE}, {"account": PT}, {"account": MZ},
                        {"account": PT[4:], "bank_country": "PT"}, {"account": MZ[4:], "bank_country": "MZ"},
                        {"account": GB, "bic": "NWBKGB2L"}, {"account": GB, "bic": "NWBKJE2L"},
                        {"account": "123456789", "routing": "021000021", "bank_country": "US"}):
            self.assertEqual(self.faults(**details), [], details)

    def test_every_single_digit_typo_is_caught(self):
        for i in range(4, len(DE)):
            wrong = DE[:i] + str((int(DE[i]) + 1) % 10) + DE[i + 1:]
            self.assertTrue(self.faults(account=wrong), wrong)

    def test_faults(self):
        for details, expected in (({"account": DE[:-1]}, "characters"), ({"account": PT[4:-1] + "5", "bank_country": "PT"}, "NIB"),
                                  ({"account": GB, "bank_country": "DE"}, "said to be in"),
                                  ({"account": GB, "bic": "DEUTDEFF"}, "SWIFT code belongs"), ({"account": GB, "bic": "ABC"}, "shape"),
                                  ({"account": "1", "routing": "021000022", "bank_country": "US"}, "routing"), ({}, "no account")):
            self.assertTrue(any(expected in f for f in self.faults(**details)), expected)


class Domains(unittest.TestCase):
    def test_lookalikes(self):
        for real, fake in (("acmetools.example", "acrnetools.example"), ("acmetools.example", "acmetool.example"), ("acmetools.example", "acmetools.test"),
                           ("acmetools.example", "acme-tools.example"), ("acmetools.example", "acmetools-billing.example"),
                           ("acmetools.example", "acmetools.example.pay-now.test"), ("acmetools.example", "acmetoosl.example"),
                           ("acmetools.example", "аcmetools.example"), ("exemplo-solar-zz.co.mz", "exemplo-s0lar-zz.co.mz"), ("exemplo-solar-zz.co.mz", "exemplo-solar-zz.example")):
            result = payee.compare_domain(fake, {real})
            self.assertIn(result and result[0], ("fake", "longer"), fake)

    def test_punycode_is_decoded(self):
        fake = "аcmetools".encode("idna").decode() + ".example"
        self.assertEqual(payee.compare_domain(payee.domain_of("x@" + fake), {"acmetools.example"})[0], "fake")

    def test_real_and_unrelated(self):
        self.assertIsNone(payee.compare_domain("mail.acmetools.example", {"acmetools.example"}))
        self.assertEqual(payee.compare_domain("bluewhale.example", {"acmetools.example"})[0], "other")


class Verdicts(unittest.TestCase):
    def test_nothing_changed(self):
        self.assertEqual(case()["verdict"], "SAME AS ON FILE")

    def test_same_account_written_two_ways(self):
        self.assertEqual(case({"account": MZ, "bank_country": "MZ"}, country="MZ",
                              accounts=[{"account": MZ[4:], "bank_country": "MZ"}])["verdict"], "SAME AS ON FILE")

    def test_new_account_always_means_a_call(self):
        self.assertEqual(case({"account": "DE75512108001245126199"})["verdict"], "CALL FIRST")
        self.assertEqual(case(accounts=[])["verdict"], "CALL FIRST")

    def test_stop(self):
        for new in ({"account": GB}, {"account": DE[:-1] + "1"}, {"sender": "ana@acmetool.example"},
                    {"reply_to": "ana@bluewhale.example"}, {"name": "John Smith"}):
            self.assertEqual(case(new)["verdict"], "STOP", new)

    def test_another_free_mailbox_is_not_the_same_person(self):
        result = case({"sender": "acme.tools2@gmail.example"}, emails=["acmetools@gmail.example"])
        self.assertEqual(result["verdict"], "CALL FIRST")

    def test_full_account_numbers_are_never_printed(self):
        text = json.dumps(case({"account": GB}))
        self.assertNotIn(payee.compact(GB), text)
        self.assertNotIn(DE, text)

    def test_never_says_safe(self):
        self.assertNotIn("safe", json.dumps(case()).lower())

    def test_command_line_takes_a_list(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "run.json"
            path.write_text(json.dumps([{"new": {"ref": "INV 1", "account": DE}}, {"new": {"ref": "INV 2", "account": GB}}]))
            run = subprocess.run([sys.executable, payee.__file__, "--book", Path(folder) / "book.json", "check", path], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.count("CALL FIRST"), 2)
        self.assertIn("== 2. INV 2", run.stdout)

    def test_example(self):
        data = json.loads((ROOT / "examples/payee.json").read_text(encoding="utf-8"))
        self.assertEqual(payee.review(data)["verdict"], "STOP")


class Book(unittest.TestCase):
    NEW = {"name": "Acme Tools GmbH", "account": DE, "sender": "ana@acmetools.example"}

    def setUp(self):
        self.book = {"suppliers": []}
        payee.remember(self.NEW, "called Ana on the contract number", self.book)

    def verdict(self, **new):
        return payee.review({"new": {**self.NEW, **new}}, self.book)

    def test_next_invoice_is_compared_without_any_old_papers(self):
        self.assertEqual(self.verdict()["verdict"], "SAME AS ON FILE")
        self.assertEqual(self.verdict(account="DE75512108001245126199")["verdict"], "CALL FIRST")
        self.assertEqual(self.verdict(account=GB)["verdict"], "STOP")

    def test_supplier_is_found_by_domain_or_by_a_fake_of_it(self):
        self.assertEqual(self.verdict(name="Other Name", account=GB)["verdict"], "STOP")
        fake = self.verdict(name="Unknown Firm", sender="ana@acrnetools.example")
        self.assertTrue(any("look like" in r for r in fake["red_flags"]))

    def test_account_number_is_not_stored(self):
        text = json.dumps(self.book)
        self.assertNotIn(DE, text)
        self.assertNotIn(DE[4:], text)

    def test_iban_and_domestic_number_are_the_same_account(self):
        book = {"suppliers": []}
        payee.remember({"name": "Solar Mz", "account": MZ[4:], "bank_country": "MZ"}, "paid in 2025", book)
        self.assertEqual(payee.review({"new": {"name": "Solar Mz", "account": MZ}}, book)["changes"], [])

    def test_saving_twice_keeps_one_and_a_new_account_is_added(self):
        payee.remember(self.NEW, "called again", self.book)
        self.assertEqual(len(self.book["suppliers"][0]["accounts"]), 1)
        payee.remember({**self.NEW, "account": GB}, "called about the move", self.book)
        self.assertEqual(len(self.book["suppliers"][0]["accounts"]), 2)

    def test_refuses_a_bad_number_or_no_reason(self):
        with self.assertRaises(payee.InputError):
            payee.remember({**self.NEW, "account": DE[:-1] + "1"}, "called Ana", self.book)
        with self.assertRaises(payee.InputError):
            payee.remember(self.NEW, "ok", self.book)

    def save(self, **details):
        payee.remember(details, "called them", self.book)

    def look(self, **details):
        return payee.review({"new": details}, self.book)

    def test_same_number_at_another_bank_is_not_the_same_account(self):
        self.save(name="Us Pumps", account="123456789", routing="021000021", bank_country="US")
        self.assertNotEqual(self.look(name="Us Pumps", account="123456789", routing="011401533", bank_country="US")["verdict"],
                            "SAME AS ON FILE")
        self.save(name="Highveld", account="62012345678", bic="ZZZZZAJJ", bank_country="ZA")
        self.assertEqual(self.look(name="Highveld", account="62012345678", bic="ZZZZZAJJ", bank_country="ZA")["verdict"],
                         "SAME AS ON FILE")
        self.assertEqual(self.look(name="Highveld", account="62012345678", bic="YYYYHKHH", bank_country="HK")["verdict"], "STOP")
        self.assertEqual(self.look(name="Highveld", account="62012345678")["verdict"], "CALL FIRST")
        self.save(name="Solar", account=PT)
        self.assertEqual(self.look(name="Solar", account="MZ59" + PT[4:])["verdict"], "STOP")

    def test_papers_do_not_overrule_a_confirmed_account(self):
        result = payee.review({"known": {"accounts": [{"account": GB}]}, "new": {**self.NEW, "account": GB}}, self.book)
        self.assertEqual(result["verdict"], "STOP")

    def test_swapped_digits_with_the_same_ending_are_explained(self):
        swapped = DE[:6] + DE[7] + DE[6] + DE[8:]
        self.assertNotEqual(swapped, DE)
        self.assertTrue(any("compare the full numbers" in c for c in self.verdict(account=swapped)["changes"]))

    def test_going_back_to_an_older_account_means_a_call(self):
        self.save(**{**self.NEW, "account": "DE75512108001245126199"})
        self.assertEqual(self.verdict()["verdict"], "CALL FIRST")

    def test_suppliers_who_share_a_mail_service_stay_apart(self):
        self.save(name="Hill Joinery", account=GB, sender="example.hill.joinery@btinternet.com")
        self.save(name="Dale Glass", account=PT, sender="example.dale.glass@btinternet.com")
        self.save(name="Aco Forte", account=MZ, sender="a@exemplo-aco-zz.ind.br")
        self.assertEqual(len(self.book["suppliers"]), 4)
        self.assertEqual(self.look(name="Hill Joinery", account=PT, sender="example.hill.joinery2@btinternet.com")["verdict"], "STOP")
        self.assertTrue(any("not in your" in n for n in self.look(name="Tubos", account=PT, sender="x@exemplo-tubos-zz.ind.br")["notes"]))

    def test_supplier_is_found_by_exact_address_under_another_name(self):
        self.save(name="Bombas Verde Lda", account=PT, sender="bombas@gmail.example")
        result = self.look(name="Bombas Verde Mocambique", account=GB, sender="Bombas@gmail.example")
        self.assertTrue(any("Bombas Verde Lda in your supplier book" in n for n in result["notes"]))

    def test_honest_newcomer_with_a_similar_name_is_not_compared_with_the_wrong_firm(self):
        self.save(name="Delta", account=PT, sender="a@delta.example")
        result = self.look(name="Deltagraf", account=DE, sender="b@deltagraf.example")
        self.assertEqual((result["verdict"], result["red_flags"]), ("CALL FIRST", []))

    def test_spelling_of_accounts_and_countries(self):
        for text in ("IBAN: " + GB, "\u200b" + GB, "iban " + GB.lower()):
            self.assertEqual(payee.check_account({"account": text, "bank_country": "UK"})[2], [], text)

    def test_a_lookalike_sender_is_not_saved_with_a_confirmed_account(self):
        fake = "ana@acrnetools.example"
        self.save(**{**self.NEW, "sender": fake})
        self.assertEqual(self.verdict(sender=fake)["verdict"], "STOP")
        self.save(name="New Firm", account=GB, sender=fake)
        self.assertEqual(self.book["suppliers"][1]["emails"], [])
        payee.remember({**self.NEW, "sender": fake}, "Ana said both addresses are theirs", self.book, trust_sender=True)
        self.assertEqual(self.verdict(sender=fake)["verdict"], "SAME AS ON FILE")

    def test_a_second_honest_address_is_still_saved(self):
        for sender in ("bill@acmetools.example", "ana@acmetools-billing.example", "ana@another.example"):
            self.save(**{**self.NEW, "sender": sender})
            self.assertEqual(self.verdict(sender=sender)["verdict"], "SAME AS ON FILE", sender)

    def test_account_of_another_supplier_in_the_book(self):
        shared = lambda result: [c for c in result["changes"] if "Two firms" in c]
        self.assertIn("Acme Tools GmbH", shared(self.look(name="Hill Joinery", account=DE))[0])
        # Papers that show the same account do not explain why two firms share it.
        papers = {"known": {"name": "Hill Joinery", "accounts": [{"account": DE}]}, "new": {"name": "Hill Joinery", "account": DE}}
        self.assertEqual(payee.review(papers, self.book)["verdict"], "CALL FIRST")
        self.assertEqual(shared(self.verdict()), [])
        self.save(name="Hill Joinery", account=DE)
        self.assertEqual(shared(self.look(name="Hill Joinery", account=DE)), [])
        self.save(name="Us Pumps", account="123456789", routing="021000021", bank_country="US")
        self.assertEqual(shared(self.look(name="Us Glass", account="123456789", routing="011401533", bank_country="US")), [])

    def test_two_suppliers_with_one_account_in_a_payment_run(self):
        run = [{"new": {"name": n, "account": a}} for n, a in (("Hill Joinery", GB), ("Dale Glass", GB), ("HILL JOINERY", GB), ("Solar", PT))]
        found = [[c for c in payee.review(c, None, [o for o in run if o is not c])["changes"] if "Two firms" in c] for c in run]
        self.assertEqual([len(f) for f in found], [1, 1, 1, 0])

    def test_command_line_says_when_the_sender_was_left_out(self):
        with tempfile.TemporaryDirectory() as folder:
            file, book = Path(folder) / "new.json", Path(folder) / "book.json"
            command = [sys.executable, payee.__file__, "--book", book, "remember", file, "--how", "called Ana"]
            file.write_text(json.dumps({"new": self.NEW}))
            self.assertNotIn("NOT saved", subprocess.run(command, capture_output=True, text=True).stdout)
            file.write_text(json.dumps({"new": {**self.NEW, "sender": "ana@acrnetools.example"}}))
            self.assertIn("NOT saved", subprocess.run(command, capture_output=True, text=True).stdout)

    def test_command_line_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            file, book = Path(folder) / "new.json", Path(folder) / "deep/book.json"
            file.write_text(json.dumps({"new": self.NEW}))

            def run(*command):
                return subprocess.run([sys.executable, payee.__file__, "--book", book, *command], capture_output=True, text=True)
            self.assertIn("empty", run("list").stdout)
            self.assertEqual(run("remember", file, "--how", "called Ana").returncode, 0)
            self.assertIn("ending 3000", run("list").stdout)
            self.assertIn("SAME AS ON FILE", run("check", file).stdout)
            file.write_text(json.dumps([{"new": self.NEW}, {"new": {"name": "Bad", "account": DE[:-1] + "1"}}]))
            self.assertNotIn("Saved", run("remember", file, "--how", "called Ana").stdout)
            self.assertEqual(run("forget", "acme tools").returncode, 0)
            self.assertIn("empty", run("list").stdout)
            self.assertEqual(run("check", Path(folder) / "none.json").returncode, 2)


if __name__ == "__main__":
    unittest.main()
