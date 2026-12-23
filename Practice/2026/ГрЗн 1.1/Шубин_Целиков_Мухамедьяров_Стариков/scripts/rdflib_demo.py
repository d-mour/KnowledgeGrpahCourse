"""Этап «rdflib»: работа с RDF-графом Civilization VI средствами rdflib (без SPARQL).

Запуск:  python -X utf8 scripts/rdflib_demo.py
Показывает: загрузку графа, статистику, навигацию по связям через API rdflib,
транзитивный обход, сериализацию фрагмента в Turtle и то, что Turtle и RDF/XML — один граф.
"""
from collections import Counter
from pathlib import Path

from rdflib import RDF, RDFS, Graph, Namespace
from rdflib.compare import to_isomorphic

ROOT = Path(__file__).resolve().parent.parent
CIV = Namespace("https://civ6-kg.example/ontology#")
RES = Namespace("https://civ6-kg.example/resource/")


def ru(g, node):
    """Русская метка объекта (rdfs:label@ru)."""
    return next((str(l) for l in g.objects(node, RDFS.label) if l.language == "ru"), str(node))


# 1. Загрузка: схема (TBox) и данные (ABox) записаны в Turtle
g = Graph()
g.parse(ROOT / "ontology" / "civ6-schema.ttl", format="turtle")
g.parse(ROOT / "ontology" / "civ6-data.ttl", format="turtle")
g.bind("civ", CIV)
g.bind("res", RES)
print(f"1. Граф загружен: {len(g)} триплетов, {len(set(g.subjects()))} разных субъектов")

# 2. Статистика: сколько объектов каждого класса
counts = Counter(o for s, o in g.subject_objects(RDF.type) if str(o).startswith(str(CIV)))
print("2. Экземпляров по классам:",
      ", ".join(f"{ru(g, c)} {n}" for c, n in counts.most_common(6)), "…")

# 3. Один объект: прямые связи через g.value / g.objects
rocketry = RES.TECH_ROCKETRY
print(f"3. {ru(g, rocketry)}: эпоха — {ru(g, g.value(rocketry, CIV.belongsToEra))}, "
      f"стоимость — {g.value(rocketry, CIV.cost)}, "
      f"требует — {', '.join(ru(g, t) for t in g.objects(rocketry, CIV.prerequisiteTech))}")

# 4. Обратная навигация: что открывает Ракетостроение (g.subjects)
print("4. Ракетостроение открывает:", ", ".join(ru(g, s) for s in g.subjects(CIV.unlockedBy, rocketry)))

# 5. Транзитивный обход: вся цепочка технологий до Космопорта (как CQ1, но без SPARQL)
start = g.value(RES.DISTRICT_SPACEPORT, CIV.unlockedBy)
chain = set(g.transitive_objects(start, CIV.prerequisiteTech))
print(f"5. Для Космопорта нужно {len(chain)} технологий (транзитивно по prerequisiteTech)")

# 6. N-арный узел: бонусы курса «Военная наука»
for bonus in g.objects(RES.POLICY_MILITARY_RESEARCH, CIV.providesBonus):
    print(f"6. Военная наука: +{g.value(bonus, CIV.bonusAmount)} "
          f"{ru(g, g.value(bonus, CIV.bonusYield))} → {ru(g, g.value(bonus, CIV.bonusTarget))}")

# 7. Сериализация фрагмента графа в Turtle
fragment = Graph()
fragment.bind("civ", CIV)
fragment.bind("res", RES)
for p, o in g.predicate_objects(RES.BUILDING_MADRASA):
    fragment.add((RES.BUILDING_MADRASA, p, o))
print("7. Фрагмент графа (Медресе) в Turtle:")
print(fragment.serialize(format="turtle").strip())

# 8. Один граф — разные синтаксисы: Turtle (схема + данные) = RDF/XML (civ6.owl)
owl = Graph().parse(ROOT / "ontology" / "civ6.owl", format="xml")
data_only = Graph()
for t in g:  # служебная «шапка» файла данных (owl:imports) в civ6.owl не переносится
    if str(t[0]) != "https://civ6-kg.example/data":
        data_only.add(t)
print("8. Turtle и RDF/XML описывают один и тот же граф:", to_isomorphic(data_only) == to_isomorphic(owl))
