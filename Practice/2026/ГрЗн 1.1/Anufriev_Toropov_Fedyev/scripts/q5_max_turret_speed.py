#!/usr/bin/env python3
"""Q5: У какого танка из базы самая высокая скорость поворота башни?
"""
import os
from rdflib import Graph, Namespace

BASE = "http://www.semanticweb.org/hp/ontologies/2026/10/Tank_Blitz_Ontology#"
TB = Namespace(BASE)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILLED = os.path.join(BASE_DIR, "ontology", "Tank_Blitz_Ontology_filled.ttl")

g = Graph()
g.parse(FILLED, format="turtle")

query = """
PREFIX tb: <http://www.semanticweb.org/hp/ontologies/2026/10/Tank_Blitz_Ontology#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?tank ?tankName ?turretSpeed WHERE {
    ?tank tb:hasTurret ?turret .
    ?turret tb:turretTraverseSpeed ?turretSpeed .
    ?tank rdfs:label ?tankName .
}
ORDER BY DESC(?turretSpeed)
LIMIT 1
"""

res = g.query(query)
rows = [tuple(str(x) for x in row) for row in res]

print("=== СЫРОЙ ОТВЕТ (rdflib) ===")
print(rows)
print()
print("=== ИНТЕРПРЕТАЦИЯ ===")
print("Q5. Танк с самой высокой скоростью поворота башни:")
if rows:
    iri, name, speed = rows[0]
    print(f"  {name} ({iri}) — {speed} град/с")
else:
    print("  (нет данных — в онтологии нет танков с башней)")
