"""Собрать компактную онтологию для Protégé."""

import argparse
from pathlib import Path

from rdflib import Graph, URIRef
from rdflib.compare import isomorphic
from rdflib.namespace import OWL, RDF

from wardrobe import DEFAULT_ONTOLOGY, RDF_DIR, atomic_output, vocabulary


def build(target):
    graph = Graph()
    graph.parse(RDF_DIR / "ontology.ttl")
    graph.parse(RDF_DIR / "examples.ttl")

    terms = vocabulary()
    pending = {value for triple in graph for value in triple}
    visited = set()

    while pending:
        concept = pending.pop()
        if concept in visited:
            continue
        visited.add(concept)
        for triple in terms.triples((concept, None, None)):
            graph.add(triple)
            pending.update(triple[1:])

    declarations = {
        OWL.Class,
        OWL.ObjectProperty,
        OWL.DatatypeProperty,
        OWL.AnnotationProperty,
        OWL.Ontology,
    }
    for node in set(graph.subjects(RDF.type)):
        if isinstance(node, URIRef) and declarations.isdisjoint(graph.objects(node, RDF.type)):
            graph.add((node, RDF.type, OWL.NamedIndividual))

    formats = {".ttl": "turtle", ".owl": "xml"}
    output_format = formats[target.suffix.lower()]
    with atomic_output(target) as temporary:
        graph.serialize(temporary, format=output_format, encoding="utf-8")
        if not isomorphic(graph, Graph().parse(temporary, format=output_format)):
            raise ValueError("При сохранении онтологии изменились тройки")

    print(f"{target.name}: {len(graph)} троек")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=DEFAULT_ONTOLOGY, help="Файл .ttl или .owl"
    )
    args = parser.parse_args()
    if args.output.suffix.lower() not in (".ttl", ".owl"):
        parser.error("Укажите файл .ttl или .owl")

    build(args.output)


if __name__ == "__main__":
    main()
