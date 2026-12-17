# -*- coding: utf-8 -*-
"""Тесты подготовки данных для эмбеддингов (без обучения модели)."""
import unittest

from embedding import data, tasks


class SplitTest(unittest.TestCase):
    def test_no_unseen_entities_in_valid(self):
        triples = [(f"e{i}", "r", f"e{(i + 1) % 30}") for i in range(30)]
        triples += [(f"e{i}", "q", f"e{(i + 7) % 30}") for i in range(30)]
        train, valid = data.split_no_unseen(triples, valid_share=0.2)
        self.assertEqual(len(train) + len(valid), len(triples))
        self.assertTrue(valid)
        seen = {s for s, _, _ in train} | {o for _, _, o in train}
        rels = {p for _, p, _ in train}
        for s, p, o in valid:
            self.assertIn(s, seen)
            self.assertIn(o, seen)
            self.assertIn(p, rels)

    def test_split_is_reproducible(self):
        triples = [(f"e{i}", "r", f"e{(i * 3) % 20}") for i in range(20)]
        self.assertEqual(data.split_no_unseen(triples), data.split_no_unseen(triples))


class DefeatedTest(unittest.TestCase):
    def test_winner_defeats_other_side(self):
        b = {"side1": ["A", "B"], "side2": ["C"], "winner_side": 2}
        self.assertEqual(sorted(data.defeated_triples(b)),
                         [("C", "defeated", "A"), ("C", "defeated", "B")])

    def test_no_winner_no_triples(self):
        self.assertEqual(data.defeated_triples({"side1": ["A"], "side2": ["B"], "winner_side": None}), [])


class MetricsTest(unittest.TestCase):
    def test_rank_metrics(self):
        m = tasks.rank_metrics([1, 2, 4, 20])
        self.assertAlmostEqual(m["MR"], 6.75)
        self.assertAlmostEqual(m["MRR"], (1 + 0.5 + 0.25 + 0.05) / 4)
        self.assertAlmostEqual(m["Hits@1"], 0.25)
        self.assertAlmostEqual(m["Hits@3"], 0.5)
        self.assertAlmostEqual(m["Hits@10"], 0.75)

    def test_onehot_neighbours(self):
        triples = [("A", "memberOf", "League"), ("B", "memberOf", "UA"), ("C", "memberOf", "League")]
        X_tr, X_te = tasks.onehot_dataset(triples, ["A", "B"], ["C"])
        self.assertEqual(X_tr.tolist(), [[1, 0], [0, 1]])   # признаки: memberOf>League, memberOf>UA
        self.assertEqual(X_te.tolist(), [[1, 0]])


class GraphTest(unittest.TestCase):
    """Проверки на настоящем графе ontology/mha.ttl."""

    @classmethod
    def setUpClass(cls):
        cls.g = data.load_graph()
        cls.kg = data.build_triples(cls.g, data.CUTOFF)

    def test_test_battles_not_in_triples(self):
        nodes = {s for s, _, _ in self.kg["triples"]} | {o for _, _, o in self.kg["triples"]}
        for b in self.kg["test_battles"]:
            self.assertNotIn(b["battle"], nodes)

    def test_split_by_chapter(self):
        self.assertTrue(all(b["chapter"] < data.CUTOFF for b in self.kg["train_battles"]))
        self.assertTrue(all(b["chapter"] >= data.CUTOFF for b in self.kg["test_battles"]))

    def test_occupation_not_used(self):
        rels = {p for _, p, _ in self.kg["triples"]}
        self.assertNotIn("hasOccupation", rels)
        self.assertNotIn("hadOccupation", rels)

    def test_test_defeated_excludes_seen_pairs(self):
        test_tr, already = data.test_defeated(self.kg)
        self.assertTrue(test_tr)
        self.assertFalse(set(test_tr) & set(self.kg["triples"]))
        self.assertTrue(all(s != o for s, _, o in test_tr))
        self.assertGreaterEqual(already, 0)

    def test_known_sides(self):
        sides = data.occupation_side(self.g)
        self.assertEqual(sides.get("Char_Tomura_Shigaraki"), "villain")
        self.assertEqual(sides.get("Char_Izuku_Midoriya"), "hero")

    def test_famous_characters_exist(self):
        for c in data.FAMOUS:
            self.assertIn((data.MHA[c], data.RDF.type, data.MHA.Character), self.g)


if __name__ == "__main__":
    unittest.main()
