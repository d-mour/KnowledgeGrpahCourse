"""Проверка ответов на восемь вопросов, включая содержание и границы интерпретации.

Запуск: python -X utf8 sparql/test_queries.py
"""
import unittest
from pathlib import Path

from rdflib import Graph, Namespace, RDFS

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CIV = Namespace("https://civ6-kg.example/ontology#")
RES = Namespace("https://civ6-kg.example/resource/")


class QueriesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = Graph().parse(ROOT / "ontology/civ6.owl", format="xml")
        cls.answers = {}
        for path in sorted((HERE / "queries").glob("cq*.rq")):
            cls.answers[path.stem] = [tuple("" if value is None else str(value) for value in row)
                                      for row in cls.graph.query(path.read_text(encoding="utf-8"))]

    def test_answer_counts(self):
        for number, count in enumerate((25, 45, 5, 11, 3, 4, 2, 7), start=1):
            with self.subTest(question=number):
                self.assertEqual(len(self.answers[f"cq{number}"]), count)

    def test_spaceport_includes_its_unlocking_technology(self):
        names = [row[1] for row in self.answers["cq1"]]
        self.assertIn("Ракетостроение", names)
        self.assertEqual(len(names), len(set(names)))

    def test_learned_predecessors_are_excluded(self):
        learned = set()
        for technology in (RES.TECH_WRITING, RES.TECH_EDUCATION, RES.TECH_CHEMISTRY):
            learned.update(self.graph.transitive_objects(technology, CIV.prerequisiteTech))
        labels = {str(label) for node in learned for label in self.graph.objects(node, RDFS.label)
                  if label.language == "ru"}
        self.assertTrue(labels.isdisjoint({row[0] for row in self.answers["cq2"]}))

    def test_space_projects_and_their_district(self):
        projects = {row[0] for row in self.answers["cq3"]}
        self.assertEqual(projects, {"Запуск искусственного спутника", "Лунная экспедиция",
                                   "Реакторный марсианский модуль", "Жилой марсианский модуль",
                                   "Гидропонный марсианский модуль"})
        self.assertEqual({row[1] for row in self.answers["cq3"]}, {"Космопорт"})

    def test_policy_rows_are_not_distinct_policy_count(self):
        rows = self.answers["cq4"]
        self.assertEqual(len({row[0] for row in rows}), 8)
        military = {row[5] for row in rows if row[0] == "Военная наука"}
        self.assertEqual(military, {"Военная академия", "Морской порт"})

    def test_republic_slot_counts_and_wildcard(self):
        rows = {row[0]: row for row in self.answers["cq5"]}
        self.assertEqual({key: row[1] for key, row in rows.items()},
                         {"Дипломатия": "1", "Любое": "1", "Экономика": "2"})
        policies = {key: set(row[2].split(", ")) for key, row in rows.items()}
        self.assertEqual(len(policies["Любое"]), 8)
        self.assertTrue(policies["Экономика"] <= policies["Любое"])
        self.assertTrue(policies["Дипломатия"] <= policies["Любое"])
        self.assertNotIn("Военная наука", policies["Экономика"])
        self.assertIn("Военная наука", policies["Любое"])

    def test_campus_values_and_unique_replacement(self):
        self.assertEqual(set(self.answers["cq6"]), {
            ("Библиотека", "", "Письменность", "2.0", ""),
            ("Университет", "Библиотека", "Образование", "4.0", ""),
            ("Лаборатория", "Университет", "Химия", "5.0", ""),
            ("Медресе", "Библиотека", "Теология", "5.0", "Аравия"),
        })

    def test_arabia_replacements(self):
        self.assertEqual(set(self.answers["cq7"]), {
            ("Здание", "Медресе", "Университет", "Научная победа"),
            ("Юнит", "Мамлюк", "Рыцари", "Военная победа"),
        })

    def test_explanations_include_all_three_forms(self):
        rows = set(self.answers["cq8"])
        self.assertIn(("Ракетостроение", "открывает", "", "",
                       "Запуск искусственного спутника", "Научная победа"), rows)
        self.assertIn(("Ракетостроение", "нужна для", "Спутники", "открывает",
                       "Лунная экспедиция", "Научная победа"), rows)
        self.assertEqual(sum(row[2] == "Космопорт" for row in rows), 5)


if __name__ == "__main__":
    unittest.main()
