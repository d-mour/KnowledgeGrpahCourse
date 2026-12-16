#!/usr/bin/env python3
"""Выгружает все названия танков из заполненной онтологии, сгруппированные по уровням.
Вывод: tank_names_by_tier.txt — список ключей и названий для выбора «любимого танка».
"""
import os
from rdflib import Graph, Namespace, RDF, RDFS

BASE = "http://www.semanticweb.org/hp/ontologies/2026/10/Tank_Blitz_Ontology#"
TB = Namespace(BASE)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILLED = os.path.join(BASE_DIR, "ontology", "Tank_Blitz_Ontology_filled.ttl")
OUT_FILE = os.path.join(BASE_DIR, "output", "tank_names_by_tier.txt")

g = Graph()
g.parse(FILLED, format="turtle")

# Собираем все индивид-танки с их уровнем и названием
tanks_by_tier = {}
for tank, tier, name in g.query(
    """
    PREFIX tb: <http://www.semanticweb.org/hp/ontologies/2026/10/Tank_Blitz_Ontology#>
    PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
    SELECT ?tank ?tier ?name WHERE {
        ?tank a ?class .
        ?tank tb:hasTier ?tier .
        ?tank rdfs:label ?name .
        FILTER(?class = tb:Heavy_Tank || ?class = tb:Medium_Tank ||
               ?class = tb:Light_Tank || ?class = tb:Anti_Tank)
    }
    """
):
    tank_key = str(tank).replace(str(BASE), "")
    tier = int(tier)
    name = str(name)
    tanks_by_tier.setdefault(tier, []).append((tank_key, name))

# Сортировка: по уровням, внутри уровня — по названию
lines = []
lines.append("=" * 70)
lines.append(" СПИСОК ТАНКОВ ИЗ ОНТОЛОГИИ ПО УРОВНЯМ")
lines.append(" (ключ как в онтологии | отображаемое название)")
lines.append("=" * 70)
lines.append("")

total = 0
for tier in sorted(tanks_by_tier.keys()):
    items = sorted(tanks_by_tier[tier], key=lambda x: x[1])
    lines.append(f"--- Уровень {tier} ({len(items)} танков) ---")
    for tank_key, name in items:
        lines.append(f"  {tank_key:55s} | {name}")
    total += len(items)
    lines.append("")

lines.append("-" * 70)
lines.append(f"Всего танков: {total}")
lines.append("Используйте ключ (первая колонка) для подстановки в скрипты Q1–Q10.")

with open(OUT_FILE, "w", encoding="utf-8") as f:
    f.write("\n".join(lines))

print(f"Готово: {OUT_FILE} ({total} танков, уровни 1–10)")
