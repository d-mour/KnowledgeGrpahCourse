"""Демо-версия онтологии для Protégé: схема + реальные данные о 12 бойцах.

Вход:  ontology/ufc-ontology.ttl (схема), data/processed/*.csv (датасет)
Выход: ontology/ufc-ontology-demo.owl (RDF/XML, открывается в Protégé)

Берём 12 известных бойцов лёгкого и полулёгкого веса и все бои между ними.
В файл записываются только «сырые» факты из датасета: победитель и проигравший боя
(для ничьих — участники), тип боя. Отношение «победил», классы «Чемпион» и «Победитель чемпиона»,
цепочки побед резонер (HermiT) выводит сам.
"""

from rdflib import BNode, Literal, URIRef
from rdflib.collection import Collection
from rdflib.namespace import OWL, RDF, RDFS

from ufc_graph import FIGHTERS_RU, ROOT, UFC, add_data, load_schema, read_data

DEMO_IRI = URIRef("http://ufc-kg.org/ontology-demo")


def main():
    g = load_schema()
    # заголовок демо-онтологии: своя IRI, чтобы в Protégé не путать со схемой
    schema_iri = URIRef("http://ufc-kg.org/ontology")
    for p, o in list(g.predicate_objects(schema_iri)):
        g.remove((schema_iri, p, o))
        if p != RDFS.label:
            g.add((DEMO_IRI, p, o))
    g.add((DEMO_IRI, RDFS.label, Literal("UFC: граф побед бойцов (схема и пример данных)", lang="ru")))

    fighters = read_data()["fighters"]
    ids = set(fighters[fighters.name.isin(FIGHTERS_RU)].fighter_id)
    assert len(ids) == len(FIGHTERS_RU), "не все бойцы найдены в датасете"
    node = add_data(g, fighter_ids=ids)

    # разные IRI — разные бойцы (в OWL нет допущения об уникальности имён)
    lst = BNode()
    Collection(g, lst, list(node.values()))
    ad = BNode()
    g.add((ad, RDF.type, OWL.AllDifferent))
    g.add((ad, OWL.distinctMembers, lst))

    out = ROOT / "ontology" / "ufc-ontology-demo.owl"
    g.serialize(out, format="xml")
    n = lambda cls: len(set(g.subjects(RDF.type, UFC[cls])))
    print(f"{out.relative_to(ROOT)}: {len(g)} триплетов; бойцов {n('Боец')}, "
          f"боёв {len(set(g.subjects(UFC['частьТурнира'], None)))}, турниров {n('Турнир')}, "
          f"позиций в рейтинге {n('ПозицияВРейтинге')}")


if __name__ == "__main__":
    main()
