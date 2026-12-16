#!/usr/bin/env python3
"""Краткая карточка танка: характеристики, пробитие, урон, скорость, броня.
Параметр: MY_TANK — ключ танка из TanksData/tanks.json.
"""
import os
from rdflib import Graph, Namespace

BASE = "http://www.semanticweb.org/hp/ontologies/2026/10/Tank_Blitz_Ontology#"
TB = Namespace(BASE)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILLED = os.path.join(BASE_DIR, "ontology", "Tank_Blitz_Ontology_filled.ttl")

MY_TANK = "china-Ch44_114_SP2"  # «114 SP2» — поменяйте на свой

g = Graph()
g.parse(FILLED, format="turtle")


def tank_exists(key):
    res = g.query(
        "ASK { ?tank a ?type . FILTER(?tank = ?key) }",
        initBindings={"key": TB[key]}
    )
    return bool(res)


# ---- Валидация ----
if not tank_exists(MY_TANK):
    print(f"Ошибка: танк '{MY_TANK}' не найден в онтологии.")
    exit(1)

query = """
PREFIX tb: <http://www.semanticweb.org/hp/ontologies/2026/10/Tank_Blitz_Ontology#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?name ?nation ?tier ?hp ?dmg ?pen ?penAPCR ?reload ?spdFwd ?spdBwd
       ?hullRot ?turretSpeed ?armorMin WHERE {
    ?tank rdfs:label ?name ;
          tb:hasNation ?nation ; tb:hasTier ?tier ; tb:hitPoints ?hp ;
          tb:hasGun ?gun ; tb:hasChassis ?ch ; tb:hasArmor ?arm .
    ?gun tb:damageAP ?dmg ; tb:penetrationAP ?pen ; tb:penetrationAPCR ?penAPCR ;
         tb:reloadTime ?reload .
    ?ch tb:topSpeedForward ?spdFwd ; tb:topSpeedBackward ?spdBwd ;
        tb:hullTraverseSpeed ?hullRot .
    ?arm tb:thickness ?armorMin .
    OPTIONAL { ?tank tb:hasTurret ?tur . ?tur tb:turretTraverseSpeed ?turretSpeed . }
    FILTER(?tank = ?tankFilter)
}
"""

res = g.query(query, initBindings={"tankFilter": TB[MY_TANK]})
rows = [tuple(str(x) for x in row) for row in res]

print("=== СЫРОЙ ОТВЕТ (rdflib) ===")
print(rows)
print()
print("=== ИНТЕРПРЕТАЦИЯ ===")
print(f"Карточка танка: {MY_TANK}")
if rows:
    (name, nation, tier, hp, dmg, pen, pen_apcr, rld, spd_fwd, spd_bwd,
     hull_rot, tur_spd, arm_min) = rows[0]
    print(f"  Название: {name}")
    print(f"  Нация: {nation}, уровень: {tier}")
    print(f"  Прочность: {hp} HP")
    print(f"  Урон (AP): {dmg}, пробитие AP: {pen} мм, APCR: {pen_apcr} мм")
    print(f"  Перезарядка: {rld} с")
    print(f"  Скорость вперёд/назад: {spd_fwd}/{spd_bwd} км/ч")
    print(f"  Поворот корпуса/башни: {hull_rot}" +
          (f"/{tur_spd} град/с" if tur_spd != "None" else "/— град/с"))
    print(f"  Минимальная броня (уязвимая точка): {arm_min} мм")
else:
    print("  (данные о танке не найдены)")
