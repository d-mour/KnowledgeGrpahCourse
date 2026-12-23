"""Валидация RDF-данных графа SHACL-контурами (лекция 4, «Валидация»).

Запуск:  python -X utf8 scripts/validation/validate_shacl.py              — проверить данные
         python -X utf8 scripts/validation/validate_shacl.py --selftest   — плюс убедиться, что контуры ловят ошибки
Проверяет ontology/civ6.owl (схема + данные) по правилам scripts/validation/civ6-shapes.ttl.
"""
import sys
from pathlib import Path

from pyshacl import validate
from rdflib import XSD, Graph, Literal, Namespace, RDFS, URIRef

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent  # корень проекта

data = Graph().parse(ROOT / "ontology" / "civ6.owl", format="xml")
shapes = Graph().parse(HERE / "civ6-shapes.ttl", format="turtle")

conforms, report, text = validate(data, shacl_graph=shapes, inference="rdfs", advanced=True)
n_shapes = len(set(shapes.subjects(object=URIRef("http://www.w3.org/ns/shacl#NodeShape"))))
print(f"SHACL: контуров {n_shapes}, триплетов данных {len(data)}")
print("Данные соответствуют контурам: " + ("да" if conforms else "НЕТ"))
if not conforms:
    print(text[:4000])

if "--selftest" in sys.argv:
    # Подкладываем заведомые ошибки — каждая должна быть поймана
    C = Namespace("https://civ6-kg.example/ontology#")
    R = Namespace("https://civ6-kg.example/resource/")
    broken = {
        "у технологии вторая эпоха": lambda g: g.add((R.TECH_ROCKETRY, C.belongsToEra, R.ERA_ANCIENT)),
        "у здания нет русской метки": lambda g: g.remove((R.BUILDING_LIBRARY, RDFS.label, Literal("Библиотека", lang="ru"))),
        "курс без открывающего института": lambda g: g.remove((R.POLICY_RATIONALISM, C.unlockedBy, None)),
        "бонус без типа дохода": lambda g: g.remove((R.BONUS_0001, C.bonusYield, None)),
        "проект космической гонки не в Космопорте": lambda g: g.remove((R.PROJECT_LAUNCH_MOON_LANDING, C.requiresDistrict, None)),
        "отрицательная стоимость": lambda g: (g.remove((R.UNIT_WARRIOR, C.cost, None)),
                                              g.add((R.UNIT_WARRIOR, C.cost, Literal(-5, datatype=XSD.integer)))),
        "заменяет стандартный, но не уникален": lambda g: g.remove((R.BUILDING_MADRASA, C.isUniqueTo, None)),
    }
    for name, mutate in broken.items():
        g = Graph()
        for t in data:
            g.add(t)
        mutate(g)
        ok, _, _ = validate(g, shacl_graph=shapes, inference="rdfs", advanced=True)
        print(("  поймано:   " if not ok else "  ПРОПУЩЕНО: ") + name)
        conforms = conforms and not ok

sys.exit(0 if conforms else 1)
