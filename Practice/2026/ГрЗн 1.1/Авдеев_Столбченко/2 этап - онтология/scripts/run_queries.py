"""Выполнение SPARQL-запросов к вопросам проекта (competency questions) над графом.

Если запрос удалось написать и он возвращает осмысленный ответ, онтология отвечает
требованию (методика верификации из лекции «Разработка онтологий»).

    python scripts/run_queries.py [--data output/transfer-kg-data.ttl] [--top 10]
"""
import argparse
import csv
import re
import time

from rdflib import Graph

from common import ONTOLOGY_FILE, OUT_DIR, ROOT


def short(value):
    if value is None:
        return ""
    s = str(value)
    return re.split(r"[/#]", s)[-1] if s.startswith("http") else s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(OUT_DIR / "transfer-kg-data.ttl"))
    ap.add_argument("--top", type=int, default=10, help="сколько строк печатать")
    args = ap.parse_args()

    t0 = time.time()
    g = Graph()
    g.parse(ONTOLOGY_FILE, format="turtle")
    g.parse(args.data, format="turtle")
    print(f"Загружено {len(g)} триплетов за {time.time() - t0:.0f} с\n")

    results_dir = OUT_DIR / "results"
    results_dir.mkdir(exist_ok=True)
    for path in sorted((ROOT / "queries").glob("*.rq")):
        t1 = time.time()
        res = g.query(path.read_text(encoding="utf-8"))
        rows = list(res)
        names = [str(v) for v in res.vars]
        with open(results_dir / f"{path.stem}.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(names)
            w.writerows([[short(v) for v in row] for row in rows])
        print(f"== {path.stem}: {len(rows)} строк, {time.time() - t1:.1f} с")
        print(" | ".join(names))
        for row in rows[: args.top]:
            print(" | ".join(short(v) for v in row))
        print()


if __name__ == "__main__":
    main()
