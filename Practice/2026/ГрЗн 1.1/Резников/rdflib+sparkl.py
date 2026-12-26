from rdflib import *

g = Graph()
ontology_file = "valheim-ontology-sviaz1.rdf"
g.parse(ontology_file, format="xml")
print(f"Онтология загружена,количество триплетов:{len(g)}")

VAL = Namespace("http://www.semanticweb.org/zigge/ontologies/2026/10/valheim-ontology#")

prefixes = """
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX val: <http://www.semanticweb.org/zigge/ontologies/2026/10/valheim-ontology#>
"""

def short_name(uri):
    return str(uri).split('#')[-1]

print("="*50)
print("Комп вопросы:")
print("="*50)

query_1 = prefixes + """
SELECT ?material
WHERE {
  val:IronSword_1 val:requiresMaterial ?material .
}
"""
print("\n 1.Какие материалы нужны для Железного меча?")
for row in g.query(query_1):
    print(f"  - {short_name(row.material)}")

query_2 = prefixes + """
SELECT ?ore
WHERE {
  val:Silver_1 val:isSmeltedFrom ?ore .
}
"""
print("\n 2.Какое сырье нужно для крафта Серебра?")
for row in g.query(query_2):
    print(f"  - {short_name(row.ore)}")

query_3 = prefixes + """
SELECT ?ingredient
WHERE {
  val:Bronze_1 val:isCraftedFrom ?ingredient .
}
"""
print("\n 3.Какие ингредиенты нужны для крафта Бронзы?")
for row in g.query(query_3):
    print(f"  - {short_name(row.ingredient)}")

query_4 = prefixes + """
SELECT ?item
WHERE {
  ?item a val:ProgressLockedItem .
}
"""
print("\n 4.Предметы заблокированные прогрессией:")
for row in g.query(query_4):
    print(f"  - {short_name(row.item)}")

query_5 = prefixes + """
SELECT ?item
WHERE {
  ?item a val:EndgameItem .
}
"""
print("\n 5.Предметы для которых не требуется убийство боссов:")
for row in g.query(query_5):
    print(f"  - {short_name(row.item)}")

query_6 = prefixes + """
SELECT ?item
WHERE {
  ?item a val:StationLockedItem .
}
"""
print("\n 6.Предметы, заблокированные станцией крафта:")
for row in g.query(query_6):
    print(f"  - {short_name(row.item)}")

query_7 = prefixes + """
SELECT ?raw ?key
WHERE {
  ?raw a val:RawMaterial .
  ?raw val:requiresKeyItem ?key .
}
"""
print("\n 7.Какое сырье требуюет ключевой предмет?")
for row in g.query(query_7):
    print(f"  - {short_name(row.raw)} требует {short_name(row.key)}")

query_8 = prefixes + """
SELECT ?weapon
WHERE {
  ?weapon a val:Weapon .
  ?weapon val:requiresMaterial ?mat .
  ?mat val:isSmeltedFrom ?raw .
  ?raw val:requiresKeyItem ?key .
  ?key ^val:dropsItem val:Bonemass_1 .
}
"""
print("\n 8.Какое оружие зависит от босса масса костей?")
for row in g.query(query_8):
    print(f"  - {short_name(row.weapon)}")
    
print("="*50)
print("Доп вопросы")
print("="*50)

query_extra_1 = prefixes + """
SELECT ?boss
WHERE {
  ?boss val:dropsItem val:Wishbone_1 .
}
"""
print("\n 1.С какого босса падает дужка?")
for row in g.query(query_extra_1):
    print(f"  - {short_name(row.boss)}")


query_extra_2 = prefixes + """
SELECT DISTINCT ?type
WHERE {
  ?weapon a ?type .
  ?type rdfs:subClassOf val:Weapon .
}
"""
print("\n 2.Какие типы оружия есть в онтологии?")
for row in g.query(query_extra_2):
    print(f"  - {short_name(row.type)}")
