import argparse, sys

PREFIXES = """PREFIX e33:  <http://example.org/e33#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX owl:  <http://www.w3.org/2002/07/owl#>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>
"""

CQS = [
("CQ1",
 "Какие враги имеют три или более уязвимостей к различным типам урона?",
 """SELECT ?enemyName
       (COUNT(DISTINCT ?element) AS ?weaknesses)
       (GROUP_CONCAT(DISTINCT STRAFTER(STR(?element), "#"); SEPARATOR=", ") AS ?elements)
WHERE {
  ?enemy e33:vulnerableTo ?element ;
         rdfs:label ?enemyName .
}
GROUP BY ?enemyName
HAVING (COUNT(DISTINCT ?element) >= 3)
ORDER BY DESC(?weaknesses) ?enemyName"""),

("CQ2",
 "Какие навыки накладывают статусные эффекты, для которых существуют люмины, взаимодействующие с этими эффектами?",
 """SELECT ?skillName ?character ?status (COUNT(DISTINCT ?lumina) AS ?luminas)
WHERE {
  ?skill e33:appliesStatus ?status ;
         e33:skillOf ?c ;
         rdfs:label ?skillName .
  ?c rdfs:label ?character .
  ?lumina e33:luminaRelatesToStatus ?status .
}
GROUP BY ?skillName ?character ?status
ORDER BY DESC(?luminas) ?character ?skillName"""),

("CQ3",
 "Какие персонажи имеют наибольшее количество навыков, накладывающих статусные эффекты?",
 """SELECT ?character
       (COUNT(DISTINCT ?skill)  AS ?statusSkills)
       (COUNT(DISTINCT ?status) AS ?statuses)
WHERE {
  ?skill e33:appliesStatus ?status ;
         e33:skillOf ?c .
  ?c rdfs:label ?character .
}
GROUP BY ?character
ORDER BY DESC(?statusSkills) ?character"""),

("CQ4",
 "Какие оружия связаны с Burn?",
 """SELECT ?weaponName ?character ?power ?element
WHERE {
  ?w e33:weaponRelatesToStatus e33:Burn ;
     e33:usableBy ?c ;
     rdfs:label ?weaponName .
  ?c rdfs:label ?character .
  OPTIONAL { ?w e33:power ?power . }
  OPTIONAL { ?w e33:hasElement ?element . }
}
ORDER BY ?character DESC(?power)"""),

("CQ5",
 "Какие оружия имеют ранг S по Agility и при этом связаны с определёнными статусными эффектами?",
 """SELECT ?weaponName ?character
       (GROUP_CONCAT(DISTINCT STRAFTER(STR(?status), "#"); SEPARATOR=", ") AS ?statuses)
WHERE {
  ?w e33:agilityGrade e33:GradeS ;
     e33:weaponRelatesToStatus ?status ;
     e33:usableBy ?c ;
     rdfs:label ?weaponName .
  ?c rdfs:label ?character .
}
GROUP BY ?weaponName ?character
ORDER BY ?character ?weaponName"""),

("CQ6",
 "Какие люмины стоимостью 20 и более очков взаимодействуют со статусными эффектами?",
 """SELECT ?lumina ?cost
       (GROUP_CONCAT(DISTINCT STRAFTER(STR(?status), "#"); SEPARATOR=", ") AS ?statuses)
WHERE {
  ?l e33:luminaCost ?cost ;
     e33:luminaRelatesToStatus ?status ;
     rdfs:label ?lumina .
  FILTER(?cost >= 20)
}
GROUP BY ?lumina ?cost
ORDER BY DESC(?cost) ?lumina"""),

("CQ7",
 "Какие навыки позволяют использовать уязвимости врагов, но при этом имеют высокую стоимость AP?",
 """SELECT ?skillName ?character ?ap ?element (COUNT(DISTINCT ?enemy) AS ?weakEnemies)
WHERE {
  ?skill e33:dealsDamageType ?element ;
         e33:apCost ?ap ;
         e33:skillOf ?c ;
         rdfs:label ?skillName .
  ?c rdfs:label ?character .
  ?enemy e33:vulnerableTo ?element .
  FILTER(?ap >= 7)
}
GROUP BY ?skillName ?character ?ap ?element
ORDER BY DESC(?ap) DESC(?weakEnemies) ?skillName"""),

("CQ8",
 "Какие билды персонажей содержат оружие и люмины, взаимодействующие с одним и тем же статусным эффектом?",
 """SELECT ?buildName ?character ?weaponName ?status (COUNT(DISTINCT ?l) AS ?luminas)
WHERE {
  ?build a e33:Build ;
         rdfs:label ?buildName ;
         e33:forCharacter ?c ;
         e33:includesWeapon ?w ;
         e33:includesLumina ?l .
  ?c rdfs:label ?character .
  ?w rdfs:label ?weaponName ;
     e33:weaponRelatesToStatus ?status .
  ?l e33:luminaRelatesToStatus ?status .
}
GROUP BY ?buildName ?character ?weaponName ?status
ORDER BY ?buildName ?status"""),
]

def short(x, width=46):
    from rdflib import URIRef, Literal
    from decimal import Decimal
    if x is None:
        return ""
    if isinstance(x, URIRef):
        s = str(x)
        return s.split("#")[-1] if "#" in s else s
    if isinstance(x, Literal):
        v = x.toPython()
        s = "%.2f" % v if isinstance(v, (float, Decimal)) else str(v)
    else:
        s = str(x)
    s = " ".join(s.split())
    return s if len(s) <= width else s[: width - 1] + "…"

def print_table(vars_, rows):
    cells = [[short(v) for v in r] for r in rows]
    widths = [max([len(str(h))] + [len(c[i]) for c in cells]) for i, h in enumerate(vars_)]
    line = "  ".join(str(h).ljust(w) for h, w in zip(vars_, widths))
    print(line); print("-" * len(line))
    for c in cells:
        print("  ".join(x.ljust(w) for x, w in zip(c, widths)))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default="expedition33.owl")
    ap.add_argument("--only", nargs="*", help="например: CQ3 CQ6")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--max-rows", type=int, default=25)
    a = ap.parse_args()
    if a.list:
        for cid, q, _ in CQS:
            print(f"{cid}: {q}")
        return
    from rdflib import Graph
    g = Graph()
    g.parse(a.file, format="xml")
    print(f"Загружено {len(g)} триплетов из {a.file}\n")
    for cid, question, sparql in CQS:
        if a.only and cid not in a.only:
            continue
        print("=" * 100)
        print(f"{cid}. {question}\n")
        res = g.query(PREFIXES + sparql)
        rows = list(res)
        print_table([str(v) for v in res.vars], rows[: a.max_rows])
        extra = f" (показано {a.max_rows})" if len(rows) > a.max_rows else ""
        print(f"\nСтрок: {len(rows)}{extra}\n")

if __name__ == "__main__":
    main()
