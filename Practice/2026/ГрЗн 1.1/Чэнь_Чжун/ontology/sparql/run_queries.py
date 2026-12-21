"""Run the League of Legends competency questions with RDFLib."""

import argparse
import csv
import sys
from pathlib import Path

from rdflib import Graph, URIRef


QUERY_DIR = Path(__file__).resolve().parent
ONTOLOGY_DIR = QUERY_DIR.parent / "output" / "ontologies"
ONTOLOGY_NAMESPACE = "https://example.org/lol-ontology#"
INFERRED_QUESTIONS = {2, 7}


def display_value(value):
    if value is None:
        return ""
    if isinstance(value, URIRef):
        return str(value).removeprefix(ONTOLOGY_NAMESPACE)
    return str(value)


def main():
    queries = {
        int(path.name.split("_", 1)[0]): path
        for path in sorted(QUERY_DIR.glob("[0-9][0-9]_*.rq"))
    }
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("questions", metavar="N", type=int, nargs="*", help="question numbers (default: all)")
    args = parser.parse_args()
    unknown_questions = sorted(set(args.questions).difference(queries))
    if unknown_questions:
        unknown = ", ".join(map(str, unknown_questions))
        available = ", ".join(map(str, queries))
        parser.error(f"unknown question number(s) {unknown}. Available questions: {available}")

    sys.stdout.reconfigure(encoding="utf-8")
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    graphs = {}
    for number in args.questions or queries:
        graph_name = "lol_full_inferred.owl" if number in INFERRED_QUESTIONS else "lol_full.owl"
        if graph_name not in graphs:
            graph_path = ONTOLOGY_DIR / graph_name
            if not graph_path.is_file():
                parser.error(f"graph file not found: {graph_path}")
            graphs[graph_name] = Graph().parse(graph_path, format="xml")

        query = queries[number].read_text(encoding="utf-8")
        question = query.splitlines()[0].removeprefix("# ")
        result = graphs[graph_name].query(query)
        rows = list(result)
        print(f"\nQ{number:02d} | {graph_name} | {len(rows)} rows")
        print(question)
        writer.writerow(result.vars)
        writer.writerows([display_value(value) for value in row] for row in rows)


if __name__ == "__main__":
    main()
