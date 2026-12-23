import json
import re
from rdflib import Graph, Namespace, Literal, URIRef
from itertools import combinations, product
from rdflib.namespace import RDF, OWL, RDFS, XSD

g = Graph()
g.parse("Ontology_MarvelRivalsBase.rdf", format="xml")
NS = Namespace("http://www.semanticweb.org/eviljellyfish/ontologies/2026/11/untitled-ontology-16#")

def create_uri(prefix: str, value: str) -> URIRef:
    clean = re.sub(r'[^a-zA-Z0-9_]', '_', value.strip())
    clean = re.sub(r'_+', '_', clean).strip('_')
    return NS[f"{prefix}_{clean}"]

vanguardHeroes = []
duelistHeroes = []
strategistHeroes = []

with open("../rawdata/json/vanguard.json", "r", encoding="utf-8") as v:
    vanguard = json.load(v)

with open("../rawdata/json/duelist.json", "r", encoding="utf-8") as d:
    duelist = json.load(d)

with open("../rawdata/json/strategist.json", "r", encoding="utf-8") as s:
    strategist = json.load(s)

for hero in vanguard:
    vanguardHeroes.append(hero.get("heroName"))

for hero in duelist:
    duelistHeroes.append(hero.get("heroName"))

for hero in strategist:
    strategistHeroes.append(hero.get("heroName"))

pairs1 = combinations(vanguardHeroes, 2)
pairs2 = combinations(duelistHeroes, 2)
pairs3 = combinations(strategistHeroes, 2)

result = [
    p1 + p2 + p3
    for p1, p2, p3 in product(pairs1, pairs2, pairs3)
]

print(f"Всего комбинаций: {len(result)}\n")
# for item in result:
#     print(item)