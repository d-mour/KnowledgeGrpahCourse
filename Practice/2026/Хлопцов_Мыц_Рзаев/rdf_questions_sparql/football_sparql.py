"""Выполнение восьми вопросов по онтологии v2.3."""

import argparse
import re
import sys
from decimal import Decimal
from shutil import get_terminal_size

from rdflib import Literal, URIRef

from football_graph import ROOT, load_graph

QUERY_FILE = ROOT / "football_queries_optimized.sparql"


def load_queries(path=QUERY_FILE):
    sections = re.split(r"(?m)^# (\d+)\. ", path.read_text(encoding="utf-8"))
    queries = {}
    for number, section in zip(sections[1::2], sections[2::2]):
        queries[int(number)] = section[section.index("PREFIX "):].strip()
    if set(queries) != set(range(1, 9)):
        raise ValueError(f"В {path} должны быть запросы с номерами 1–8")
    return queries


QUERIES = load_queries()


def run_question(graph, number):
    return graph.query(QUERIES[number])


def print_table(graph, result):
    headers = [str(name) for name in result.vars]
    rows = []
    for row in result:
        cells = []
        for value in row:
            if isinstance(value, URIRef):
                cells.append(graph.qname(value))
            elif isinstance(value, Literal) and isinstance(value.value, Decimal):
                cells.append(format(value.value, ".4f").rstrip("0").rstrip("."))
            else:
                cells.append(str(value))
        rows.append(cells)

    if not rows:
        print("Совпадений нет.")
        return

    widths = [max(map(len, column)) for column in zip(headers, *rows)]
    if sys.stdout.isatty() and sum(widths) + 3 * (len(widths) - 1) > get_terminal_size().columns:
        label_width = max(map(len, headers))
        for cells in rows:
            print()
            for header, cell in zip(headers, cells):
                print(f"{header:<{label_width}}  {cell}")
        return

    for index, cells in enumerate([headers, *rows]):
        print(" | ".join(cell.ljust(width) for cell, width in zip(cells, widths)).rstrip())
        if index == 0:
            print("-+-".join("-" * width for width in widths))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="?", type=int, choices=range(1, 9),
                        help="номер вопроса; по умолчанию выполняются все")
    args = parser.parse_args()
    graph = load_graph()
    print(f"Загружено RDF-троек: {len(graph)}")
    questions = dict((int(number), text) for number, text in re.findall(
        r"^(\d+)\.\s+(.+)$", (ROOT / "questions.txt").read_text(encoding="utf-8"), re.MULTILINE))
    for number in [args.question] if args.question else QUERIES:
        print(f"\n{number}. {questions[number]}")
        print_table(graph, run_question(graph, number))


if __name__ == "__main__":
    main()
