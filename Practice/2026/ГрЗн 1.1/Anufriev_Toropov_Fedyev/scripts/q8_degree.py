#!/usr/bin/env python3
"""Q8: У какого танка больше всего исходящих связей «может пробить» +
«может закрутить» (базовая метрика эффективности / Degree Centrality).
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
SELECT ?tank ?tankName (COUNT(DISTINCT ?target) AS ?degree) WHERE {
    ?tank rdfs:label ?tankName .
    { ?tank tb:canPenetrate ?target } UNION { ?tank tb:canOutturn ?target }
}
GROUP BY ?tank ?tankName
ORDER BY DESC(?degree)
LIMIT 10
"""

res = g.query(query)
rows = [tuple(str(x) for x in row) for row in res]

print("=== СЫРОЙ ОТВЕТ (rdflib) ===")
print(rows)
print()
print("=== ИНТЕРПРЕТАЦИЯ ===")
print("Q8. Топ-10 по исходящей степени (canPenetrate + canOutturn):")
if rows:
    print("  Танк | Ключ | Исходящих связей")
    print("  " + "-" * 45)
    for iri, name, deg in rows:
        print(f"  {name} | {iri} | {deg}")
else:
    print("  (нет данных)")
