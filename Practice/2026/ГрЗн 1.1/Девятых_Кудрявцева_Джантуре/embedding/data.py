# -*- coding: utf-8 -*-
"""Пункты 2-3 практикума: датасет (онтология mha.ttl) -> список триплетов.

Датасет — граф, собранный на этапе «Онтология» (build_ontology.py) из выгрузки вики.
«Строка датасета» здесь — одна сущность графа (персонаж, причуда, сражение, арка),
а критерий разбиения на обучающую и тестовую части — номер главы манги, с которой
начинается арка сражения (аналог даты матча в ноутбуке с футболом).
"""
from collections import Counter
from pathlib import Path

from rdflib import Graph, Namespace, RDF, RDFS

MHA = Namespace("http://example.org/mha#")
DEFAULT_TTL = Path(__file__).resolve().parent.parent / "ontology" / "mha.ttl"

# Объектные свойства, которые идут в граф для обучения эмбеддингов.
# Не берём: обратные дубли (previousStoryUnit, previousBattle — повтор next*),
# hasOccupation/hadOccupation — это «ответ» для кластеризации (герой/злодей),
# модель должна вывести его сама, как в ноутбуке континент не был связью графа.
STATIC_RELATIONS = [
    "possessesQuirk", "formerlyPossessedQuirk", "hasQuirkType", "hasQuirkRange",
    "memberOf", "memberOfTeam", "wasMemberOf", "hasStatus", "hasRelative",
    "debutArc", "partOfSaga", "nextStoryUnit",
]
# Свойства, связанные со сражением: попадают в граф только для обучающих сражений.
BATTLE_RELATIONS = ["participatesOnSide1", "participatesOnSide2", "wonBattle",
                    "occursInArc", "nextBattle", "concurrentWith"]

CUTOFF = 150   # 2.3: всё, что произошло до этой главы манги, — обучающая часть

# Известные персонажи — подписываются на рисунке кластеров.
FAMOUS = ["Char_Izuku_Midoriya", "Char_Toshinori_Yagi", "Char_Katsuki_Bakugo", "Char_Shoto_Todoroki",
          "Char_Enji_Todoroki", "Char_Tomura_Shigaraki", "Char_All_For_One", "Char_Dabi",
          "Char_Himiko_Toga", "Char_Shota_Aizawa", "Char_Keigo_Takami", "Char_Chizome_Akaguro",
          "Char_Kai_Chisaki"]

HERO_OCC ={"Occ_ProHero", "Occ_Hero", "Occ_Sidekick", "Occ_Student", "Occ_Teacher"}
VILLAIN_OCC = {"Occ_Villain"}


def load_graph(path=DEFAULT_TTL):
    """2.1. Датасет сохранён локально (ontology/mha.ttl) — читаем его."""
    g = Graph()
    g.parse(str(path), format="turtle")
    return g


def name(uri):
    """Короткое имя узла: http://example.org/mha#Char_Izuku_Midoriya -> Char_Izuku_Midoriya."""
    return str(uri).split("#")[-1]


def label(g, node):
    """Английское название узла (для вывода), иначе любое, иначе короткое имя."""
    uri = MHA[node] if isinstance(node, str) else node
    labels = list(g.objects(uri, RDFS.label))
    for lab in labels:
        if getattr(lab, "language", None) == "en":
            return str(lab)
    return str(labels[0]) if labels else name(uri)


def battle_table(g):
    """Таблица сражений: глава начала арки, участники сторон, победившая сторона.

    2.2: у сражения без арки (или у арки без номеров глав) глава неизвестна (null) —
    такие сражения отбрасываются, их мало.
    """
    rows, dropped = [], []
    for b in sorted(set(g.subjects(RDF.type, MHA.Battle))):
        chapters = [int(ch) for arc in g.objects(b, MHA.occursInArc)
                    for ch in g.objects(arc, MHA.firstChapter)]
        side1 = sorted(name(c) for c in g.subjects(MHA.participatesOnSide1, b))
        side2 = sorted(name(c) for c in g.subjects(MHA.participatesOnSide2, b))
        winners = {name(c) for c in g.subjects(MHA.wonBattle, b)}
        if winners & set(side1):
            winner_side = 1
        elif winners & set(side2):
            winner_side = 2
        else:
            winner_side = None
        row = {"battle": name(b), "chapter": min(chapters) if chapters else None,
               "side1": side1, "side2": side2, "winner_side": winner_side}
        (rows if chapters else dropped).append(row)
    return rows, dropped


def occupation_side(g):
    """Сторона персонажа по роду занятий: hero / villain (оба или ни одного — нет метки)."""
    sides = {}
    for c in set(g.subjects(RDF.type, MHA.Character)):
        occ = {name(o) for o in g.objects(c, MHA.hasOccupation)}
        is_hero, is_villain = bool(occ & HERO_OCC), bool(occ & VILLAIN_OCC)
        if is_hero != is_villain:
            sides[name(c)] = "hero" if is_hero else "villain"
    return sides


def characters(g):
    """Короткие имена всех персонажей графа."""
    return sorted(name(c) for c in g.subjects(RDF.type, MHA.Character))


def debut_chapter(g):
    """Глава дебюта персонажа (нужна для разбиения в классификации, п. 7.2)."""
    out = {}
    for c in set(g.subjects(RDF.type, MHA.Character)):
        chapters = [int(x) for x in g.objects(c, MHA.debutChapter)]
        if chapters:
            out[name(c)] = min(chapters)
    return out


def defeated_triples(battle):
    """Выводимая связь «победил»: победитель -> каждый участник противоположной стороны
    (то же, что SWRL-правило R4 в онтологии)."""
    if battle["winner_side"] is None:
        return []
    win, lose = ((battle["side1"], battle["side2"]) if battle["winner_side"] == 1
                 else (battle["side2"], battle["side1"]))
    return [(w, "defeated", l) for w in win for l in lose if w != l]


def build_triples(g, cutoff):
    """3.1. Формирование триплетов (подход, ориентированный на конкретный датасет).

    Для каждой сущности берём её связи с другими сущностями (3.1.1-3.1.2) и добавляем
    в общий список (3.1.3). Обучающая часть — сражения из арок, начавшихся до главы
    cutoff, и все «вневременные» факты (причуды, организации, родство);
    тестовая часть — более поздние сражения: их триплеты в граф не попадают.
    """
    battles, dropped = battle_table(g)
    train_b = {b["battle"] for b in battles if b["chapter"] < cutoff}
    test_b = {b["battle"] for b in battles if b["chapter"] >= cutoff}
    no_chapter = {b["battle"] for b in dropped}

    triples = []
    for rel in STATIC_RELATIONS:
        for s, o in g.subject_objects(MHA[rel]):
            triples.append((name(s), rel, name(o)))
    for rel in BATTLE_RELATIONS:
        for s, o in g.subject_objects(MHA[rel]):
            nodes = {name(s), name(o)}
            if nodes & (test_b | no_chapter):
                continue
            triples.append((name(s), rel, name(o)))
    for b in battles:
        if b["battle"] in train_b:
            triples.extend(defeated_triples(b))

    triples = sorted(set(triples))
    return {
        "triples": triples,
        "battles": battles,
        "dropped_battles": dropped,
        "train_battles": [b for b in battles if b["battle"] in train_b],
        "test_battles": [b for b in battles if b["battle"] in test_b],
    }


def test_defeated(kg_data):
    """Тестовые триплеты для п. 8: «победитель defeated побеждённый» из тестовых сражений.
    Пары, которые уже есть в обучении (те же персонажи встречались в раннем сражении),
    исключаются — иначе модель проверяли бы на том, что она уже видела."""
    seen = set(kg_data["triples"])
    every = {t for b in kg_data["test_battles"] for t in defeated_triples(b)}
    return sorted(every - seen), len(every & seen)


def split_no_unseen(triples, valid_share=0.1, seed=0):
    """4.1. Деление обучающих триплетов на train/valid так, чтобы каждый узел и каждое
    отношение из valid встречались в train (аналог train_test_split_no_unseen)."""
    import random
    rng = random.Random(seed)
    order = list(triples)
    rng.shuffle(order)
    ent_count = Counter()
    rel_count = Counter()
    for s, p, o in order:
        ent_count[s] += 1
        ent_count[o] += 1
        rel_count[p] += 1
    target = int(len(order) * valid_share)
    train, valid = [], []
    for s, p, o in order:
        can_move = (len(valid) < target and ent_count[s] > 1 and ent_count[o] > 1
                    and rel_count[p] > 1 and s != o)
        if can_move:
            valid.append((s, p, o))
            ent_count[s] -= 1
            ent_count[o] -= 1
            rel_count[p] -= 1
        else:
            train.append((s, p, o))
    return train, valid


def describe(triples):
    """Сводка по триплетам: число узлов, отношений и триплетов каждого отношения."""
    ents = {s for s, _, _ in triples} | {o for _, _, o in triples}
    rels = Counter(p for _, p, _ in triples)
    return {"triples": len(triples), "entities": len(ents), "relations": dict(rels.most_common())}
