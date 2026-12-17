#!/usr/bin/env python3
"""Run a SPARQL query file against an ontology file with RDFLib."""

from __future__ import annotations

import argparse
from pathlib import Path

from rdflib import Graph


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Выполнить .rq SPARQL-запрос через RDFLib. Запускать из любой папки."
    )
    parser.add_argument("query", type=Path, help="Путь к файлу запроса .rq")
    parser.add_argument(
        "--ontology",
        type=Path,
        default=ROOT / "ontology" / "obd-vehicle-codes.owl",
        help="OWL/RDF файл; по умолчанию ontology/obd-vehicle-codes.owl",
    )
    args = parser.parse_args()

    query_path = args.query if args.query.is_absolute() else ROOT / args.query
    ontology_path = args.ontology if args.ontology.is_absolute() else ROOT / args.ontology

    graph = Graph()
    graph.parse(ontology_path)
    query_text = query_path.read_text(encoding="utf-8")
    result = graph.query(query_text)

    if result.type != "SELECT":
        print(f"Запрос выполнен. Тип результата: {result.type}")
        return

    variables = [str(variable) for variable in result.vars]
    print("\t".join(variables))
    count = 0
    for row in result:
        print("\t".join("" if value is None else str(value) for value in row))
        count += 1
    print(f"Строк: {count}")


if __name__ == "__main__":
    main()
