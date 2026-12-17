import argparse
import re
from pathlib import Path

from rdflib import Graph, Namespace, URIRef

HERE = Path(__file__).resolve().parent
DEFAULT_TTL = HERE.parent / "startrek.ttl"
DEFAULT_RQ = HERE.parent / "06_SPARQL" / "startrek-queries.rq"
ST_IRI = "http://example.org/startrek#"


def load_queries(path):
    blocks = re.split(r"^# =+\s*$", Path(path).read_text(encoding="utf-8-sig"), flags=re.M)
    queries, pending = [], None
    for block in blocks:
        lines = block.strip("\n").splitlines()
        comments = [line[1:].strip() for line in lines if line.startswith("#")]
        body = "\n".join(line for line in lines if not line.startswith("#")).strip()
        head = next((c for c in comments if re.match(r"\d+\.\s", c)), None)
        if head:
            number = int(head.split(".")[0])
            question = []
            for c in comments[comments.index(head):]:
                if c.startswith("Ожидается"):
                    break
                question.append(c)
            question[0] = question[0].split(".", 1)[1].strip()
            pending = (number, " ".join(question))
        if "SELECT" in body.upper() and pending:
            queries.append((*pending, body))
            pending = None
    return queries


def fmt(graph, term):
    if term is None:
        return ""
    if isinstance(term, URIRef):
        try:
            return graph.namespace_manager.normalizeUri(term)
        except Exception:
            return str(term)
    return str(term)


def print_table(header, rows, limit=None):
    shown = rows if limit is None else rows[:limit]
    widths = [min(max([len(h)] + [len(r[i]) for r in shown]), 60) for i, h in enumerate(header)]
    cut = lambda s, w: s if len(s) <= w else s[: w - 1] + "…"
    line = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
    print(line)
    print("| " + " | ".join(cut(h, w).ljust(w) for h, w in zip(header, widths)) + " |")
    print(line)
    for r in shown:
        print("| " + " | ".join(cut(v, w).ljust(w) for v, w in zip(r, widths)) + " |")
    print(line)
    if limit is not None and len(rows) > limit:
        print(f"... ещё {len(rows) - limit} строк (используйте --limit 0 для вывода всех)")


def main():
    ap = argparse.ArgumentParser(description="База знаний Star Trek: SPARQL-запросы через rdflib")
    ap.add_argument("--ttl", default=DEFAULT_TTL, help="файл онтологии (Turtle)")
    ap.add_argument("--queries", default=DEFAULT_RQ, help="файл с запросами (.rq)")
    ap.add_argument("-q", "--query", type=int, action="append", help="номер вопроса (можно несколько)")
    ap.add_argument("--list", action="store_true", help="показать список вопросов")
    ap.add_argument("--show", action="store_true", help="печатать текст SPARQL-запроса")
    ap.add_argument("--limit", type=int, default=30, help="сколько строк печатать (0 — все)")
    args = ap.parse_args()
    limit = None if args.limit == 0 else args.limit

    queries = load_queries(args.queries)
    if args.list:
        for number, question, _ in queries:
            print(f"{number:>2}. {question}")
        return

    if args.query:
        queries = [q for q in queries if q[0] in args.query]
        if not queries:
            ap.error(f"нет вопросов с номерами {args.query}")

    graph = Graph()
    graph.parse(str(args.ttl), format="turtle")
    graph.bind("st", Namespace(ST_IRI))

    for number, question, body in queries:
        print(f"\n{'=' * 78}\n{number}. {question}")
        if args.show:
            print(body)
        res = graph.query(body)
        header = [str(v) for v in res.vars]
        rows = [[fmt(graph, v) for v in row] for row in res]
        print_table(header, rows, limit)


if __name__ == "__main__":
    main()