"""RDFLib: читает локальный граф и выполняет SELECT из файла .rq."""
import argparse
import gzip

from rdflib import Graph

from rdf_probe import ROOT

GRAPH_PATH = ROOT / "graphs" / "polemica-demo.nt.gz"
QUERIES = ROOT / "queries"


def read_graph():
    if not GRAPH_PATH.is_file():
        raise SystemExit("Сначала запустите python scripts/build_graph.py")
    with gzip.open(GRAPH_PATH, "rb") as stream:
        return Graph().parse(file=stream, format="nt")


def run_query(graph, path):
    return graph.query(path.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", nargs="?", default="seating.rq", help="файл из каталога queries/")
    parser.add_argument("--limit", type=int, default=8, help="сколько строк вывести")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit должен быть положительным")
    path = QUERIES / args.query
    if not path.is_file():
        parser.error(f"Нет запроса: {path}")
    graph = read_graph()
    result = run_query(graph, path)
    print(f"Триплетов в графе: {len(graph)}")
    rows = list(result)
    print(f"Строк в результате: {len(rows)}")
    print("\t".join(map(str, result.vars)))
    for row in rows[:args.limit]:
        print("\t".join(str(term) if term is not None else "—" for term in row))


if __name__ == "__main__":
    main()
