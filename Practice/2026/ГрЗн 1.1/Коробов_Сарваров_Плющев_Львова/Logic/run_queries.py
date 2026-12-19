"""Read-only RDFLib demo. Run after build_graph.py."""

import csv
from collections import Counter
from pathlib import Path

from rdflib import Graph

HERE = Path(__file__).resolve().parent
NAMESPACE = "https://w3id.org/ml-atlas/simple#"


def main():
    graph = Graph().parse(HERE.parent / "ML_Atlas.ttl", format="turtle")
    passed = 0
    for index in range(1, 9):
        stem = f"CQ{index:02}"
        rows = graph.query((HERE / f"{stem}.rq").read_text("utf-8"))
        actual = Counter(str(row.answer) for row in rows)
        with (HERE / f"{stem}.csv").open(encoding="utf-8-sig", newline="") as source:
            expected = Counter(
                NAMESPACE + row["answer"] for row in csv.DictReader(source)
            )
        if actual == expected:
            passed += 1
            print(f"{stem}: OK ({actual.total()})")
        else:
            print(
                f"{stem}: FAIL | missing: {expected - actual} | extra: {actual - expected}"
            )

    table = graph.query((HERE / "CQ09.rq").read_text("utf-8"))
    print("\nCQ09 | Published measurements")
    print(" | ".join(map(str, table.vars)))
    for row in table:
        print(" | ".join(str(value) if value is not None else "" for value in row))
    print(f"\nCQ01-CQ08: {passed}/8")
    return int(passed != 8)


if __name__ == "__main__":
    raise SystemExit(main())
