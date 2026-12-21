"""
Онтология (OWL) и граф знаний (RDF) скинов CS2.

Вход:  cs2_skins.csv (результат cs2_skins_dataset.py) + каталог ByMykel/CSGO-API.
Выход: cs2_ontology.ttl        — только схема (классы и свойства), открывается в Protégé
       cs2_knowledge_graph.ttl — схема + все предметы, скины, оружие, коллекции, кейсы
       cs2_sample.owl          — схема + небольшая выборка (RDF/XML) для визуальных
                                 редакторов: Ontodia/Ontosphere, WebVOWL

Запуск:  pip install rdflib
         python cs2_build_graph.py [--csv cs2_skins.csv] [--no-sample]
"""
import argparse
import csv
import json
import re
import sys
import urllib.request

from rdflib import Graph, Literal, Namespace, OWL, RDF, RDFS, XSD

from cs2_skins_dataset import parse_name  # тот же разбор названий, что и в датасете

CATALOG_URL = "https://raw.githubusercontent.com/ByMykel/CSGO-API/main/public/api/en/skins.json"
CS2 = Namespace("http://example.org/cs2#")

ONTOLOGY_TTL = """
@prefix cs2:  <http://example.org/cs2#> .
@prefix owl:  <http://www.w3.org/2002/07/owl#> .
@prefix rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .

<http://example.org/cs2> a owl:Ontology ;
    rdfs:label "Онтология скинов CS2"@ru, "CS2 skins ontology"@en ;
    rdfs:comment "Предметы рынка CS2: скин, оружие, редкость, износ, качество, фаза, коллекция, кейс, цена."@ru .

# ---------- Классы ----------
cs2:Item a owl:Class ; rdfs:label "Предмет на рынке"@ru, "Market item"@en ;
    rdfs:comment "Конкретный продаваемый предмет: скин + износ + качество (+ фаза). Соответствует market_hash_name."@ru .
cs2:Skin a owl:Class ; rdfs:label "Скин"@ru, "Skin"@en ;
    rdfs:comment "Раскраска на конкретном оружии, например AK-47 | Redline."@ru .

cs2:Weapon a owl:Class ; rdfs:label "Оружие / снаряжение"@ru, "Weapon"@en .
cs2:Rifle     a owl:Class ; rdfs:subClassOf cs2:Weapon ; rdfs:label "Винтовка"@ru, "Rifle"@en .
cs2:Pistol    a owl:Class ; rdfs:subClassOf cs2:Weapon ; rdfs:label "Пистолет"@ru, "Pistol"@en .
cs2:SMG       a owl:Class ; rdfs:subClassOf cs2:Weapon ; rdfs:label "Пистолет-пулемёт"@ru, "SMG"@en .
cs2:Heavy     a owl:Class ; rdfs:subClassOf cs2:Weapon ; rdfs:label "Тяжёлое оружие"@ru, "Heavy"@en .
cs2:Knife     a owl:Class ; rdfs:subClassOf cs2:Weapon ; rdfs:label "Нож"@ru, "Knife"@en .
cs2:Gloves    a owl:Class ; rdfs:subClassOf cs2:Weapon ; rdfs:label "Перчатки"@ru, "Gloves"@en .
cs2:Equipment a owl:Class ; rdfs:subClassOf cs2:Weapon ; rdfs:label "Снаряжение"@ru, "Equipment"@en .
[] a owl:AllDisjointClasses ; owl:members ( cs2:Rifle cs2:Pistol cs2:SMG cs2:Heavy cs2:Knife cs2:Gloves cs2:Equipment ) .

cs2:Collection a owl:Class ; rdfs:label "Коллекция"@ru, "Collection"@en .
cs2:Container a owl:Class ; rdfs:label "Контейнер"@ru, "Container"@en ;
    rdfs:comment "То, из чего выпадает скин: кейс, сувенирный набор, терминал."@ru .
cs2:Case            a owl:Class ; rdfs:subClassOf cs2:Container ; rdfs:label "Кейс"@ru, "Case"@en .
cs2:SouvenirPackage a owl:Class ; rdfs:subClassOf cs2:Container ; rdfs:label "Сувенирный набор"@ru, "Souvenir package"@en .
cs2:Terminal        a owl:Class ; rdfs:subClassOf cs2:Container ; rdfs:label "Терминал"@ru, "Terminal"@en .
[] a owl:AllDisjointClasses ; owl:members ( cs2:Case cs2:SouvenirPackage cs2:Terminal ) .

cs2:Rarity  a owl:Class ; rdfs:label "Редкость"@ru, "Rarity"@en ;
    owl:equivalentClass [ a owl:Class ; owl:oneOf ( cs2:ConsumerGrade cs2:IndustrialGrade cs2:MilSpecGrade
        cs2:Restricted cs2:Classified cs2:Covert cs2:Extraordinary cs2:Contraband ) ] .
cs2:Wear    a owl:Class ; rdfs:label "Износ"@ru, "Wear"@en ;
    owl:equivalentClass [ a owl:Class ; owl:oneOf ( cs2:FactoryNew cs2:MinimalWear cs2:FieldTested cs2:WellWorn cs2:BattleScarred ) ] .
cs2:Quality a owl:Class ; rdfs:label "Качество"@ru, "Quality"@en ;
    owl:equivalentClass [ a owl:Class ; owl:oneOf ( cs2:Normal cs2:StatTrak cs2:Souvenir ) ] .
cs2:Phase   a owl:Class ; rdfs:label "Фаза"@ru, "Phase"@en ;
    rdfs:comment "Фаза Doppler / Gamma Doppler."@ru .

[] a owl:AllDisjointClasses ; owl:members ( cs2:Item cs2:Skin cs2:Weapon cs2:Collection cs2:Container
    cs2:Rarity cs2:Wear cs2:Quality cs2:Phase ) .

# ---------- Объектные свойства ----------
cs2:ofSkin a owl:ObjectProperty, owl:FunctionalProperty ; rdfs:domain cs2:Item ; rdfs:range cs2:Skin ;
    rdfs:label "скин"@ru ; owl:inverseOf cs2:hasItem .
cs2:hasItem a owl:ObjectProperty ; rdfs:label "предмет на рынке"@ru .
cs2:hasWear a owl:ObjectProperty, owl:FunctionalProperty ; rdfs:domain cs2:Item ; rdfs:range cs2:Wear ; rdfs:label "износ"@ru .
cs2:hasQuality a owl:ObjectProperty, owl:FunctionalProperty ; rdfs:domain cs2:Item ; rdfs:range cs2:Quality ; rdfs:label "качество"@ru .
cs2:hasPhase a owl:ObjectProperty, owl:FunctionalProperty ; rdfs:domain cs2:Item ; rdfs:range cs2:Phase ; rdfs:label "фаза"@ru .

cs2:ofWeapon a owl:ObjectProperty, owl:FunctionalProperty ; rdfs:domain cs2:Skin ; rdfs:range cs2:Weapon ;
    rdfs:label "оружие"@ru ; owl:inverseOf cs2:hasSkin .
cs2:hasSkin a owl:ObjectProperty ; rdfs:label "скин"@ru .
cs2:hasRarity a owl:ObjectProperty, owl:FunctionalProperty ; rdfs:domain cs2:Skin ; rdfs:range cs2:Rarity ; rdfs:label "редкость"@ru .
cs2:inCollection a owl:ObjectProperty ; rdfs:domain cs2:Skin ; rdfs:range cs2:Collection ;
    rdfs:label "входит в коллекцию"@ru ; owl:inverseOf cs2:containsSkin .
cs2:containsSkin a owl:ObjectProperty ; rdfs:label "содержит скин"@ru .
cs2:droppedFrom a owl:ObjectProperty ; rdfs:domain cs2:Skin ; rdfs:range cs2:Container ;
    rdfs:label "выпадает из"@ru ; owl:inverseOf cs2:dropsSkin .
cs2:dropsSkin a owl:ObjectProperty ; rdfs:label "даёт скин"@ru .
cs2:itemInCollection a owl:ObjectProperty ; rdfs:domain cs2:Item ; rdfs:range cs2:Collection ;
    rdfs:label "предмет из коллекции"@ru ;
    rdfs:comment "Выводится ризонером: предмет → его скин → коллекция скина."@ru ;
    owl:propertyChainAxiom ( cs2:ofSkin cs2:inCollection ) .
cs2:moreRareThan a owl:ObjectProperty, owl:TransitiveProperty ; rdfs:domain cs2:Rarity ; rdfs:range cs2:Rarity ;
    rdfs:label "реже, чем"@ru ;
    rdfs:comment "Транзитивное: заданы только соседние ступени, остальные пары выводит ризонер."@ru .

# ---------- Свойства-данные ----------
cs2:price a owl:DatatypeProperty, owl:FunctionalProperty ; rdfs:domain cs2:Item ; rdfs:range xsd:decimal ;
    rdfs:label "цена, USD"@ru ; rdfs:comment "Минимальная цена среди лотов на момент выгрузки."@ru .
cs2:marketHashName a owl:DatatypeProperty ; rdfs:domain cs2:Item ; rdfs:range xsd:string ; rdfs:label "рыночное название"@ru .
cs2:priceSource a owl:DatatypeProperty ; rdfs:domain cs2:Item ; rdfs:range xsd:string ; rdfs:label "источник цены"@ru .
cs2:minFloat a owl:DatatypeProperty ; rdfs:range xsd:decimal ; rdfs:label "мин. флоат"@ru ;
    rdfs:comment "У скина — нижняя граница флоата раскраски, у износа — нижняя граница диапазона."@ru .
cs2:maxFloat a owl:DatatypeProperty ; rdfs:range xsd:decimal ; rdfs:label "макс. флоат"@ru .
cs2:rarityRank a owl:DatatypeProperty ; rdfs:domain cs2:Rarity ; rdfs:range xsd:integer ;
    rdfs:label "ранг редкости"@ru ; rdfs:comment "1 — самая частая, 8 — самая редкая."@ru .
cs2:rarityColor a owl:DatatypeProperty ; rdfs:domain cs2:Rarity ; rdfs:range xsd:string ; rdfs:label "цвет редкости"@ru .
cs2:wearCode a owl:DatatypeProperty ; rdfs:domain cs2:Wear ; rdfs:range xsd:string ; rdfs:label "код износа"@ru .
cs2:isStatTrak a owl:DatatypeProperty, owl:FunctionalProperty ; rdfs:domain cs2:Item ; rdfs:range xsd:boolean ; rdfs:label "StatTrak"@ru .
cs2:isSouvenir a owl:DatatypeProperty, owl:FunctionalProperty ; rdfs:domain cs2:Item ; rdfs:range xsd:boolean ; rdfs:label "сувенир"@ru .
cs2:finishName a owl:DatatypeProperty ; rdfs:domain cs2:Skin ; rdfs:range xsd:string ; rdfs:label "название раскраски"@ru .

# ---------- Перечисления ----------
cs2:ConsumerGrade    a cs2:Rarity ; rdfs:label "Consumer Grade" ;   cs2:rarityRank 1 ; cs2:rarityColor "#b0c3d9" .
cs2:IndustrialGrade  a cs2:Rarity ; rdfs:label "Industrial Grade" ; cs2:rarityRank 2 ; cs2:rarityColor "#5e98d9" ;
    cs2:moreRareThan cs2:ConsumerGrade .
cs2:MilSpecGrade     a cs2:Rarity ; rdfs:label "Mil-Spec Grade" ;   cs2:rarityRank 3 ; cs2:rarityColor "#4b69ff" ;
    cs2:moreRareThan cs2:IndustrialGrade .
cs2:Restricted       a cs2:Rarity ; rdfs:label "Restricted" ;       cs2:rarityRank 4 ; cs2:rarityColor "#8847ff" ;
    cs2:moreRareThan cs2:MilSpecGrade .
cs2:Classified       a cs2:Rarity ; rdfs:label "Classified" ;       cs2:rarityRank 5 ; cs2:rarityColor "#d32ce6" ;
    cs2:moreRareThan cs2:Restricted .
cs2:Covert           a cs2:Rarity ; rdfs:label "Covert" ;           cs2:rarityRank 6 ; cs2:rarityColor "#eb4b4b" ;
    cs2:moreRareThan cs2:Classified .
cs2:Extraordinary    a cs2:Rarity ; rdfs:label "Extraordinary" ;    cs2:rarityRank 7 ; cs2:rarityColor "#eb4b4b" ;
    cs2:moreRareThan cs2:Covert .
cs2:Contraband       a cs2:Rarity ; rdfs:label "Contraband" ;       cs2:rarityRank 8 ; cs2:rarityColor "#e4ae39" ;
    cs2:moreRareThan cs2:Extraordinary .
[] a owl:AllDifferent ; owl:distinctMembers ( cs2:ConsumerGrade cs2:IndustrialGrade cs2:MilSpecGrade
    cs2:Restricted cs2:Classified cs2:Covert cs2:Extraordinary cs2:Contraband ) .

cs2:FactoryNew    a cs2:Wear ; rdfs:label "Factory New" ;    cs2:minFloat 0.00 ; cs2:maxFloat 0.07 ; cs2:wearCode "FN" .
cs2:MinimalWear   a cs2:Wear ; rdfs:label "Minimal Wear" ;   cs2:minFloat 0.07 ; cs2:maxFloat 0.15 ; cs2:wearCode "MW" .
cs2:FieldTested   a cs2:Wear ; rdfs:label "Field-Tested" ;   cs2:minFloat 0.15 ; cs2:maxFloat 0.38 ; cs2:wearCode "FT" .
cs2:WellWorn      a cs2:Wear ; rdfs:label "Well-Worn" ;      cs2:minFloat 0.38 ; cs2:maxFloat 0.45 ; cs2:wearCode "WW" .
cs2:BattleScarred a cs2:Wear ; rdfs:label "Battle-Scarred" ; cs2:minFloat 0.45 ; cs2:maxFloat 1.00 ; cs2:wearCode "BS" .
[] a owl:AllDifferent ; owl:distinctMembers ( cs2:FactoryNew cs2:MinimalWear cs2:FieldTested cs2:WellWorn cs2:BattleScarred ) .

cs2:Normal   a cs2:Quality ; rdfs:label "Обычный"@ru, "Normal"@en .
cs2:StatTrak a cs2:Quality ; rdfs:label "StatTrak™" .
cs2:Souvenir a cs2:Quality ; rdfs:label "Souvenir" .
[] a owl:AllDifferent ; owl:distinctMembers ( cs2:Normal cs2:StatTrak cs2:Souvenir ) .

cs2:Phase1 a cs2:Phase ; rdfs:label "Phase 1" .
cs2:Phase2 a cs2:Phase ; rdfs:label "Phase 2" .
cs2:Phase3 a cs2:Phase ; rdfs:label "Phase 3" .
cs2:Phase4 a cs2:Phase ; rdfs:label "Phase 4" .
cs2:Ruby        a cs2:Phase ; rdfs:label "Ruby" .
cs2:Sapphire    a cs2:Phase ; rdfs:label "Sapphire" .
cs2:BlackPearl  a cs2:Phase ; rdfs:label "Black Pearl" .
cs2:Emerald     a cs2:Phase ; rdfs:label "Emerald" .
"""

RARITY = {"Consumer Grade": "ConsumerGrade", "Industrial Grade": "IndustrialGrade",
          "Mil-Spec Grade": "MilSpecGrade", "Restricted": "Restricted", "Classified": "Classified",
          "Covert": "Covert", "Extraordinary": "Extraordinary", "Contraband": "Contraband"}
WEAR = {"Factory New": "FactoryNew", "Minimal Wear": "MinimalWear", "Field-Tested": "FieldTested",
        "Well-Worn": "WellWorn", "Battle-Scarred": "BattleScarred"}
PHASE = {"Phase 1": "Phase1", "Phase 2": "Phase2", "Phase 3": "Phase3", "Phase 4": "Phase4",
         "Ruby": "Ruby", "Sapphire": "Sapphire", "Black Pearl": "BlackPearl", "Emerald": "Emerald"}
CATEGORY = {"Rifles": "Rifle", "Pistols": "Pistol", "SMGs": "SMG", "Heavy": "Heavy",
            "Knives": "Knife", "Gloves": "Gloves", "Equipment": "Equipment"}
NOTES = {"M4A4 | Howl": "Изъят из Huntsman Weapon Case, редкость Contraband; контейнера и коллекции нет."}


def slug(text):
    text = text.replace("★", "").replace("™", "").lower()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


class Uris:
    """Уникальные URI: при совпадении slug добавляется номер."""
    def __init__(self):
        self.by_key, self.used = {}, set()

    def get(self, prefix, key):
        if (prefix, key) not in self.by_key:
            base = f"{prefix}_{slug(key)}"
            uri, n = base, 2
            while uri in self.used:
                uri, n = f"{base}_{n}", n + 1
            self.used.add(uri)
            self.by_key[(prefix, key)] = CS2[uri]
        return self.by_key[(prefix, key)]


def declare_individuals(g):
    """Явно помечаем экземпляры как owl:NamedIndividual — так их видят Protégé, WebVOWL и ризонеры."""
    for s, o in list(g.subject_objects(RDF.type)):
        if str(o).startswith(str(CS2)):
            g.add((s, RDF.type, OWL.NamedIndividual))
    return g


def container_class(name):
    if "Souvenir Package" in name:
        return CS2.SouvenirPackage
    if "Terminal" in name:
        return CS2.Terminal
    return CS2.Case


def load_catalog(path_or_url):
    if path_or_url.startswith("http"):
        req = urllib.request.Request(path_or_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=300) as r:
            skins = json.loads(r.read().decode("utf-8"))
    else:
        skins = json.load(open(path_or_url, encoding="utf-8"))
    cat = {}
    for c in skins:  # фазы допплеров в каталоге — отдельные записи, сливаем
        e = cat.setdefault(c["name"], {"weapon": c["weapon"]["name"], "category": c["category"]["name"],
                                       "rarity": c["rarity"]["name"], "min_float": c.get("min_float"),
                                       "max_float": c.get("max_float"), "collections": [], "crates": []})
        e["collections"] += [x["name"] for x in c.get("collections") or [] if x["name"] not in e["collections"]]
        e["crates"] += [x["name"] for x in c.get("crates") or [] if x["name"] not in e["crates"]]
    return cat


SAMPLE_SKINS = ["AK-47 | Redline", "AWP | Dragon Lore", "M4A4 | Howl", "★ Karambit | Doppler",
                "★ Sport Gloves | Vice", "★ Butterfly Knife | Lore", "Desert Eagle | Printstream"]


def build(csv_path, catalog, only_skins=None):
    g = Graph()
    g.parse(data=ONTOLOGY_TTL, format="turtle")
    g.bind("cs2", CS2)
    uris, missing = Uris(), set()

    with open(csv_path, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    for r in rows:
        name = r["name"]
        wear, st, sv, weapon, skin, phase, key = parse_name(name)
        if only_skins is not None and key not in only_skins:
            continue
        c = catalog.get(key)
        if c is None:
            missing.add(key)
            continue

        # Оружие
        w = uris.get("weapon", c["weapon"])
        g.add((w, RDF.type, CS2[CATEGORY.get(c["category"], "Weapon")]))
        g.add((w, RDFS.label, Literal(c["weapon"])))

        # Скин
        s = uris.get("skin", key)
        if (s, RDF.type, CS2.Skin) not in g:
            g.add((s, RDF.type, CS2.Skin))
            g.add((s, RDFS.label, Literal(key if skin else f"{key} (Vanilla)")))
            g.add((s, CS2.ofWeapon, w))
            g.add((s, CS2.hasRarity, CS2[RARITY[c["rarity"]]]))
            if skin:
                g.add((s, CS2.finishName, Literal(skin)))
            for fld, prop in (("min_float", CS2.minFloat), ("max_float", CS2.maxFloat)):
                if c[fld] is not None:
                    g.add((s, prop, Literal(str(c[fld]), datatype=XSD.decimal)))
            for col in c["collections"]:
                cu = uris.get("collection", col)
                g.add((cu, RDF.type, CS2.Collection))
                g.add((cu, RDFS.label, Literal(col)))
                g.add((s, CS2.inCollection, cu))
            for crate in c["crates"]:
                ku = uris.get("container", crate)
                g.add((ku, RDF.type, container_class(crate)))
                g.add((ku, RDFS.label, Literal(crate)))
                g.add((s, CS2.droppedFrom, ku))
            if key in NOTES:
                g.add((s, RDFS.comment, Literal(NOTES[key], lang="ru")))

        # Предмет на рынке
        i = uris.get("item", name)
        g.add((i, RDF.type, CS2.Item))
        g.add((i, RDFS.label, Literal(name)))
        g.add((i, CS2.marketHashName, Literal(name)))
        g.add((i, CS2.ofSkin, s))
        g.add((i, CS2.hasQuality, CS2.StatTrak if st else CS2.Souvenir if sv else CS2.Normal))
        g.add((i, CS2.isStatTrak, Literal(st)))
        g.add((i, CS2.isSouvenir, Literal(sv)))
        if wear:
            g.add((i, CS2.hasWear, CS2[WEAR[wear]]))
        if phase:
            g.add((i, CS2.hasPhase, CS2[PHASE[phase]]))
        g.add((i, CS2.price, Literal(r["price"], datatype=XSD.decimal)))
        g.add((i, CS2.priceSource, Literal(r.get("source") or "lis-skins")))

    declare_individuals(g)
    if missing:
        print(f"Нет в каталоге, пропущено скинов: {len(missing)}: {sorted(missing)[:10]}", file=sys.stderr)
    return g


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="cs2_skins.csv")
    ap.add_argument("--catalog", default=CATALOG_URL)
    ap.add_argument("--out", default=".")
    ap.add_argument("--no-sample", action="store_true", help="не делать cs2_sample.owl")
    args = ap.parse_args()

    onto = declare_individuals(Graph().parse(data=ONTOLOGY_TTL, format="turtle"))
    onto.bind("cs2", CS2)
    onto.serialize(f"{args.out}/cs2_ontology.ttl", format="turtle")

    catalog = load_catalog(args.catalog)
    g = build(args.csv, catalog)
    g.serialize(f"{args.out}/cs2_knowledge_graph.ttl", format="turtle")
    print(f"Готово: cs2_ontology.ttl ({len(onto)} триплетов), cs2_knowledge_graph.ttl ({len(g)} триплетов)")

    if not args.no_sample:
        sample = build(args.csv, catalog, only_skins=set(SAMPLE_SKINS))
        sample.serialize(f"{args.out}/cs2_sample.owl", format="xml")
        print(f"Готово: cs2_sample.owl ({len(sample)} триплетов, {len(SAMPLE_SKINS)} скинов)")


if __name__ == "__main__":
    main()
