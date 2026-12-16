#!/usr/bin/env python3
"""Q7: Какие танки могут пробить Танк Б в уязвимую точку («хищники» Б).
Поиск всех входящих связей canPenetrate к конкретному танку.
"""
import os
from rdflib import Graph, Namespace

BASE = "http://www.semanticweb.org/hp/ontologies/2026/10/Tank_Blitz_Ontology#"
TB = Namespace(BASE)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILLED = os.path.join(BASE_DIR, "ontology", "Tank_Blitz_Ontology_filled.ttl")

VICTIM = ("usa-T110E3")  # «116-F3»

g = Graph()
g.parse(FILLED, format="turtle")


def tank_exists(key):
    res = g.query(
        "ASK { ?tank a ?type . FILTER(?tank = ?key) }",
        initBindings={"key": TB[key]}
    )
    return bool(res)


# ---- Валидация ----
if not tank_exists(VICTIM):
    print(f"Ошибка: танк '{VICTIM}' не найден в онтологии.")
    exit(1)

query = """
PREFIX tb: <http://www.semanticweb.org/hp/ontologies/2026/10/Tank_Blitz_Ontology#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?predator ?predatorName WHERE {
    ?predator tb:canPenetrate ?victim .
    ?predator rdfs:label ?predatorName .
}
ORDER BY ?predatorName
"""

res = g.query(query, initBindings={"victim": TB[VICTIM]})
rows = [tuple(str(x) for x in row) for row in res]

print("=== СЫРОЙ ОТВЕТ (rdflib) ===")
print(rows)
print()
print("=== ИНТЕРПРЕТАЦИЯ ===")
print(f"Q7. Хищники {VICTIM} (могут пробить его уязвимую точку):")
if rows:
    for iri, name in rows:
        print(f"  - {name} ({iri})")
    print(f"\nВсего хищников: {len(rows)}")
else:
    print("  (нет хищников)")
