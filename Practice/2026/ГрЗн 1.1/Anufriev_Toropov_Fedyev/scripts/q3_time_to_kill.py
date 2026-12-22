#!/usr/bin/env python3
"""Q3: Сколько времени потребуется Танку А, чтобы уничтожить Танк Б,
если они стреляют друг в друга без промахов (урон наносит только А по Б).
shots = ceil(hitPointsБ / damageAPА), time = shots * reloadTimeА.
"""
import math
import os
from rdflib import Graph, Namespace

BASE = "http://www.semanticweb.org/hp/ontologies/2026/10/Tank_Blitz_Ontology#"
TB = Namespace(BASE)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILLED = os.path.join(BASE_DIR, "ontology", "Tank_Blitz_Ontology_filled.ttl")

TANK_A = "ussr-R132_T100LT"
TANK_B = "germany-Maus"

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
SELECT ?hp ?damageAP ?reloadTime WHERE {
    ?tankA tb:hasGun ?gunA .
    ?gunA tb:damageAP ?damageAP .
    ?gunA tb:reloadTime ?reloadTime .
    ?tankB tb:hitPoints ?hp .
    ?gunA tb:penetrationAP ?penetrationAP .
    ?tankB tb:hasArmor ?armorB .
    ?armorB tb:thickness ?thickness .
    FILTER (?penetrationAP >= ?thickness)
}
"""

res = g.query(query, initBindings={"tankA": TB[TANK_A], "tankB": TB[TANK_B]})
rows = [tuple(str(x) for x in row) for row in res]

print("=== СЫРОЙ ОТВЕТ (rdflib) ===")
print(rows)
print()
print("=== ИНТЕРПРЕТАЦИЯ ===")
print("Q3. Время уничтожения Б танком А:")
if rows:
    hp, dmg, rld = map(float, rows[0])
    shots = math.ceil(hp / dmg)
    tsec = shots * rld
    print(f"  hitPoints жертвы: {hp} HP")
    print(f"  damageAP атакующего: {dmg} урона/выстрел")
    print(f"  reloadTime атакующего: {rld} с")
    print(f"  требуется выстрелов: {shots}")
    print(f"  время до уничтожения: {tsec} секунд (shots × reload)")
else:
    print("  Пробития нет — А не сможет уничтожить Б.")
