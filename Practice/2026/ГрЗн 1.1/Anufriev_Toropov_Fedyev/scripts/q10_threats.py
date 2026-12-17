#!/usr/bin/env python3
"""Q10: Мой любимый танк — кого ему бояться?
Список танков, которые превосходят выбранный танк (обратный isThreatTo),
с разницей по характеристикам.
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
SELECT ?threat ?threatName
       ?tPen ?tDmg ?tHp ?tSpd
       ?mPen ?mDmg ?mHp ?mSpd WHERE {
    ?threat tb:isThreatTo ?me .
    ?threat rdfs:label ?threatName ;
            tb:hasGun ?tg ; tb:hasChassis ?tc ; tb:hitPoints ?tHp .
    ?tg tb:penetrationAP ?tPen ; tb:damageAP ?tDmg .
    ?tc tb:topSpeedForward ?tSpd .
    ?me tb:hasGun ?mg ; tb:hasChassis ?mc ; tb:hitPoints ?mHp .
    ?mg tb:penetrationAP ?mPen ; tb:damageAP ?mDmg .
    ?mc tb:topSpeedForward ?mSpd .
}
ORDER BY ?threatName
"""

res = g.query(query, initBindings={"me": TB[MY_TANK]})
rows = [tuple(str(x) for x in row) for row in res]

print("=== СЫРОЙ ОТВЕТ (rdflib) ===")
print(rows)
print()
print("=== ИНТЕРПРЕТАЦИЯ ===")
print(f"Q10. Кого стоит бояться {MY_TANK}:")
if rows:
    print("  Угрожающий танк | Пробитие (угроза/мой) | Урон (угроза/мой) | HP (угроза/мой) | Скорость вперёд (угроза/мой)")
    print("  " + "-" * 100)
    for t_iri, t_name, t_pen, t_dmg, t_hp, t_spd, m_pen, m_dmg, m_hp, m_spd in rows:
        print(f"  {t_name} ({t_iri}) | {t_pen}/{m_pen} мм | {t_dmg}/{m_dmg} | {t_hp}/{m_hp} | {t_spd}/{m_spd} км/ч")
else:
    print("  (нет танков, которые строго доминируют)")
