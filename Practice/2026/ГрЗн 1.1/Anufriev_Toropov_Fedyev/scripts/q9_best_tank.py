#!/usr/bin/env python3
"""Q9: «Самый крутой танк» — наибольшее количество танков, которым он угрожает
(isThreatTo: пробитие уязвимой точки и не хуже по урону и прочности, строго лучше хотя бы по одному).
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
SELECT ?tank ?tankName (COUNT(DISTINCT ?victim) AS ?dominated) WHERE {
    ?tank rdfs:label ?tankName .
    { ?tank tb:isThreatTo ?victim }
}
GROUP BY ?tank ?tankName
ORDER BY DESC(?dominated)
LIMIT 10
"""

res = g.query(query)
rows = [tuple(str(x) for x in row) for row in res]

print("=== СЫРОЙ ОТВЕТ (rdflib) ===")
print(rows)
print()
print("=== ИНТЕРПРЕТАЦИЯ ===")
print("Q9. Топ-10 «самых крутых» танков (по количеству превосходящих):")
if rows:
    print("  Танк | Ключ | Превосходит танков")
    print("  " + "-" * 45)
    for iri, name, cnt in rows:
        print(f"  {name} | {iri} | {cnt}")
else:
    print("  (нет данных)")
