#!/usr/bin/env python3
"""
Заполнение онтологии Tank Blitz данными из TanksData/tanks.json с помощью rdflib.

Что делает скрипт:
  1. Загружает базовую онтологию (Tank Blitz Ontology.rdf).
  2. Добавляет в онтологию новые свойства:
     - topSpeedBackward (шасси,	max. скорость назад)
     - hasNation, hasTier (танк)
     - canPenetrate, canOutturn, canCatch, isThreatTo (связи между танками - рёбра графа)
  3. Для каждого танка из tanks.json создаёт экземпляры Tank, Gun, Chassis, Turret, Armor
     и заполняет их характеристики.
  4. Материализует рёбра графа между всеми парами танков:
     - canPenetrate(A,B): пробитие А брони уязвимой зоны Б (минимальная броня Б)
     - canOutturn(A,B):   А может закрутить Б (угловая скорость А > суммарная доворотка Б)
     - canCatch(A,B):     А может догнать отступающего Б (vперед А > vназад Б)
     - isThreatTo(A,B):   А доминирует над Б (пробитие + урон + прочность, хотя бы строго лучше)
  5. Сохраняет заполненную онтологию в Turtle: Tank_Blitz_Ontology_filled.ttl
"""

import json
from rdflib import Graph, Namespace, RDF, RDFS, OWL, XSD, Literal

BASE = "http://www.semanticweb.org/hp/ontologies/2026/10/Tank_Blitz_Ontology#"
TB = Namespace(BASE)

ONTOLOGY_FILE = "Tank Blitz Ontology.rdf"
TANKS_FILE = "TanksData/tanks.json"
OUT_FILE_TTL = "ontology/Tank_Blitz_Ontology_filled.ttl"
OUT_FILE_RDF = "ontology/Tank_Blitz_Ontology_filled.rdf"

# Фильтр по уровню техники (None = все уровни, 10 = только 10-й уровень — легче для Protégé)
TIER_FILTER = 10

CLASS_MAP = {
    "heavyTank": TB.Heavy_Tank,
    "mediumTank": TB.Medium_Tank,
    "lightTank": TB.Light_Tank,
    "AT-SPG": TB.Anti_Tank,
}

# Тип перезарядки по типу орушка (gt)
MECH_MAP = {
    "autoloader": TB.Mechanic_Autoloader,
}
DEFAULT_MECH = TB.Mechanic_Cyclic


def to_number(v):
    """Число из JSON: целые -> int, остальные -> float."""
    if v is None:
        return None
    f = float(v)
    return int(f) if f.is_integer() else f


def declare_dataprop(g, prop, domain, range_):
    g.add((prop, RDF.type, OWL.DatatypeProperty))
    g.add((prop, RDFS.domain, domain))
    g.add((prop, RDFS.range, range_))


def declare_objectprop(g, prop, domain, range_):
    g.add((prop, RDF.type, OWL.ObjectProperty))
    g.add((prop, RDFS.domain, domain))
    g.add((prop, RDFS.range, range_))


def main():
    g = Graph()
    g.parse(ONTOLOGY_FILE, format="xml")
    print(f"Базовая онтология загружена: {len(g)} триплет")

    # ---- Новые свойства онтологии ----
    declare_dataprop(g, TB.topSpeedBackward, TB.Chassis, XSD.decimal)
    declare_dataprop(g, TB.hasNation, TB.Tank, XSD.string)
    declare_dataprop(g, TB.hasTier, TB.Tank, XSD.int)
    declare_objectprop(g, TB.canPenetrate, TB.Tank, TB.Tank)
    declare_objectprop(g, TB.canOutturn, TB.Tank, TB.Tank)  # «может закрутить»
    declare_objectprop(g, TB.canCatch, TB.Tank, TB.Tank)    # «может догнать отступающего»
    declare_objectprop(g, TB.isThreatTo, TB.Tank, TB.Tank)  # «представляет угрозу / лучше по характеристикам»

    # ---- Экземпляры из данных игры ----
    with open(TANKS_FILE, encoding="utf-8") as f:
        tanks = json.load(f)

    if TIER_FILTER is not None:
        tanks = [t for t in tanks if t.get("t") == TIER_FILTER]
        print(f"Фильтр уровня {TIER_FILTER}: осталось танков {len(tanks)}")

    for t in tanks:
        key = t["k"]
        tank = TB[key]
        chassis = TB[key + "_Chassis"]
        gun = TB[key + "_Gun"]
        turret = TB[key + "_Turret"]
        armor = TB[key + "_Armor"]

        # Tank
        g.add((tank, RDF.type, TB.Tank))
        g.add((tank, RDF.type, CLASS_MAP[t["c"]]))
        g.add((tank, RDFS.label, Literal(str(t["n"]), datatype=XSD.string)))
        g.add((tank, TB.hasNation, Literal(str(t["nat"]), datatype=XSD.string)))
        g.add((tank, TB.hasTier, Literal(int(t["t"]), datatype=XSD.int)))
        g.add((tank, TB.hitPoints, Literal(to_number(t["hp"]), datatype=XSD.int)))
        g.add((tank, TB.hasGun, gun))
        g.add((tank, TB.hasChassis, chassis))
        g.add((tank, TB.hasArmor, armor))
        if t.get("trav") is not None:
            g.add((tank, TB.hasTurret, turret))

        # Chassis
        g.add((chassis, RDF.type, TB.Chassis))
        g.add((chassis, TB.topSpeedForward, Literal(to_number(t["spd"]), datatype=XSD.decimal)))
        g.add((chassis, TB.topSpeedBackward, Literal(to_number(t["bspd"]), datatype=XSD.decimal)))
        g.add((chassis, TB.hullTraverseSpeed, Literal(to_number(t["rot"]), datatype=XSD.decimal)))
        g.add((chassis, TB.combatRadius, Literal(to_number(t["vr"]), datatype=XSD.decimal)))

        # Gun
        g.add((gun, RDF.type, TB.Gun))
        g.add((gun, TB.damageAP, Literal(to_number(t["dmg"]), datatype=XSD.int)))
        g.add((gun, TB.penetrationAP, Literal(to_number(t["pen"]), datatype=XSD.decimal)))
        if t.get("penP") is not None:
            g.add((gun, TB.penetrationAPCR, Literal(to_number(t["penP"]), datatype=XSD.decimal)))
        if t.get("penA") is not None:
            g.add((gun, TB.penetrationHE, Literal(to_number(t["penA"]), datatype=XSD.decimal)))
        g.add((gun, TB.reloadTime, Literal(to_number(t["rld"]), datatype=XSD.decimal)))
        g.add((gun, TB.hasReloadMechanic, MECH_MAP.get(t.get("gt"), DEFAULT_MECH)))

        # Armor: уязвимая точка = лобовая броня корпуса (arm[0])
        g.add((armor, RDF.type, TB.Armor))
        g.add((armor, TB.thickness, Literal(int(t["arm"][0]), datatype=XSD.int)))

        # Turret (если есть скорость поворота башни; у ПТ-САУ может отсутствовать)
        if t.get("trav") is not None:
            g.add((turret, RDF.type, TB.Turret))
            g.add((turret, TB.turretTraverseSpeed, Literal(to_number(t["trav"]), datatype=XSD.decimal)))

    print(f"Экземпляры созданы: {len(g)} триплет")

    # ---- Рёбра графа между всеми парами танков ----
    keys = [t["k"] for t in tanks]
    pen_ap = {t["k"]: float(t["pen"]) for t in tanks}
    dmg_ap = {t["k"]: float(t["dmg"]) for t in tanks}
    hp_v = {t["k"]: float(t["hp"]) for t in tanks}
    thick = {t["k"]: float(t["arm"][0]) for t in tanks}  # лобовая броня
    hull_rot = {t["k"]: float(t["rot"]) for t in tanks}
    tur_rot = {t["k"]: (float(t["trav"]) if t.get("trav") is not None else 0.0) for t in tanks}
    spd_fwd = {t["k"]: float(t["spd"]) for t in tanks}
    spd_bwd = {t["k"]: float(t["bspd"]) for t in tanks}

    edges = {"canPenetrate": set(), "canOutturn": set(), "canCatch": set(), "isThreatTo": set()}

    for a in keys:
        for b in keys:
            if a == b:
                continue
            # 1. Пробитие уязвимой точки основным снарядом (AP)
            if pen_ap[a] >= thick[b]:
                edges["canPenetrate"].add((a, b))
            # 2. Закручивание: угловая скорость А > суммарная доворотка Б
            if hull_rot[a] > hull_rot[b] + tur_rot[b]:
                edges["canOutturn"].add((a, b))
            # 3. Догоняемость отступающего: скорость вперёд А > назад Б
            if spd_fwd[a] > spd_bwd[b]:
                edges["canCatch"].add((a, b))
            # 4. Угроза: доминирование (пробитие слабого места Б и не хуже по урону и прочности,
            #    при чём строго лучше хотя бы по одному критерию)
            if (pen_ap[a] >= thick[b] and dmg_ap[a] >= dmg_ap[b] and hp_v[a] >= hp_v[b] and
                    (pen_ap[a] > thick[b] or dmg_ap[a] > dmg_ap[b] or hp_v[a] > hp_v[b])):
                edges["isThreatTo"].add((a, b))

    for rel, pairs in edges.items():
        for a, b in pairs:
            g.add((TB[a], TB[rel], TB[b]))
        print(f"{rel}: {len(pairs)} рёбер")

    # ---- Сохранение ----
    g.serialize(destination=OUT_FILE_TTL, format="turtle")
    g.serialize(destination=OUT_FILE_RDF, format="xml")
    print(f"\nСохранено: {OUT_FILE_TTL} (всего триплет: {len(g)})")
    print(f"Сохранено: {OUT_FILE_RDF} (всего триплет: {len(g)}) — формат RDF/XML, удобный для Protégé")


if __name__ == "__main__":
    main()
