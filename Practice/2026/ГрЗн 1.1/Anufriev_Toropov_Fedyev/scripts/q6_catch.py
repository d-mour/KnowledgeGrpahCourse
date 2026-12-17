#!/usr/bin/env python3
"""Q6: Может ли Танк А догнать Танк Б, если Б начнёт отступать назад?
Условие: topSpeedForward А > topSpeedBackward Б.
"""
import os
from rdflib import Graph, Namespace

BASE = "http://www.semanticweb.org/hp/ontologies/2026/10/Tank_Blitz_Ontology#"
TB = Namespace(BASE)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILLED = os.path.join(BASE_DIR, "ontology", "Tank_Blitz_Ontology_filled.ttl")

TANK_A = "usa-T110E4"
TANK_B = "china-Ch52_WZ_122_6_F3"

g = Graph()
g.parse(FILLED, format="turtle")


def tank_exists(key):
    res = g.query(
        "ASK { ?tank a ?type . FILTER(?tank = ?key) }",
        initBindings={"key": TB[key]}
    )
    return bool(res)


# ---- Валидация ----
if not tank_exists(TANK_A):
    print(f"Ошибка: танк '{TANK_A}' не найден в онтологии.")
    exit(1)
if not tank_exists(TANK_B):
    print(f"Ошибка: танк '{TANK_B}' не найден в онтологии.")
    exit(1)

query = """
PREFIX tb: <http://www.semanticweb.org/hp/ontologies/2026/10/Tank_Blitz_Ontology#>
ASK {
    ?tankA tb:hasChassis ?chA .
    ?chA tb:topSpeedForward ?vA .
    ?tankB tb:hasChassis ?chB .
    ?chB tb:topSpeedBackward ?vB .
    FILTER (?vA > ?vB)
}
"""

res = g.query(query, initBindings={"tankA": TB[TANK_A], "tankB": TB[TANK_B]})
raw = bool(res)

print("=== СЫРОЙ ОТВЕТ (rdflib) ===")
print(raw)
print()
print("=== ИНТЕРПРЕТАЦИЯ ===")
print("Q6. Сможет ли А догнать отступающего Б?")
print("Ответ:", "Да" if raw else "Нет")
