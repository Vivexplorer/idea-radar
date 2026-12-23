import copy, json, os, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import ideas

with open(ideas.FILE) as f:
    REAL = json.load(f)


class Gatekeeper(unittest.TestCase):
    def setUp(self):
        self.good = copy.deepcopy(REAL["ideas"][0])
        self.good.pop("seed", None)

    def says(self, words):
        self.assertTrue(any(words in p for p in ideas.problems(self.good)), ideas.problems(self.good))

    def test_every_published_idea_is_valid(self):
        for i in REAL["ideas"]:
            self.assertEqual(ideas.problems(i), [], i["name"])

    def test_refuses_tired_ideas(self):
        for name in ("AI automation agency for dentists", "Sell AI websites to plumbers", "Faceless YouTube channel"):
            self.good["name"] = name
            self.says("too common")

    def test_refuses_missing_money_proof(self):
        for p in self.good["proof"]:
            p["type"] = "context"
        self.says("no proof that anyone pays")

    def test_refuses_one_site_only(self):
        for p in self.good["proof"]:
            p["url"] = "https://www.example.com/a"
        self.says("2 different sites")

    def test_refuses_unsafe_links_and_silly_revenue(self):
        self.good["proof"][0]["url"] = "javascript:alert(1)"
        self.says("https://")
        self.good["money"]["highQty"] = 100000
        self.says("not believable")

    def test_sums(self):
        self.good["money"] = {"unit": "orders", "lowQty": 10, "highQty": 60, "each": 79}
        ideas.finish(self.good)
        self.assertEqual((self.good["money"]["low"], self.good["money"]["high"]), (790, 4740))
        self.assertTrue(1 <= self.good["overall"] <= 10)

    def test_spots_repeats(self):
        self.assertTrue(ideas.clashes(self.good, REAL))
        self.good.update(id="something-else", name="Weekly tide tables for oyster farmers")
        self.assertEqual(ideas.clashes(self.good, REAL), [])

    def add(self, items, text):
        """Run a real add against a throwaway copy, with web pages replaced by `text`."""
        with tempfile.TemporaryDirectory() as t:
            store, new = os.path.join(t, "ideas.json"), os.path.join(t, "new.json")
            with open(store, "w") as f:
                json.dump(REAL | {"ideas": [i for i in REAL["ideas"] if i.get("seed")]}, f)
            with open(new, "w") as f:
                json.dump(items, f)
            with mock.patch.object(ideas, "FILE", store), mock.patch.object(ideas, "page", lambda u: text), mock.patch("builtins.print"):
                code = ideas.add(new)
                return code, len(ideas.load()["ideas"])

    def fresh(self, n):
        i = copy.deepcopy(self.good)
        i.pop("added")
        i.update(id=f"oyster-{n}", name=["Tide tables for oyster farmers", "Bell tower repair logs", "Kiln firing records"][n])
        for p in i["proof"]:
            p["find"] = "exact words"
        return i

    def test_proof_words_must_be_on_the_page(self):
        seeds = sum(1 for i in REAL["ideas"] if i.get("seed"))
        self.assertEqual(self.add([self.fresh(0)], "the exact words are here"), (0, seeds + 1))
        self.assertEqual(self.add([self.fresh(0)], "something else"), (1, seeds))

    def test_links_cannot_reach_private_machines(self):
        for u in ("https://127.0.0.1/", "https://169.254.169.254/latest", "https://localhost/", "http://example.com/", "https://10.0.0.1/", "https://[::1]/"):
            with self.assertRaises(ValueError, msg=u):
                ideas.public(u)
        with self.assertRaises(ValueError):
            ideas.SafeRedirect().redirect_request(None, None, 302, "", {}, "https://127.0.0.1/")

    def test_no_more_than_two_a_day(self):
        seeds = sum(1 for i in REAL["ideas"] if i.get("seed"))
        self.assertEqual(self.add([self.fresh(n) for n in range(3)], "exact words"), (1, seeds))


if __name__ == "__main__":
    unittest.main()
