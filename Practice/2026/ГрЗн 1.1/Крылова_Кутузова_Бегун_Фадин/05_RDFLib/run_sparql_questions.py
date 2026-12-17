"""Interactive runner for the competency SPARQL queries using RDFLib."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from rdflib import Graph, Literal, Namespace, RDF
from rdflib.namespace import RDFS


ROOT = Path(__file__).resolve().parent
SPARQL_FILE = ROOT.parent / "06_SPARQL" / "competency_questions_parameterized.sparql"
KG = Namespace("https://example.org/tiktok-kg/hierarchy#")

TITLES = {
    1: "Какие типы трендов представлены видео, набравшими больше заданного количества просмотров?",
    2: "Какие авторы публиковали видео, связанные с трендами, возникшими на выбранной площадке?",
    3: "Какие видео выбранного тренда набрали больше заданного количества просмотров?",
    4: "Какие тренды распространяли авторы, связанные с выбранным сообществом?",
    5: "Какие хэштеги связывают несколько разных трендов?",
    6: "Какие авторы появились в распространении тренда после даты его первого датированного видео?",
    7: "Какие звуки используются трендами, у которых есть видео с просмотрами выше заданного порога?",
    8: "Для каких трендов количество видео с известными просмотрами превышает заданное значение?",
}


def read_queries(source: str) -> tuple[str, dict[int, str]]:
    """Split the commented SPARQL file into independently executable queries."""
    prefix_lines = [
        line for line in source.splitlines()
        if line.lstrip().upper().startswith("PREFIX ")
    ]
    prefixes = "\n".join(prefix_lines) + "\n"
    starts = list(re.finditer(r"(?m)^#\s+(\d+)\..*$", source))
    queries: dict[int, str] = {}
    for index, match in enumerate(starts):
        number = int(match.group(1))
        end = starts[index + 1].start() if index + 1 < len(starts) else len(source)
        section = source[match.end():end]
        sparql_start = re.search(r"(?im)^\s*(SELECT|ASK|CONSTRUCT|DESCRIBE)\b", section)
        if not sparql_start:
            continue
        body = section[sparql_start.start():].strip()
        queries[number] = prefixes + body
    return prefixes, queries


class QuestionCancelled(Exception):
    """Raised when the user returns to the list of questions."""


def ask_text(prompt: str, default: str | None = None) -> str:
    suffix = f" [{default}]" if default is not None else ""
    value = input(f"{prompt}{suffix}: ").strip()
    if value.lower() in {"q", "й", "exit", "выход"}:
        raise QuestionCancelled
    return value or (default or "")


def ask_number(prompt: str, default: int) -> int:
    while True:
        value = ask_text(prompt, str(default))
        try:
            result = int(value)
            if result < 0:
                raise ValueError
            return result
        except ValueError:
            print("Введите целое неотрицательное число.")


def graph_choices(graph: Graph) -> dict[str, list[str]]:
    origins = sorted({str(value) for value in graph.objects(None, KG.trendOriginLabel)})
    trend_labels = sorted({str(label)
                           for trend in graph.subjects(RDF.type, KG.Trend)
                           for label in graph.objects(trend, RDFS.label)})
    trends_with_views = sorted({str(label)
                                for observation in graph.subjects(KG.metricName, Literal("views"))
                                for video in graph.objects(observation, KG.observationForVideo)
                                for trend in graph.subjects(KG.trendReferencesVideo, video)
                                for label in graph.objects(trend, RDFS.label)})
    communities = sorted({str(label)
                          for community in graph.objects(None, KG.authorBelongsToCommunity)
                          for label in graph.objects(community, RDFS.label)})
    return {
        "origins": origins,
        "trends": trend_labels,
        "trends_with_views": trends_with_views,
        "communities": communities,
    }


def print_choices(title: str, choices: list[str]) -> None:
    if not choices:
        print(f"{title}: в графе пока нет значений.")
        return
    print(f"{title}: {', '.join(choices)}")


def fill_parameters(number: int, query: str, choices: dict[str, list[str]]) -> str:
    if number in {1, 7}:
        min_views = ask_number("Минимум просмотров", 100000)
        query = re.sub(r"VALUES\s+\?minViews\s*\{[^}]*\}",
                       f"VALUES ?minViews {{ {min_views} }}", query, count=1, flags=re.I)
    elif number == 2:
        print_choices("Доступные площадки", choices["origins"])
        origin = ask_text("Площадка происхождения", "TikTok")
        if origin not in choices["origins"]:
            raise ValueError("Такой площадки нет в графе. Выберите значение из списка.")
        query = re.sub(r"VALUES\s+\?origin\s*\{[^}]*\}",
                       f"VALUES ?origin {{ {Literal(origin).n3()} }}", query, count=1, flags=re.I)
    elif number == 3:
        print_choices("Тренды с зафиксированными просмотрами", choices["trends_with_views"])
        label = ask_text("Точная метка тренда")
        if not label:
            raise ValueError("Нужно указать метку тренда.")
        if label not in choices["trends_with_views"]:
            raise ValueError("Такого тренда нет в графе. Скопируйте метку из списка.")
        min_views = ask_number("Минимум просмотров", 100000)
        query = re.sub(r"VALUES\s+\?targetLabel\s*\{[^}]*\}",
                       f"VALUES ?targetLabel {{ {Literal(label).n3()} }}", query, count=1, flags=re.I)
        query = re.sub(r"VALUES\s+\?minViews\s*\{[^}]*\}",
                       f"VALUES ?minViews {{ {min_views} }}", query, count=1, flags=re.I)
    elif number == 4:
        print_choices("Доступные сообщества", choices["communities"])
        if not choices["communities"]:
            raise ValueError("В текущем графе нет авторов, связанных с сообществами.")
        label = ask_text("Метка сообщества")
        if not label:
            raise ValueError("Нужно указать метку сообщества.")
        if label not in choices["communities"]:
            raise ValueError("Такого сообщества нет в графе. Выберите значение из списка.")
        query = re.sub(r"VALUES\s+\?communityLabel\s*\{[^}]*\}",
                       f"VALUES ?communityLabel {{ {Literal(label).n3()} }}", query, count=1, flags=re.I)
    elif number == 8:
        min_views = ask_number("Минимум просмотров на видео", 100000)
        min_video_count = ask_number("Минимум подходящих видео у тренда", 2)
        query = re.sub(r"VALUES\s+\?minViews\s*\{[^}]*\}",
                       f"VALUES ?minViews {{ {min_views} }}", query, count=1, flags=re.I)
        query = re.sub(r"VALUES\s+\?minVideoCount\s*\{[^}]*\}",
                       f"VALUES ?minVideoCount {{ {min_video_count} }}", query, count=1, flags=re.I)
    return query


def display(value) -> str:
    if value is None:
        return ""
    text = str(value)
    for namespace in ("https://example.org/tiktok-kg/pilot#",
                      "https://example.org/tiktok-kg/hierarchy#"):
        if text.startswith(namespace):
            return text.rsplit("#", 1)[-1]
    return text


def print_table(result) -> int:
    headers = [str(variable) for variable in result.vars]
    rows = [[display(value) for value in row] for row in result]
    if not rows:
        print("Запрос выполнен, совпадений в графе нет.")
        return 0

    widths = [max(len(headers[i]), *(len(row[i]) for row in rows)) for i in range(len(headers))]
    print(" | ".join(headers[i].ljust(widths[i]) for i in range(len(headers))))
    print("-+-".join("-" * width for width in widths))
    for row in rows:
        print(" | ".join(row[i].ljust(widths[i]) for i in range(len(headers))))
    return len(rows)


def load_graph(path: Path) -> Graph:
    if not path.is_file():
        raise FileNotFoundError(f"Файл графа не найден: {path}")
    return Graph().parse(path, format="turtle")


def graph_argument() -> Path:
    parser = argparse.ArgumentParser(description="Выполнение запросов к локальному RDF-графу TikTok.")
    parser.add_argument("--graph", type=Path, required=True, help="Путь к локальному Turtle-файлу с данными")
    return parser.parse_args().graph


def main() -> None:
    try:
        graph = load_graph(graph_argument())
    except FileNotFoundError as error:
        raise SystemExit(str(error)) from error
    _, queries = read_queries(SPARQL_FILE.read_text(encoding="utf-8"))
    choices = graph_choices(graph)
    print("Компетентностные вопросы:\n")
    for number, title in TITLES.items():
        print(f"{number}. {title}")

    while True:
        try:
            raw = ask_text("\nНомер запроса (1–8, q — выход)")
        except (QuestionCancelled, EOFError):
            return
        try:
            number = int(raw)
        except ValueError:
            print("Выберите номер от 1 до 8.")
            continue
        if number not in queries:
            print("Выберите номер от 1 до 8.")
            continue

        try:
            query = fill_parameters(number, queries[number], choices)
            print(f"\nГраф загружен: {len(graph):,} триплов. Запускаю запрос {number}…")
            result = graph.query(query)
            count = print_table(result)
            print(f"\nСтрок результата: {count}\n")
        except QuestionCancelled:
            print("Возвращаюсь к списку вопросов.\n")
        except Exception as exc:
            print(f"Не удалось выполнить запрос: {exc}\n")


if __name__ == "__main__":
    main()
