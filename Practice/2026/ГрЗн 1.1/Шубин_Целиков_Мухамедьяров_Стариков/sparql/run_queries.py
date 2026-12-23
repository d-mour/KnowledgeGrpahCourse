"""Проверка онтологии: выполняет SPARQL-запросы компетентностных вопросов.

Запуск:  python -X utf8 sparql/run_queries.py          — все вопросы
         python -X utf8 sparql/run_queries.py cq3      — один вопрос
"""
import sys
from pathlib import Path

from rdflib import Graph

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent  # корень проекта

graph = Graph()
graph.parse(ROOT / "ontology" / "civ6.owl", format="xml")

selected = sys.argv[1:] or [p.stem for p in sorted((HERE / "queries").glob("cq*.rq"))]
for name in selected:
    path = HERE / "queries" / f"{name}.rq"
    text = path.read_text(encoding="utf-8")
    question = " ".join(
        line.lstrip("# ").strip() for line in text.splitlines() if line.startswith("#")
    )
    result = graph.query(text)
    print("=" * 100)
    print(question)
    print("-" * 100)
    columns = [str(v) for v in result.vars]
    print(" | ".join(columns))
    count = 0
    for row in result:
        print(" | ".join("" if v is None else str(v) for v in row))
        count += 1
    print(f"({count} строк)")
