"""Запуск SPARQL-запросов для «Умного гардероба»."""

import argparse
import sys
import time

from owlrl import DeductiveClosure, OWLRL_Semantics
from pyshacl import validate
from rdflib.namespace import RDF, SH

from import_data import load_corpus
from wardrobe import DATA, DEFAULT_GRAPH, QUERIES, RDF_DIR, WG, label, sample_graph

COLUMNS = {
    "outfit": "Комплект",
    "dress": "Платье в образце",
    "upper": "Верх",
    "lower": "Низ",
    "source": "Источник",
    "count": "Число комплектов",
    "category": "Общая категория",
    "item": "Вещь",
    "role": "Роль",
    "selected": "Если убрать",
    "wardrobe": "Гардероб",
    "kind": "Тип комплекта",
}

CLASSES = (
    "CombinedBaseEntry",
    "SeparateUpperEntry",
    "SeparateLowerEntry",
    "LayerEntry",
    "FootwearEntry",
    "AccessoryEntry",
    "OnePieceBaseOutfit",
    "SeparateBaseOutfit",
    "LayeredOutfit",
)


def query_files():
    return sorted(QUERIES.glob("*.rq"))


def query_title(path):
    return path.read_text().splitlines()[0].removeprefix("# ")


def shorten(text, max_width=64):
    if len(text) <= max_width:
        return text
    return text[: max_width - 3].rstrip() + "..."


def print_table(headers, rows):
    if not rows:
        print("  (нет результатов)")
        return

    clipped = [[shorten(value) for value in row] for row in rows]
    widths = [len(header) for header in headers]
    for row in clipped:
        for index, value in enumerate(row):
            widths[index] = max(widths[index], len(value))

    def format_row(values):
        cells = [
            value if index == len(values) - 1 else value.ljust(widths[index])
            for index, value in enumerate(values)
        ]
        return "  " + " | ".join(cells)

    print(format_row(headers))
    print("  " + "-+-".join("-" * w for w in widths))
    for row in clipped:
        print(format_row(row))


def show_question(graph, path, limit, show_query=False):
    text = path.read_text().strip()
    title = text.splitlines()[0].removeprefix("# ")
    print(f"\n{title}")

    if show_query:
        body = "\n".join(text.splitlines()[1:]).strip()
        print(f"\n{body}\n")
    else:
        print()

    headings = COLUMNS.copy()
    if path.name.startswith("05_"):
        headings["role"] = "Допустимая роль"
    elif path.name.startswith("06_"):
        headings["role"] = "Потерянная роль"

    started = time.perf_counter()
    result = graph.query(text)
    columns = [name for name in result.vars if str(name) in COLUMNS]

    shown = []
    total = 0
    for row in result:
        total += 1
        if total <= limit:
            shown.append([label(graph, row[name]) for name in columns])
    elapsed = time.perf_counter() - started

    headers = [headings[str(name)] for name in columns]
    print_table(headers, shown)

    if total > len(shown):
        print(f"\nПоказано {len(shown)} из {total:,} строк ({elapsed:.2f} с)".replace(",", " "))
    else:
        print(f"\nВсего строк: {total} ({elapsed:.2f} с)")


def show_classes(graph):
    DeductiveClosure(OWLRL_Semantics).expand(graph)
    for name in CLASSES:
        print(label(graph, WG[name]))
        for item in sorted(graph.subjects(RDF.type, WG[name])):
            print("  " + label(graph, item))


def run_interactive(graph, limit, show_query):
    files = {int(path.name[:2]): path for path in query_files()}

    print("\nВопросы:")
    for path in files.values():
        print(f"  {query_title(path)}")

    while True:
        try:
            choice = input("\nНомер (1-8), all или q: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return

        if choice in ("q", "quit", "exit"):
            return
        if choice == "all":
            all_limit = limit or 10
            for path in files.values():
                show_question(graph, path, all_limit, show_query)
            continue
        if choice.isdigit() and int(choice) in files:
            show_question(graph, files[int(choice)], limit or 25, show_query)
            continue

        print("Введите число от 1 до 8, all или q.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--question", type=int, choices=range(1, 9), help="Номер вопроса")
    mode.add_argument("--all", action="store_true", help="Запустить все восемь запросов")
    mode.add_argument(
        "--classification", action="store_true", help="Показать вывод классов OWL"
    )

    parser.add_argument("--corpus", action="store_true", help="Использовать полный граф")
    parser.add_argument("--limit", type=int, help="Максимум строк для каждого вопроса")
    parser.add_argument(
        "--show-query", action="store_true", help="Печатать текст SPARQL перед ответом"
    )
    parser.add_argument(
        "--example-error",
        action="store_true",
        help="Проверить учебный пример с пропущенной ролью",
    )
    args = parser.parse_args()

    if args.limit is not None and args.limit < 1:
        parser.error("--limit должен быть положительным")
    if args.corpus and args.classification:
        parser.error("Для типов комплектов полного графа укажите --corpus --question 8")
    if args.example_error and (
        args.corpus or args.all or args.classification or args.question not in (None, 6)
    ):
        parser.error("Для отдельной проверки укажите только --example-error")

    if args.corpus:
        started = time.perf_counter()
        graph = load_corpus(DEFAULT_GRAPH)
        elapsed = time.perf_counter() - started
        triples = f"{len(graph):,}".replace(",", " ")
        print(f"Загружено троек: {triples} ({elapsed:.1f} с)")
    else:
        graph = sample_graph()
        if args.example_error:
            graph.remove((DATA["demo/entry/dress/1"], WG.fillsRole, WG.BaseLower))

        valid, errors, report = validate(graph, shacl_graph=str(RDF_DIR / "shapes.ttl"))
        if args.example_error:
            if valid:
                raise SystemExit("Пропущенная роль не обнаружена")
            for message in sorted(set(errors.objects(None, SH.resultMessage)), key=str):
                print(message)
            return
        if not valid:
            raise SystemExit(report)

    if args.classification:
        show_classes(graph)
        return

    if args.corpus and not args.question and not args.all and sys.stdin.isatty():
        run_interactive(graph, args.limit, args.show_query)
        return

    if not (args.question or args.all or args.corpus):
        print("Данные проходят проверку. Запуск: python demo.py --corpus")
        return

    default_limit = 25 if args.question else 10
    limit = args.limit or default_limit
    pattern = f"{args.question:02d}_*.rq" if args.question else "*.rq"

    for path in sorted(QUERIES.glob(pattern)):
        if path.name.startswith("08_") and not args.corpus:
            DeductiveClosure(OWLRL_Semantics).expand(graph)
        show_question(graph, path, limit, args.show_query)


if __name__ == "__main__":
    main()
