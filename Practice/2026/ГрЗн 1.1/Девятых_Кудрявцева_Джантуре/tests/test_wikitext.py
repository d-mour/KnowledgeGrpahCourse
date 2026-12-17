import unittest

from scraper import wikitext as wt


class RenderTests(unittest.TestCase):
    def test_links_templates_and_refs(self):
        text, sources = wt.render(
            "{{Nihongo|'''Decay'''|{{Ruby|崩|ほう}}|Hōkai}} was the [[Quirk]] used by "
            "[[Tomura Shigaraki]], [[All For One (Quirk)|given]] to him.{{Ref|chap=419}}")
        self.assertEqual(text, "Decay was the Quirk used by Tomura Shigaraki, given to him.")
        self.assertEqual(sources, [{"kind": "chapter", "number": 419, "series": None}])

    def test_files_categories_interwiki_dropped(self):
        text, _ = wt.render("[[File:Decay.png|thumb|220px|left|Подпись]]Текст.[[en:Decay]][[Категория:Причуды]]")
        self.assertEqual(text, "Текст.")

    def test_russian_footnote_and_vigilantes_ref(self):
        _, sources = wt.render("А{{Сноска|м|59}} Б{{Ref/Vigilantes|chap=63|ep=21}}")
        self.assertIn({"kind": "chapter", "number": 59, "series": None}, sources)
        self.assertIn({"kind": "chapter", "number": 63, "series": "Vigilantes"}, sources)
        self.assertIn({"kind": "episode", "number": 21, "series": "Vigilantes"}, sources)

    def test_ref_tag_collected_not_rendered(self):
        text, sources = wt.render("Факт<ref>{{Ref|chap=16|ep=11}}</ref>.")
        self.assertEqual(text, "Факт.")
        self.assertEqual({s["number"] for s in sources}, {16, 11})


    def test_plain_text_footnotes(self):
        # Реальные сноски с русской вики: глава записана текстом, а не шаблоном.
        _, sources = wt.render("Сварка.<ref>Boku no Hero Academia Манга: [[Глава 81]], Страница 11</ref> "
                               "Ещё.<ref>Манга \"Моя геройская академия\": Глава 90.</ref>")
        self.assertEqual([s["number"] for s in sources], [81, 90])

    def test_tums_and_decimal_chapters(self):
        _, sources = wt.render("А{{Ref/Tums|chap=9.2}} Б{{Ref|ep=138.1}}")
        self.assertEqual(sources, [{"kind": "chapter", "number": 9.2, "series": "Team-Up Missions"},
                                   {"kind": "episode", "number": 138.1, "series": None}])


class CitedSentencesTests(unittest.TestCase):
    def test_sources_attached_to_sentence(self):
        code = wt.parse("==Weaknesses==\nDecay can be countered by [[Sandstorm]].{{Ref|chap=222|ep=108}} "
                        "Gloves block it. Full power damages the user.<ref>{{Ref|chap=246}}</ref>")
        section = wt.sections(code, set())[0]
        self.assertEqual(section["cited"], [
            {"text": "Decay can be countered by Sandstorm.",
             "sources": [{"kind": "chapter", "number": 222, "series": None},
                         {"kind": "episode", "number": 108, "series": None}]},
            {"text": "Full power damages the user.",
             "sources": [{"kind": "chapter", "number": 246, "series": None}]},
        ])
        self.assertNotIn("\x01", section["text"])


class TitleTests(unittest.TestCase):
    def test_normalize_title(self):
        self.assertEqual(wt.normalize_title("one_For All#History"), "One For All")
        self.assertEqual(wt.normalize_title(":Категория:Причуды"), "Категория:Причуды")


class ItemsTests(unittest.TestCase):
    def test_br_split_and_former(self):
        items = wt.split_items("[[Accelerator Rings]] {{Former}}<br>\n[[Decay]] {{Former}}<br>\n"
                               "[[All For One (Quirk)|All For One]]")
        self.assertEqual([i["links"][0]["target"] for i in items],
                         ["Accelerator Rings", "Decay", "All For One (Quirk)"])
        self.assertEqual([i["former"] for i in items], [True, True, False])

    def test_russian_former_and_levels(self):
        items = wt.split_items("[[Лига Злодеев]] (ранее)<br/>[[Паранормальный Фронт Освобождения]]\n*[[Распад]]")
        self.assertTrue(items[0]["former"])
        self.assertFalse(items[1]["former"])
        self.assertEqual(items[2]["level"], 1)


class MediaTests(unittest.TestCase):
    def test_linked_ranges(self):
        refs = wt.media_refs("[[Chapter 353]], [[Chapter 369|369]] - [[Chapter 374|374]]")
        self.assertEqual([r["number"] for r in refs], [353, 369, 370, 371, 372, 373, 374])

    def test_vigilantes_series(self):
        refs = wt.media_refs("[[Chapter 63 (Vigilantes)]] - [[Chapter 64 (Vigilantes)|64]]")
        self.assertEqual([(r["number"], r["series"]) for r in refs], [(63, "Vigilantes"), (64, "Vigilantes")])

    def test_plain_russian_text(self):
        refs = wt.media_refs("Глава 33(силуэт); Глава 193(дебют)")
        self.assertEqual([r["number"] for r in refs], [33, 193])
        self.assertEqual(wt.media_refs("Эпизод 11")[0], {"kind": "episode", "number": 11, "series": None})


class SectionsTests(unittest.TestCase):
    def test_paths_and_skips(self):
        code = wt.parse("Вступление.\n==Description==\nОписание.\n===Weaknesses===\nСлабость.{{Ref|chap=222}}\n"
                        "==Gallery==\nКартинки\n===Sub===\nТоже пропускаем\n==Usage==\nИспользование.")
        sections = wt.sections(code, {"gallery"})
        self.assertEqual([s["path"] for s in sections], ["_lead", "Description", "Description > Weaknesses", "Usage"])
        weak = sections[2]
        self.assertEqual(weak["text"], "Слабость.")
        self.assertEqual(weak["sources"], [{"kind": "chapter", "number": 222, "series": None}])


if __name__ == "__main__":
    unittest.main()
