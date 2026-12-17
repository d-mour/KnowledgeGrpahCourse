import argparse
import csv
import sys
import time
from pathlib import Path

import pickle

from rdflib import Graph, Literal
from rdflib.query import Result

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import GRAPH_PATH
from src.namespace import PREFIXES
from src.store import load_graph as parse_graph

CACHE_DIR = Path(__file__).resolve().parents[1] / ".cache"


def load_graph(path: Path) -> Graph:
    cache = CACHE_DIR / f"{path.name}.pickle"
    if cache.exists() and cache.stat().st_mtime >= path.stat().st_mtime:
        with cache.open("rb") as file:
            return pickle.load(file)
    graph = parse_graph(path)
    CACHE_DIR.mkdir(exist_ok=True)
    with cache.open("wb") as file:
        pickle.dump(graph, file, protocol=pickle.HIGHEST_PROTOCOL)
    return graph


def run(graph: Graph, sparql: str) -> Result:
    return graph.query(sparql, initNs=PREFIXES)


def _cell(graph: Graph, value) -> str:
    if value is None:
        return ""
    if isinstance(value, Literal):
        return str(value)
    try:
        return graph.qname(value)
    except Exception:
        return str(value)


def print_table(graph: Graph, result: Result, limit: int | None, width: int = 60):
    if result.type == "ASK":
        print(result.askAnswer)
        return
    if result.type != "SELECT":
        print(result.serialize(format="turtle").decode())
        return

    header = [str(v) for v in result.vars]
    rows = [[_cell(graph, row[v]) for v in result.vars] for row in result]
    shown = rows if limit is None else rows[:limit]
    widths = [min(width, max([len(h)] + [len(r[i]) for r in shown])) for i, h in enumerate(header)]

    def line(cells):
        return " | ".join(c[:w].ljust(w) for c, w in zip(cells, widths))

    print(line(header))
    print("-+-".join("-" * w for w in widths))
    for row in shown:
        print(line(row))
    suffix = f", показано {len(shown)}" if len(shown) < len(rows) else ""
    print(f"({len(rows)} строк{suffix})")


def save_csv(graph: Graph, result: Result, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow([str(v) for v in result.vars])
        for row in result:
            writer.writerow([_cell(graph, row[v]) for v in result.vars])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="*", type=Path, help="файлы с запросами (.rq)")
    parser.add_argument("-e", "--expr", action="append", default=[], help="текст запроса")
    parser.add_argument("--graph", type=Path, default=GRAPH_PATH)
    parser.add_argument("--limit", type=int, default=25, help="сколько строк выводить (0 — все)")
    parser.add_argument("--csv", type=Path, help="сохранить результат (одного запроса) в CSV")
    args = parser.parse_args()

    queries = [(path.name, path.read_text(encoding="utf-8")) for path in args.files]
    queries += [(f"-e #{i + 1}", text) for i, text in enumerate(args.expr)]
    if not queries:
        parser.error("укажите файл с запросом или -e 'SELECT ...'")
    if args.csv and len(queries) != 1:
        parser.error("--csv работает только с одним запросом")

    started = time.perf_counter()
    graph = load_graph(args.graph)
    print(f"Граф загружен: {len(graph)} триплетов за {time.perf_counter() - started:.1f} c\n")

    for name, text in queries:
        started = time.perf_counter()
        result = run(graph, text)
        print(f"=== {name}")
        if args.csv:
            save_csv(graph, result, args.csv)
            print(f"Сохранено в {args.csv}")
        else:
            print_table(graph, result, args.limit or None)
        print(f"[{time.perf_counter() - started:.1f} c]\n")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
