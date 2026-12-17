import unittest

from scraper.config import WIKIS
from scraper.pipeline import build_entities, link_languages
from scraper.records import (
    annotate_links, build_name_index, build_record, complete_participants, link_battle_arcs,
    link_unlinked_participants, split_group_members,
)

EN_DECAY = """{{Spoiler}}
{{Quirk Infobox
|image = Decay.png
|japanese = {{Ruby|崩|ほう}}{{Ruby|壊|かい}}
|romaji = Hōkai
|user = [[All For One]] {{Former}}<br>
[[Tomura Shigaraki]] {{Former}}
|quirk type = Emitter
|quirk range = Contact
|debut = [[Chapter 16]]
|anime debut = [[Episode 11]]
}}
{{Nihongo|'''Decay'''|{{Ruby|崩|ほう}}{{Ruby|壊|かい}}|Hōkai}} was the [[Quirk]] used by [[Tomura Shigaraki]].{{Ref|chap=419}}

==Description==
Decay allowed the user to destroy anything or anyone their hands touch.

===Weaknesses===
It was possible to counter Decay through Quirks that allow manipulating fluids or particles (such as [[Sandstorm]]).{{Ref|chap=222|ep=108}}

==References==
<references/>
"""

EN_BATTLE = """{{Fight Infobox
|prev = [[Shota Aizawa & Oboro Shirakumo vs. Sensoji]]
|name = Buster Union & Purple Revolution vs. Garvey
|arc = School Days
|place = Tasomiya Ward
|outcome = Garvey is defeated, Oboro dies.
|side1 = [[Buster Union]]<br>
[[Team Purple Revolution]]
|powers1 = Buster Union
*Unnamed Quirks
[[Hizashi Yamada|Present Mic]]
*[[Voice]]
[[Shota Aizawa|Eraser Head]]
*[[Erasure]]
*[[Capturing Weapon]]
|side2 = [[Garvey]]
|powers2 = Garvey
*[[Stock]]
|chapters = [[Chapter 63 (Vigilantes)]] - [[Chapter 64 (Vigilantes)|64]]
|episodes = [[Episode 21 (Vigilantes)]]
}}
'''Buster Union & Purple Revolution vs. Garvey''' was a battle.
"""

RU_QUIRK = """{{Quirks_Infobox
|ромадзи = ''Hōkai''
|обладатель = [[Томура Шигараки]]
|тип_причуды = [[Причуда#Воздействие|Воздействие]]
|радиус = Физический контакт
|дебют_в_манге = [[Глава 16: Знай своего врага]]
|дебют_в_аниме = Эпизод 11
}}
'''Распад''' — [[Причуда]], используемая [[Томура Шигараки|Томурой Шигараки]].
"""

RU_VILLAIN = """{{Character Infobox/Villain
|name = Томура Шигараки
|status = Мёртв
|quirk = [[Беспричудность|Беспричудный]] (ранее)<br>[[Распад]]<br>[[Все За Одного (причуда)|Все За Одного]]
|affiliation = [[Лига Злодеев]] (ранее)<br/>[[Паранормальный Фронт Освобождения]]
|villainousrank = S
|debut = Глава 33(силуэт); Глава 193(дебют)
}}
Текст.
"""


def page(title, wikitext, categories=(), langlinks=()):
    return {"pageid": 1, "title": title, "revid": 10, "timestamp": "2026-01-01T00:00:00Z",
            "wikitext": wikitext, "categories": list(categories), "langlinks": list(langlinks)}


class QuirkRecordTests(unittest.TestCase):
    def test_english_quirk(self):
        r = build_record(page("Decay", EN_DECAY, ["Category:Quirks"], [{"lang": "ru", "title": "Распад"}]),
                         "quirks", WIKIS["en"])
        self.assertEqual(r["infobox_template"], "quirk infobox")
        self.assertEqual([i["links"][0]["target"] for i in r["fields"]["users"]], ["All For One", "Tomura Shigaraki"])
        self.assertTrue(all(i["former"] for i in r["fields"]["users"]))
        self.assertEqual(r["fields"]["quirk_type"][0]["text"], "Emitter")
        self.assertEqual(r["media"]["debut"][0]["number"], 16)
        self.assertEqual(r["langlinks"], {"ru": "Распад"})
        self.assertNotIn("image", r["infobox"])
        weak = next(s for s in r["sections"] if s["title"] == "Weaknesses")
        self.assertIn("Sandstorm", weak["text"])
        self.assertEqual(weak["sources"], [{"kind": "chapter", "number": 222, "series": None},
                                           {"kind": "episode", "number": 108, "series": None}])
        self.assertNotIn("References", [s["title"] for s in r["sections"]])
        self.assertEqual(r["url"], "https://myheroacademia.fandom.com/wiki/Decay")

    def test_russian_quirk(self):
        r = build_record(page("Распад", RU_QUIRK), "quirks", WIKIS["ru"])
        self.assertEqual(r["fields"]["users"][0]["links"][0]["target"], "Томура Шигараки")
        self.assertEqual(r["fields"]["quirk_type"][0]["text"], "Воздействие")
        self.assertEqual(r["media"]["debut"][0]["number"], 16)
        self.assertEqual(r["media"]["debut_anime"][0], {"kind": "episode", "number": 11, "series": None})


class CharacterRecordTests(unittest.TestCase):
    def test_russian_villain(self):
        r = build_record(page("Томура Шигараки", RU_VILLAIN, ["Категория:Мужчины"]), "characters", WIKIS["ru"])
        self.assertEqual(r["roles"], ["villain"])  # по шаблону злодея, даже без категории
        quirks = r["fields"]["quirks"]
        self.assertEqual([q["links"][0]["target"] for q in quirks],
                         ["Беспричудность", "Распад", "Все За Одного (причуда)"])
        self.assertEqual([q["former"] for q in quirks], [True, False, False])
        self.assertEqual(r["fields"]["villain_rank"][0]["text"], "S")
        self.assertEqual([m["number"] for m in r["media"]["debut"]], [33, 193])

    def test_roles_from_categories(self):
        r = build_record(page("Airjet", "{{Character Infobox|name=Airjet}}", ["Category:Pro Heroes"]),
                         "characters", WIKIS["en"])
        self.assertEqual(r["roles"], ["hero"])


class BattleRecordTests(unittest.TestCase):
    def setUp(self):
        self.r = build_record(page("Buster Union & Purple Revolution vs. Garvey", EN_BATTLE), "battles", WIKIS["en"])

    def test_fields(self):
        f = self.r["fields"]
        self.assertEqual(f["outcome"][0]["text"], "Garvey is defeated, Oboro dies.")
        self.assertEqual([i["links"][0]["target"] for i in f["side1"]], ["Buster Union", "Team Purple Revolution"])
        self.assertEqual(self.r["media"]["chapters"],
                         [{"kind": "chapter", "number": n, "series": "Vigilantes"} for n in (63, 64)])
        self.assertEqual(self.r["media"]["episodes"][0]["series"], "Vigilantes")

    def test_participants_and_powers(self):
        people = self.r["participants"]
        self.assertEqual([(p["side"], p["text"]) for p in people],
                         [(1, "Buster Union"), (1, "Present Mic"), (1, "Eraser Head"), (2, "Garvey")])
        eraser = people[2]
        self.assertEqual(eraser["links"][0]["target"], "Shota Aizawa")
        self.assertEqual([p["links"][0]["target"] for p in eraser["powers"]], ["Erasure", "Capturing Weapon"])
        self.assertEqual(people[0]["powers"][0]["links"], [])  # «Unnamed Quirks» без ссылки

    def test_annotate_links(self):
        annotate_links(self.r, {"Erasure": "Erasure (Quirk)"},
                       {"Shota Aizawa": "characters", "Erasure (Quirk)": "quirks"})
        eraser = self.r["participants"][2]
        self.assertEqual(eraser["links"][0]["kind"], "characters")
        self.assertEqual(eraser["powers"][0]["links"][0], {"target": "Erasure (Quirk)", "text": "Erasure",
                                                           "kind": "quirks"})
        self.assertIsNone(eraser["powers"][1]["links"][0]["kind"])


class UnclosedItalicTests(unittest.TestCase):
    def test_infobox_found_despite_unclosed_italic(self):
        # Реальный случай со страницы «Мезо Шоджи»: незакрытое '' внутри поля alias.
        text = ("{{Character_Infobox|alias = Щупальце (触手ヒーロー ''Shokushu Hīrō Tentakoru)"
                "|quirk = [[Руки-репликанты]]|status = Жив}}{{Nihongo|'''Мезо Шоджи'''|x|y}}")
        r = build_record(page("Мезо Шоджи", text), "characters", WIKIS["ru"])
        self.assertEqual(r["infobox_template"], "character infobox")
        self.assertEqual(r["fields"]["quirks"][0]["links"][0]["target"], "Руки-репликанты")
        self.assertNotIn("''", r["fields"]["alias"][0]["text"])


class NameIndexTests(unittest.TestCase):
    def test_participants_linked_by_alias_and_link_text(self):
        characters = [
            {"title": "Izuku Midoriya", "fields": {"alias": [{"text": "One For All Hero: Deku", "links": []}]}},
            {"title": "Shota Aizawa", "fields": {}},
            {"title": "Katsuki Bakugo", "fields": {"alias": [{"text": "Kacchan", "links": []}]}},
            {"title": "Mitsuki Bakugo", "fields": {"alias": [{"text": "Kacchan", "links": []}]}},
        ]
        battle = build_record(page("B", EN_BATTLE.replace("[[Shota Aizawa|Eraser Head]]", "Eraser Head")
                                   .replace("Garvey\n*[[Stock]]", "Deku\n*Unnamed\nKacchan")),
                              "battles", WIKIS["en"])
        other = {"participants": [], "fields": {"x": [{"links": [{"target": "Shota Aizawa", "text": "Eraser Head",
                                                                   "kind": "characters"}]}]}}
        index = build_name_index({"characters": characters, "battles": [other]})
        self.assertEqual(index["deku"], {"Izuku Midoriya"})  # часть прозвища после двоеточия
        self.assertEqual(index["kacchan"], {"Katsuki Bakugo", "Mitsuki Bakugo"})
        linked = link_unlinked_participants([battle], index)
        by_text = {p["text"]: p["links"] for p in battle["participants"]}
        self.assertEqual(by_text["Eraser Head"][0]["target"], "Shota Aizawa")
        self.assertTrue(by_text["Eraser Head"][0]["inferred"])
        self.assertEqual(by_text["Deku"][0]["target"], "Izuku Midoriya")
        self.assertEqual(by_text["Kacchan"], [])  # неоднозначно и нет подсказки в категориях
        self.assertEqual(linked, 2)

        battle["categories"] = ["Katsuki Bakugo Battles"]
        self.assertEqual(link_unlinked_participants([battle], index), 1)
        self.assertEqual({p["text"]: p["links"] for p in battle["participants"]}["Kacchan"][0]["target"],
                         "Katsuki Bakugo")


# Реальные инфобоксы сражений с русской вики: в powers сразу причуды, часть участников только в side.
RU_BATTLE_DUEL = ("{{Fight Infobox|name = Кацуки Бакуго против Изуку Мидории|arc = [[Арка Боевых Испытаний]]"
                  "|outcome = [[Изуку Мидория]] победил|side1 = [[Кацуки Бакуго]]|side2 = [[Изуку Мидория]]"
                  "|powers1 = [[Взрыв]]|powers2 = [[Один за всех]]}}")
RU_BATTLE_SLUDGE = ("{{Fight Infobox|name = Изуку Мидория и Всемогущий против Грязевого Злодея"
                    "|side1 = [[Изуку Мидория]]\n\n[[Тошинори Яги|Всемогущий]]|side2 = [[Грязевой Злодей]]"
                    "|powers1 = Всемогущий\n*[[Один за всех]]|powers2 = [[Грязевая форма]]}}")
RU_INDEX = {"Кацуки Бакуго": "characters", "Изуку Мидория": "characters", "Тошинори Яги": "characters",
            "Грязевой Злодей": "characters", "Взрыв": "quirks", "Один За Всех": "quirks",
            "Грязевая форма": "quirks", "Арка Боевых испытаний": "arcs"}
RU_REDIRECTS = {"Один за всех": "Один За Всех"}


class RussianBattleTests(unittest.TestCase):
    def prepare(self, wikitext):
        battle = build_record(page("B", wikitext), "battles", WIKIS["ru"])
        annotate_links(battle, RU_REDIRECTS, RU_INDEX)
        characters = [{"title": "Тошинори Яги", "fields": {}}]
        link_unlinked_participants([battle], build_name_index({"characters": characters, "battles": [battle]}))
        complete_participants(battle, {"Кацуки Бакуго": {"Взрыв"}, "Изуку Мидория": {"Один За Всех"},
                                       "Тошинори Яги": {"Один За Всех"}})
        return battle

    def summary(self, battle):
        return sorted((p["side"], p["links"][0]["target"], tuple(l["target"] for i in p["powers"] for l in i["links"]))
                      for p in battle["participants"])

    def test_quirks_are_not_participants(self):
        battle = self.prepare(RU_BATTLE_DUEL)
        self.assertEqual(self.summary(battle), [(1, "Кацуки Бакуго", ("Взрыв",)),
                                                (2, "Изуку Мидория", ("Один За Всех",))])

    def test_side_members_added_and_powers_assigned(self):
        battle = self.prepare(RU_BATTLE_SLUDGE)
        self.assertEqual(self.summary(battle), [(1, "Изуку Мидория", ()),
                                                (1, "Тошинори Яги", ("Один За Всех",)),
                                                (2, "Грязевой Злодей", ("Грязевая форма",))])

    def test_arc_linked_case_insensitive(self):
        battle = build_record(page("B", RU_BATTLE_DUEL), "battles", WIKIS["ru"])
        annotate_links(battle, {}, RU_INDEX)
        self.assertEqual(link_battle_arcs([battle], {"Арка Боевых испытаний"}, {}), 1)
        self.assertEqual(battle["fields"]["arc"][0]["links"][0]["target"], "Арка Боевых испытаний")

    def test_english_arc_name_without_link(self):
        battle = build_record(page("Buster Union & Purple Revolution vs. Garvey", EN_BATTLE), "battles", WIKIS["en"])
        link_battle_arcs([battle], {"School Days Arc"}, {})
        self.assertEqual(battle["fields"]["arc"][0]["links"][0],
                         {"target": "School Days Arc", "text": "School Days", "kind": "arcs", "inferred": True})


class GroupMembersTests(unittest.TestCase):
    def test_nested_characters_become_participants(self):
        text = ("{{Fight Infobox|name=X|side1=[[Heroes]]|side2=[[Firing Squad]]"
                "|powers2 = [[Firing Squad]]\n*[[Victor]]\n**[[Needle Hair]]\n*Rifles}}")
        battle = build_record(page("X", text), "battles", WIKIS["en"])
        annotate_links(battle, {}, {"Victor": "characters", "Needle Hair": "quirks"})
        self.assertEqual(split_group_members(battle), 1)
        squad, victor = battle["participants"]
        self.assertEqual([p["text"] for p in squad["powers"]], ["Rifles"])
        self.assertEqual(victor["group"], "Firing Squad")
        self.assertEqual(victor["powers"][0]["links"][0]["target"], "Needle Hair")

    def test_characters_under_a_character_stay_powers(self):
        # Реальный случай: облики причуды Тоги ссылаются на статьи о персонажах, но это не участники.
        text = ("{{Fight Infobox|name=X|side1=[[Izuku Midoriya]]|side2=[[Himiko Toga]]"
                "|powers2 = [[Himiko Toga]]\n*[[Transform]]\n**[[Ochaco Uraraka]]\n**[[Camie Utsushimi]]}}")
        battle = build_record(page("X", text), "battles", WIKIS["en"])
        annotate_links(battle, {}, {"Himiko Toga": "characters", "Transform": "quirks",
                                    "Ochaco Uraraka": "characters", "Camie Utsushimi": "characters"})
        self.assertEqual(split_group_members(battle), 0)
        self.assertEqual([p["text"] for p in battle["participants"]], ["Himiko Toga"])
        self.assertEqual(len(battle["participants"][0]["powers"]), 3)


class RussianTemplatesTests(unittest.TestCase):
    def test_villain_template_with_russian_params(self):
        text = ("{{Персонаж/Злодей|прозвища='''Мунфиш'''|пол=Мужской|причуда=Зубы-лезвия|статус=Жив"
                "|организация=[[Лига Злодеев]]|команда=[[Передовой отряд]]|злодейский_ранг=B"
                "|манга=Глава 73: Добрый вечер|аниме=Эпизод 41|сейю=Сухей Матсуда}}Текст.")
        r = build_record(page("Мунфиш", text), "characters", WIKIS["ru"])
        self.assertEqual(r["roles"], ["villain"])
        self.assertEqual(r["fields"]["alias"][0]["text"], "Мунфиш")
        self.assertEqual(r["fields"]["affiliation"][0]["links"][0]["target"], "Лига Злодеев")
        self.assertEqual(r["fields"]["villain_rank"][0]["text"], "B")
        self.assertEqual(r["media"], {"debut": [{"kind": "chapter", "number": 73, "series": None}],
                                      "debut_anime": [{"kind": "episode", "number": 41, "series": None}]})
        self.assertNotIn("сейю", r["infobox"])

    def test_arc_record(self):
        text = ("{{Сюжетная арка|сага= [[Сага Финального Акта]]|манга= [[Глава 307]] - [[Глава 328|328]]"
                "|аниме = [[Эпизод 132]] - [[Эпизод 138]]|предыдущая=[[Арка Войны с ПФО]]}}Текст арки.")
        r = build_record(page("Арка Беглецов из Тартара", text), "arcs", WIKIS["ru"])
        self.assertEqual(r["infobox_template"], "сюжетная арка")
        self.assertEqual(len(r["media"]["chapters"]), 22)
        self.assertEqual(r["media"]["episodes"][-1]["number"], 138)
        self.assertEqual(r["fields"]["previous"][0]["links"][0]["target"], "Арка Войны с ПФО")


class EntitiesTests(unittest.TestCase):
    def test_each_entity_once(self):
        ru = {"quirks": [{"title": "Распад", "langlinks": {"en": "Decay"}}],
              "characters": [{"title": "Аксер", "langlinks": {}}]}
        en = {"quirks": [{"title": "Decay", "langlinks": {"ru": "Распад"}}],
              "characters": [{"title": "Garvey", "langlinks": {}}]}
        entities = build_entities(ru, en, link_languages(ru, en))
        self.assertEqual({e["uid"] for e in entities}, {"en:Decay", "en:Garvey", "ru:Аксер"})
        decay = next(e for e in entities if e["uid"] == "en:Decay")
        self.assertEqual((decay["ru"], decay["en"], decay["kind"]), ("Распад", "Decay", "quirks"))

    def test_namesake_of_other_kind_not_merged(self):
        ru = {"quirks": [{"title": "Ампивольт", "langlinks": {"en": "Amplivolt"}}]}
        en = {"characters": [{"title": "Amplivolt", "langlinks": {}}]}
        pairs = link_languages(ru, en)
        self.assertEqual(pairs[0]["kind_mismatch"], {"ru": "quirks", "en": "characters"})
        self.assertEqual({e["uid"] for e in build_entities(ru, en, pairs)}, {"ru:Ампивольт", "en:Amplivolt"})


    def test_russian_duplicates_join_one_entity(self):
        ru = {"quirks": [{"title": "Собака", "langlinks": {"en": "Dog"}},
                         {"title": "Мощные мышцы", "langlinks": {"en": "Dog"}}]}
        en = {"quirks": [{"title": "Dog", "langlinks": {}}],
              "arcs": [{"title": "Dark Hero Arc", "langlinks": {"ru": "Шаблон:Dark Hero Arc Navibox"}}]}
        pairs = link_languages(ru, en)
        self.assertNotIn("Шаблон:Dark Hero Arc Navibox", {p["ru"] for p in pairs})
        entities = build_entities(ru, en, pairs)
        dog = next(e for e in entities if e["uid"] == "en:Dog")
        self.assertEqual((dog["ru"], dog["ru_duplicates"]), ("Мощные мышцы", ["Собака"]))
        self.assertEqual({e["uid"] for e in entities}, {"en:Dog", "en:Dark Hero Arc"})


class SideFieldMergeTests(unittest.TestCase):
    def test_short_name_in_powers_matches_side_link(self):
        text = ("{{Fight Infobox|name=X|side1=[[Izuku Midoriya]]<br>[[Giulio Gandini]]|side2=[[Bruno Gollini]]"
                "|powers1=Giulio\n*[[Burrow]]|powers2=Bruno}}")
        battle = build_record(page("X", text), "battles", WIKIS["en"])
        annotate_links(battle, {}, {"Izuku Midoriya": "characters", "Giulio Gandini": "characters",
                                    "Bruno Gollini": "characters", "Burrow": "quirks"})
        complete_participants(battle, {})
        people = sorted((p["side"], p["text"], p["links"][0]["target"]) for p in battle["participants"])
        self.assertEqual(people, [(1, "Giulio", "Giulio Gandini"), (1, "Izuku Midoriya", "Izuku Midoriya"),
                                  (2, "Bruno", "Bruno Gollini")])


class LanguageLinkTests(unittest.TestCase):
    def test_pairs_from_both_sides(self):
        ru = {"quirks": [{"title": "Распад", "langlinks": {"en": "Decay"}}],
              "characters": [{"title": "Аксер", "langlinks": {}}]}
        en = {"quirks": [{"title": "Decay", "langlinks": {"ru": "Распад"}}],
              "characters": [{"title": "Axer", "langlinks": {"ru": "Аксер"}}]}
        pairs = link_languages(ru, en)
        self.assertEqual({(p["ru"], p["en"]) for p in pairs}, {("Распад", "Decay"), ("Аксер", "Axer")})
        self.assertTrue(all(p["ru_collected"] and p["en_collected"] for p in pairs))


if __name__ == "__main__":
    unittest.main()
