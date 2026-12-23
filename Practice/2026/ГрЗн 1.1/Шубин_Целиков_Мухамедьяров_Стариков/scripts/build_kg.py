"""Строит ABox графа знаний Civilization VI из игровых XML-таблиц.

Запуск:  python scripts/build_kg.py
Вход:    data/civ6-base/*.xml  (базовая игра, github.com/mrobaczyk/civ6, папка Base/)
Выход:   ontology/civ6-data.ttl — только экземпляры (RDF, Turtle)
         ../ontology/civ6.owl               — схема + экземпляры в RDF/XML (то, что открываем в Protégé)
"""
import re
from decimal import Decimal
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from rdflib import RDF, RDFS, XSD, Graph, Literal, Namespace, OWL, URIRef
from rdflib.compare import to_canonical_graph

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "civ6-base"
OUT = ROOT / "ontology"
OWL_FILE = ROOT / "ontology" / "civ6.owl"

CIV = Namespace("https://civ6-kg.example/ontology#")
RES = Namespace("https://civ6-kg.example/resource/")

# Профиль советника в игре -> тип победы, которому объект помогает
ADVISOR_TO_VICTORY = {
    "ADVISOR_TECHNOLOGY": "VICTORY_TECHNOLOGY",
    "ADVISOR_CULTURE": "VICTORY_CULTURE",
    "ADVISOR_RELIGIOUS": "VICTORY_RELIGIOUS",
    "ADVISOR_CONQUEST": "VICTORY_CONQUEST",
}
PLAYABLE_VICTORIES = {"VICTORY_TECHNOLOGY", "VICTORY_CULTURE", "VICTORY_RELIGIOUS", "VICTORY_CONQUEST"}


# ---------------------------------------------------------------- чтение XML
def rows(file_name, table):
    """Строки таблицы: и <Row A="x"/>, и <Row><A>x</A></Row>."""
    root = ET.parse(DATA / file_name).getroot()
    result = []
    for section in root.iter(table):
        for row in section.findall("Row"):
            values = dict(row.attrib)
            for child in row:
                values[child.tag] = (child.text or "").strip()
            result.append(values)
    return result


def load_ru_text():
    """LOC_* -> русская строка (первая падежная форма, без иконок)."""
    text = {}
    root = ET.parse(DATA / "Vanilla_ru_RU.xml").getroot()
    for node in root.iter():
        tag = node.attrib.get("Tag")
        body = node.find("Text")
        if tag and body is not None and body.text:
            text[tag] = body.text
    return text


RU = load_ru_text()


def ru(loc_key, short=True):
    value = RU.get(loc_key)
    if not value:
        return None
    if short:
        value = value.split("|")[0]
    value = re.sub(r"\[ICON_(\w+)\]", "", value)
    value = re.sub(r"\[NEWLINE\]", " ", value)
    value = re.sub(r"\[[^\]]*\]", "", value)
    return re.sub(r"\s+", " ", value).strip()


def en_label(game_id):
    """TECH_ROCKETRY -> 'Rocketry' (запасная английская метка)."""
    parts = game_id.split("_")[1:]
    return " ".join(p.capitalize() for p in parts)


# ---------------------------------------------------------------- граф
g = Graph()
g.bind("civ", CIV)
g.bind("res", RES)


def node(game_id):
    return RES[game_id]


def entity(game_id, cls, name_key=None, desc_key=None):
    s = node(game_id)
    g.add((s, RDF.type, cls))
    g.add((s, CIV.gameId, Literal(game_id)))
    g.add((s, RDFS.label, Literal(en_label(game_id), lang="en")))
    name = ru(name_key) if name_key else None
    if name:
        g.add((s, RDFS.label, Literal(name, lang="ru")))
    desc = ru(desc_key, short=False) if desc_key else None
    if desc:
        g.add((s, RDFS.comment, Literal(desc, lang="ru")))
    return s


# Числовые поля таблиц игры -> свойства-данные онтологии
NUMERIC = {"Cost": CIV.cost, "Maintenance": CIV.maintenance, "Housing": CIV.housing,
           "Combat": CIV.combatStrength, "RangedCombat": CIV.rangedStrength, "BaseMoves": CIV.movement}


def add_cost(s, row):
    for column, prop in NUMERIC.items():
        if row.get(column) and int(row[column]) != 0:
            g.add((s, prop, Literal(int(row[column]), datatype=XSD.integer)))


def add_victory_profile(s, row):
    victory = ADVISOR_TO_VICTORY.get(row.get("AdvisorType", ""))
    if victory:
        g.add((s, CIV.supportsVictory, node(victory)))


bonus_counter = 0


def add_bonus(source, yield_type, amount, target=None, percent=False):
    global bonus_counter
    bonus_counter += 1
    b = RES[f"BONUS_{bonus_counter:04d}"]
    g.add((b, RDF.type, CIV.Bonus))
    g.add((source, CIV.providesBonus, b))
    g.add((b, CIV.bonusYield, node(yield_type)))
    lex = str(Decimal(amount))  # каноническая запись xsd:decimal («1.0»), одинаковая в Turtle и RDF/XML
    g.add((b, CIV.bonusAmount, Literal(lex if "." in lex else lex + ".0", datatype=XSD.decimal)))
    g.add((b, CIV.isPercent, Literal(percent)))
    if target:
        g.add((b, CIV.bonusTarget, node(target)))
    return b


# --- Эпохи, доходы, победы
for r in rows("Eras.xml", "Eras"):
    s = entity(r["EraType"], CIV.Era, r.get("Name"))
    g.add((s, CIV.eraIndex, Literal(int(r["ChronologyIndex"]), datatype=XSD.integer)))

for r in rows("Yields.xml", "Yields"):
    entity(r["YieldType"], CIV.YieldType, r.get("Name"))

for r in rows("Victories.xml", "Victories"):
    if r["VictoryType"] in PLAYABLE_VICTORIES:
        entity(r["VictoryType"], CIV.VictoryType, r.get("Name"))

# --- Технологии и институты
for r in rows("Technologies.xml", "Technologies"):
    s = entity(r["TechnologyType"], CIV.Technology, r.get("Name"), r.get("Description"))
    add_cost(s, r)
    g.add((s, CIV.belongsToEra, node(r["EraType"])))
for r in rows("Technologies.xml", "TechnologyPrereqs"):
    g.add((node(r["Technology"]), CIV.prerequisiteTech, node(r["PrereqTech"])))

for r in rows("Civics.xml", "Civics"):
    s = entity(r["CivicType"], CIV.Civic, r.get("Name"), r.get("Description"))
    add_cost(s, r)
    g.add((s, CIV.belongsToEra, node(r["EraType"])))
for r in rows("Civics.xml", "CivicPrereqs"):
    g.add((node(r["Civic"]), CIV.prerequisiteCivic, node(r["PrereqCivic"])))


def add_unlocks(s, r):
    if r.get("PrereqTech"):
        g.add((s, CIV.unlockedBy, node(r["PrereqTech"])))
    if r.get("PrereqCivic"):
        g.add((s, CIV.unlockedBy, node(r["PrereqCivic"])))


# --- Признаки (traits) уникальных объектов -> цивилизация
playable_civs = {
    r["CivilizationType"]
    for r in rows("Civilizations.xml", "Civilizations")
    if r.get("StartingCivilizationLevelType") == "CIVILIZATION_LEVEL_FULL_CIV"
}
trait_to_civ = {}
for r in rows("Civilizations.xml", "CivilizationTraits"):
    if r["CivilizationType"] in playable_civs:
        trait_to_civ[r["TraitType"]] = r["CivilizationType"]
civ_leaders = [r for r in rows("Civilizations.xml", "CivilizationLeaders") if r["CivilizationType"] in playable_civs]
leader_to_civ = {r["LeaderType"]: r["CivilizationType"] for r in civ_leaders}
for r in rows("Leaders.xml", "LeaderTraits"):
    if r["LeaderType"] in leader_to_civ:
        trait_to_civ[r["TraitType"]] = leader_to_civ[r["LeaderType"]]


def add_unique(s, r):
    civ = trait_to_civ.get(r.get("TraitType", ""))
    if civ:
        g.add((node(civ), CIV.hasUniqueElement, s))
        g.add((s, CIV.isUniqueTo, node(civ)))


# --- Районы
for r in rows("Districts.xml", "Districts"):
    if r.get("InternalOnly", "").lower() == "true":  # служебные объекты игры (например, DISTRICT_WONDER)
        continue
    s = entity(r["DistrictType"], CIV.District, r.get("Name"), r.get("Description"))
    add_cost(s, r)
    add_unlocks(s, r)
    add_victory_profile(s, r)
    add_unique(s, r)
for r in rows("Districts.xml", "DistrictReplaces"):
    g.add((node(r["CivUniqueDistrictType"]), CIV.replaces, node(r["ReplacesDistrictType"])))

# --- Здания
for r in rows("Buildings.xml", "Buildings"):
    if r.get("InternalOnly", "").lower() == "true":  # служебные «здания-ракеты» для анимации запуска
        continue
    cls = CIV.Wonder if r.get("IsWonder", "").lower() == "true" else CIV.Building
    s = entity(r["BuildingType"], cls, r.get("Name"), r.get("Description"))
    add_cost(s, r)
    add_unlocks(s, r)
    add_victory_profile(s, r)
    add_unique(s, r)
    if r.get("PrereqDistrict"):
        g.add((s, CIV.requiresDistrict, node(r["PrereqDistrict"])))
for r in rows("Buildings.xml", "BuildingPrereqs"):
    g.add((node(r["Building"]), CIV.requiresBuilding, node(r["PrereqBuilding"])))
for r in rows("Buildings.xml", "BuildingReplaces"):
    g.add((node(r["CivUniqueBuildingType"]), CIV.replaces, node(r["ReplacesBuildingType"])))
for r in rows("Buildings.xml", "Building_YieldChanges"):
    add_bonus(node(r["BuildingType"]), r["YieldType"], r["YieldChange"])

# --- Юниты
for r in rows("Units.xml", "Units"):
    trait = r.get("TraitType", "")
    if "BARBARIAN" in trait:
        continue
    s = entity(r["UnitType"], CIV.Unit, r.get("Name"), r.get("Description"))
    add_cost(s, r)
    add_unlocks(s, r)
    add_victory_profile(s, r)
    add_unique(s, r)
for r in rows("Units.xml", "UnitReplaces"):
    g.add((node(r["CivUniqueUnitType"]), CIV.replaces, node(r["ReplacesUnitType"])))

# --- Проекты
for r in rows("Projects.xml", "Projects"):
    space = r.get("SpaceRace", "").lower() == "true"
    s = entity(r["ProjectType"], CIV.SpaceRaceProject if space else CIV.Project,
               r.get("ShortName") or r.get("Name"), r.get("Description"))
    add_cost(s, r)
    add_unlocks(s, r)
    if r.get("PrereqDistrict"):
        g.add((s, CIV.requiresDistrict, node(r["PrereqDistrict"])))
    if space:
        g.add((s, CIV.contributesTo, node("VICTORY_TECHNOLOGY")))
for r in rows("Projects.xml", "ProjectPrereqs"):
    g.add((node(r["ProjectType"]), CIV.requiresProject, node(r["PrereqProjectType"])))

# --- Правительства, слоты, курсы
for r in rows("Policies.xml", "GovernmentSlots"):
    s = entity(r["GovernmentSlotType"], CIV.PolicySlotType, r.get("Name"))
    g.add((s, CIV.allowsAnyPolicy, Literal(r.get("AllowsAnyPolicy", "").lower() == "true")))

for r in rows("Governments.xml", "Governments"):
    s = entity(r["GovernmentType"], CIV.Government, r.get("Name"), r.get("InherentBonusDesc"))
    add_unlocks(s, r)
for r in rows("Governments.xml", "Government_SlotCounts"):
    a = RES[f"{r['GovernmentType']}__{r['GovernmentSlotType']}"]
    g.add((a, RDF.type, CIV.SlotAllocation))
    g.add((node(r["GovernmentType"]), CIV.hasSlotAllocation, a))
    g.add((a, CIV.allocatedSlotType, node(r["GovernmentSlotType"])))
    g.add((a, CIV.numSlots, Literal(int(r["NumSlots"]), datatype=XSD.integer)))

for r in rows("Policies.xml", "Policies"):
    s = entity(r["PolicyType"], CIV.PolicyCard, r.get("Name"), r.get("Description"))
    add_unlocks(s, r)
    g.add((s, CIV.slotType, node(r["GovernmentSlotType"])))

# Бонусы курсов: курс -> модификатор -> аргументы (YieldType, Amount, BuildingType...)
mod_types = {r["ModifierId"]: r.get("ModifierType", "") for r in rows("Policies.xml", "Modifiers")}
mod_args = {}
for r in rows("Policies.xml", "ModifierArguments"):
    mod_args.setdefault(r["ModifierId"], {})[r["Name"]] = r["Value"]
for r in rows("Policies.xml", "PolicyModifiers"):
    args = mod_args.get(r["ModifierId"], {})
    yield_type = args.get("YieldType")
    if not yield_type or "," in yield_type:
        continue
    amount = args.get("Amount") or args.get("Percent")
    if not amount or "," in amount:
        continue
    target = args.get("BuildingType") or args.get("DistrictType")
    # *_YIELD_MODIFIER в игре означает процентную надбавку, *_YIELD_CHANGE — абсолютную
    percent = "Percent" in args or mod_types.get(r["ModifierId"], "").endswith("YIELD_MODIFIER")
    add_bonus(node(r["PolicyType"]), yield_type, amount, target, percent=percent)

# --- Цивилизации и лидеры
for r in rows("Civilizations.xml", "Civilizations"):
    if r["CivilizationType"] in playable_civs:
        entity(r["CivilizationType"], CIV.Civilization, r.get("Name"), r.get("Description"))
leader_names = {r["LeaderType"]: r.get("Name") for r in rows("Leaders.xml", "Leaders")}
for r in civ_leaders:
    entity(r["LeaderType"], CIV.Leader, leader_names.get(r["LeaderType"]))
    g.add((node(r["CivilizationType"]), CIV.hasLeader, node(r["LeaderType"])))

# Ссылки на объекты, которых нет в базовой игре (например, из DLC), не оставляем висячими
typed = set(g.subjects(RDF.type, None))
dangling = {o for s, p, o in g if isinstance(o, URIRef) and str(o).startswith(str(RES)) and o not in typed}
for o in dangling:
    g.remove((None, None, o))
if dangling:
    print(f"Удалены ссылки на {len(dangling)} отсутствующих объекта(ов): "
          + ", ".join(sorted(str(o).rsplit('/', 1)[-1] for o in dangling)), file=sys.stderr)

# ---------------------------------------------------------------- запись
data_ttl = OUT / "civ6-data.ttl"
g.add((URIRef("https://civ6-kg.example/data"), RDF.type, OWL.Ontology))
g.add((URIRef("https://civ6-kg.example/data"), OWL.imports, URIRef("https://civ6-kg.example/ontology")))
data_ttl.write_text(g.serialize(format="turtle"), encoding="utf-8", newline="\n")  # LF на любом ПК

full = Graph()
full.parse(OUT / "civ6-schema.ttl")
for t in g:
    if t[0] != URIRef("https://civ6-kg.example/data"):
        full.add(t)
# Детерминированный вывод: одинаковые входные данные -> побайтно одинаковый файл (чистые диффы в git)
canonical = Graph()
for t in to_canonical_graph(full):  # стабильные имена пустых узлов
    canonical.add(t)
canonical.bind("civ", CIV)
canonical.bind("res", RES)
xml = canonical.serialize(format="xml")
# rdflib пишет описания в произвольном порядке — сортируем блоки и строки внутри них
head, _, rest = xml.partition("\n>\n")
blocks, current = [], []
for line in rest.splitlines(keepends=True):
    if line.startswith("</rdf:RDF>"):
        break
    current.append(line)
    if line.startswith("  </rdf:Description>") or (line.startswith("  <rdf:Description") and line.rstrip().endswith("/>")):
        blocks.append(current[0] + "".join(sorted(current[1:-1])) + current[-1] if len(current) > 1 else current[0])
        current = []
assert not current, "неожиданный формат RDF/XML"
OWL_FILE.write_text(head + "\n>\n" + "".join(sorted(blocks)) + "</rdf:RDF>\n", encoding="utf-8", newline="\n")

print(f"Троек в файле данных (со служебной шапкой): {len(g)}; всего с онтологией: {len(full)}")
for cls in ["Technology", "Civic", "District", "Building", "Wonder", "Unit", "Project",
            "PolicyCard", "Government", "Civilization", "Leader", "Bonus"]:
    print(f"  {cls}: {len(set(g.subjects(RDF.type, CIV[cls])))}")
