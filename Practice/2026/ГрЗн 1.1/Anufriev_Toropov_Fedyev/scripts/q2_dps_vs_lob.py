#!/usr/bin/env python3
"""Q2 (сложный): Эффективный урон в секунду (DPS) Танка А по лбу Танка Б.
Если penetrationAP А >= лобовая броня Б, то DPS = damageAP / reloadTime,
иначе DPS = 0 (не может пробить лоб).
"""
import os
from rdflib import Graph, Namespace

BASE = "http://www.semanticweb.org/hp/ontologies/2026/10/Tank_Blitz_Ontology#"
TB = Namespace(BASE)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILLED = os.path.join(BASE_DIR, "ontology", "Tank_Blitz_Ontology_filled.ttl")

TANK_A = "germany-E-100"   # «E 100»
TANK_B = "ussr-Object268"  # «Объект 268»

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
SELECT ?damageAP ?reloadTime ?penetrationAP ?lobArmor WHERE {
    ?tankA tb:hasGun ?gunA .
    ?gunA tb:damageAP ?damageAP .
    ?gunA tb:reloadTime ?reloadTime .
    ?gunA tb:penetrationAP ?penetrationAP .
    ?tankB tb:hasArmor ?armorB .
    ?armorB tb:thickness ?lobArmor .
    FILTER(?penetrationAP >= ?lobArmor)
}
"""

res = g.query(query, initBindings={"tankA": TB[TANK_A], "tankB": TB[TANK_B]})
rows = [tuple(str(x) for x in row) for row in res]

print("=== СЫРОЙ ОТВЕТ (rdflib) ===")
print(rows)
print()
print("=== ИНТЕРПРЕТАЦИЯ ===")
print("Q2. Эффективный урон в секунду (DPS) А по лбу Б:")
if rows:
    dmg, rld, pen, lob = map(float, rows[0])
    dps = dmg / rld
    print(f"  damageAP орудия А: {dmg} урона/выстрел")
    print(f"  reloadTime орудия А: {rld} с")
    print(f"  penetrationAP орудия А: {pen} мм")
    print(f"  лобовая броня Б: {lob} мм")
    print(f"  Пробитие лба: {'Да' if pen >= lob else 'Нет'}")
    print(f"  DPS = {dmg} / {rld} = {dps:.2f} урона/секунду")
else:
    # Проверяем, есть ли хотя бы данные о характеристиках, чтобы объяснить почему 0
    probe = """
    PREFIX tb: <http://www.semanticweb.org/hp/ontologies/2026/10/Tank_Blitz_Ontology#>
    SELECT ?penetrationAP ?lobArmor WHERE {
        ?tankA tb:hasGun ?gunA .
        ?gunA tb:penetrationAP ?penetrationAP .
        ?tankB tb:hasArmor ?armorB .
        ?armorB tb:thickness ?lobArmor .
    }
    """
    probe_res = g.query(probe, initBindings={"tankA": TB[TANK_A], "tankB": TB[TANK_B]})
    probe_rows = [tuple(str(x) for x in row) for row in probe_res]
    if probe_rows:
        pen, lob = map(float, probe_rows[0])
        print(f"  penetrationAP орудия А: {pen} мм")
        print(f"  лобовая броня Б: {lob} мм")
        print(f"  Пробитие лба: НЕТ ({pen} < {lob})")
        print(f"  DPS = 0 (не может пробить лоб Б)")
    else:
        print("  Данные о характеристиках не найдены.")
