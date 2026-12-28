# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "rdflib==7.6.0",
# ]
# ///
"""Запускает SPARQL-запросы по компетентностным вопросам CS2 через rdflib.

Граф собирается в памяти из двух файлов:
  ontology/ontology.owl  — схема, классы, виды переходов, роли, подписи;
  data/cs2_data.ttl      — данные, собранные data/build_graph.py.

Запуск через uv (зависимость rdflib==7.6.0 ставится автоматически):
    uv run queries/run_queries.py
    uv run queries/run_queries.py --query q1 q3 q8
    uv run queries/run_queries.py --query q4 --player donk
    uv run queries/run_queries.py --as-of 2026-12-07
"""

from __future__ import annotations

import argparse
import calendar
import csv
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from rdflib import RDF, XSD, Graph, Literal, Namespace, URIRef
from rdflib.term import Node

ROOT = Path(__file__).resolve().parent.parent
QUERY_DIR = Path(__file__).resolve().parent
ONTOLOGY = ROOT / "ontology" / "ontology.owl"
DATA = ROOT / "data" / "cs2_data.ttl"
DEFAULT_OUT = QUERY_DIR / "results"

DEFAULT_AS_OF = date(2026, 12, 16)
MAX_AS_OF = date(2026, 12, 16)
DEFAULT_PLAYER = "FL4MUS"

CS2 = Namespace("http://www.semanticweb.org/cs2-transfers/ontology#")


@dataclass(frozen=True)
class QuerySpec:
    qid: str
    filename: str
    title: str
    needs_player: bool = False


QUERIES: list[QuerySpec] = [
    QuerySpec("q1", "1.rq", "Команды, улучшившие место в рейтинге HLTV за 30 дней после перехода"),
    QuerySpec("q2", "2.rq", "Игроки, перешедшие между командами топ-20 в 2026 году"),
    QuerySpec("q3", "3.rq", "Положительный баланс переходов у команд топ-20 за 2026 год"),
    QuerySpec("q4", "4.rq", "Путь игрока за последние два года", needs_player=True),
    QuerySpec("q5", "5.rq", "Игроки-временные замены за полгода с подтверждённым переходом"),
    QuerySpec("q6", "6.rq", "Средний Rating 3.0 игроков с подтверждённым переходом в 2026 году"),
    QuerySpec("q7", "7.rq", "Команды, выигравшие турнир в течение 90 дней после перехода"),
    QuerySpec("q8", "8.rq", "Команды, упавшие в рейтинге HLTV за 90 дней без переходов"),
]

QUERY_BY_ID = {spec.qid: spec for spec in QUERIES}


# ---------------------------------------------------------------------------
# Вспомогательные функции


def date_literal(value: date) -> Literal:
    return Literal(value.isoformat(), datatype=XSD.date)


def shift_months(value: date, months: int) -> date:
    """Сдвигает дату на календарные месяцы с ограничением дня месяца."""
    total = value.year * 12 + (value.month - 1) + months
    year, month_index = divmod(total, 12)
    month = month_index + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def shift_years(value: date, years: int) -> date:
    return shift_months(value, years * 12)


def parse_iso_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"ожидалась дата YYYY-MM-DD, получено: {value}") from exc


def term_to_text(term: Node | None) -> str:
    if term is None:
        return ""
    return str(term)


def ranking_dates(graph: Graph) -> list[date]:
    """Все даты срезов мирового рейтинга HLTVWorldRanking (по возрастанию)."""
    values: set[date] = set()
    for ranking in graph.subjects(RDF.type, CS2.TeamRanking):
        if graph.value(ranking, CS2.rankingSystem) != CS2.HLTVWorldRanking:
            continue
        day = graph.value(ranking, CS2.rankingDate)
        if day is not None:
            values.add(day.toPython())
    return sorted(values)


def latest_on_or_before(dates: list[date], target: date) -> date:
    candidates = [day for day in dates if day <= target]
    if not candidates:
        raise SystemExit(f"В графе нет срезов рейтинга HLTV на дату <= {target.isoformat()}")
    return max(candidates)


def load_graph() -> Graph:
    for path in (ONTOLOGY, DATA):
        if not path.exists():
            raise SystemExit(f"Не найден файл графа: {path}")
    graph = Graph()
    graph.bind("cs2", CS2)
    graph.bind("rdfs", Namespace("http://www.w3.org/2000/01/rdf-schema#"))
    graph.bind("xsd", XSD)
    graph.parse(str(ONTOLOGY), format="xml")
    graph.parse(str(DATA), format="turtle")
    return graph


def resolve_player(graph: Graph, nickname: str) -> tuple[URIRef, str]:
    """Ищет игрока по cs2:nickname или cs2:hasNickname без учёта регистра."""
    target = nickname.strip().casefold()
    exact: list[URIRef] = []
    alias: list[URIRef] = []
    for player in set(graph.subjects(RDF.type, CS2.Player)):
        primary = [str(n) for n in graph.objects(player, CS2.nickname)]
        alternatives = [str(n) for n in graph.objects(player, CS2.hasNickname)]
        if any(name.casefold() == target for name in alternatives):
            alias.append(player)
        elif any(name.casefold() == target for name in primary):
            exact.append(player)
    candidates = exact or alias
    if not candidates:
        raise SystemExit(
            f"Игрок {nickname!r} не найден в графе (cs2:nickname / cs2:hasNickname). "
            "Проверьте написание ника."
        )
    player = sorted(candidates, key=str)[0]
    primary_name = graph.value(player, CS2.nickname)
    return player, str(primary_name) if primary_name is not None else nickname


def run_select(
    graph: Graph,
    query_text: str,
    bindings: dict[str, Node],
) -> tuple[list[str], list[dict[str, str]]]:
    result = graph.query(query_text, initBindings=bindings)
    variables = [str(var) for var in result.vars]
    rows: list[dict[str, str]] = []
    for result_row in result:
        row: dict[str, str] = {}
        for variable, term in zip(result.vars, result_row):
            row[str(variable)] = term_to_text(term)
        rows.append(row)
    return variables, rows


# ---------------------------------------------------------------------------
# Вывод и сохранение


def truncate(value: str, width: int) -> str:
    if len(value) <= width:
        return value
    if width <= 1:
        return value[:width]
    return value[: width - 1] + "…"


def print_table(variables: list[str], rows: list[dict[str, str]], limit: int) -> None:
    if not variables:
        print("(нет колонок)")
        return

    shown = rows if limit <= 0 else rows[:limit]
    max_width = 38
    widths: list[int] = []
    for variable in variables:
        width = len(variable)
        for row in shown:
            width = max(width, len(row.get(variable, "")))
        widths.append(min(width, max_width))

    def render(cells: list[str]) -> str:
        return "  ".join(
            truncate(cell, width).ljust(width) for cell, width in zip(cells, widths)
        ).rstrip()

    print(render(variables))
    print("  ".join("-" * width for width in widths))
    if not rows:
        return
    for row in shown:
        print(render([row.get(variable, "") for variable in variables]))
    if limit > 0 and len(rows) > limit:
        print(f"показано {limit} из {len(rows)} строк;")


def save_result(
    out_dir: Path,
    spec: QuerySpec,
    variables: list[str],
    rows: list[dict[str, str]],
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / f"{spec.qid}.csv"

    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=variables, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({variable: row.get(variable, "") for variable in variables})
    return csv_path


# ---------------------------------------------------------------------------
# main


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Выполняет SPARQL-запросы по компетентностным вопросам CS2 через rdflib.",
    )
    parser.add_argument(
        "-q",
        "--query",
        nargs="+",
        choices=[spec.qid for spec in QUERIES],
        help="Какие запросы выполнить (по умолчанию все: q1..q8).",
    )
    parser.add_argument(
        "--player",
        default=DEFAULT_PLAYER,
        help=f"Ник игрока для Q4 (по умолчанию {DEFAULT_PLAYER}).",
    )
    parser.add_argument(
        "--as-of",
        type=parse_iso_date,
        default=DEFAULT_AS_OF,
        help=f"Дата анализа YYYY-MM-DD (по умолчанию {DEFAULT_AS_OF.isoformat()}).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help=f"Каталог для CSV (по умолчанию {DEFAULT_OUT}).",
    )
    parser.add_argument(
        "--console-rows",
        type=int,
        default=10,
        help="Сколько строк показывать в консоли; 0 — все (по умолчанию 10).",
    )
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="Не сохранять CSV.",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="Показать список запросов и выйти.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    args = parse_args(argv)
    if args.list:
        for spec in QUERIES:
            print(f"{spec.qid}: {spec.title} ({spec.filename})")
        return 0

    selected_ids = args.query or [spec.qid for spec in QUERIES]
    selected = [QUERY_BY_ID[qid] for qid in selected_ids]
    needs_player = any(spec.needs_player for spec in selected)
    if args.as_of > MAX_AS_OF:
        print(
            f"Предупреждение: as-of {args.as_of.isoformat()} позже даты среза данных "
            f"({MAX_AS_OF.isoformat()}); используются последние доступные срезы.",
            file=sys.stderr,
        )

    graph = load_graph()
    dates = ranking_dates(graph)
    player_iri: URIRef | None = None
    player_nick: str | None = None
    if needs_player:
        player_iri, player_nick = resolve_player(graph, args.player)

    print(f"Граф: {len(graph)} триплетов (ontology/ontology.owl + data/cs2_data.ttl)")
    print(f"Дата анализа (as-of): {args.as_of.isoformat()}")
    if player_iri is not None:
        print(f"Игрок для Q4: {player_nick} ({player_iri})")
    if not args.no_save:
        print(f"Каталог результатов: {args.out}")

    base_bindings: dict[str, Node] = {"asOf": date_literal(args.as_of)}

    for spec in selected:
        query_path = QUERY_DIR / spec.filename
        if not query_path.exists():
            raise SystemExit(f"Не найден файл запроса: {query_path}")
        query_text = query_path.read_text(encoding="utf-8")

        variables: list[str]
        rows: list[dict[str, str]]

        if spec.qid == "q4":
            assert player_iri is not None
            bindings = {
                **base_bindings,
                "player": player_iri,
                "twoYearsBefore": date_literal(shift_years(args.as_of, -2)),
            }
            variables, rows = run_select(graph, query_text, bindings)
        elif spec.qid == "q5":
            six_months_before = shift_months(args.as_of, -6)
            bindings = {
                **base_bindings,
                "sixMonthsBefore": date_literal(six_months_before),
            }
            variables, rows = run_select(graph, query_text, bindings)
        elif spec.qid in ("q2", "q3"):
            top_date = latest_on_or_before(dates, args.as_of)
            bindings = {
                **base_bindings,
                "topDate": date_literal(top_date),
            }
            variables, rows = run_select(graph, query_text, bindings)
        elif spec.qid == "q8":
            ninety_days_before = args.as_of - timedelta(days=90)
            base_date = latest_on_or_before(dates, ninety_days_before)
            end_date = latest_on_or_before(dates, args.as_of)
            bindings = {
                **base_bindings,
                "ninetyDaysBefore": date_literal(ninety_days_before),
                "baseDate": date_literal(base_date),
                "endDate": date_literal(end_date),
            }
            variables, rows = run_select(graph, query_text, bindings)
        else:
            variables, rows = run_select(graph, query_text, base_bindings)

        print()
        print(f"{spec.qid.upper()} - {spec.title}")
        print()
        print(f"Строк: {len(rows)}")
        print()
        print_table(variables, rows, args.console_rows)

        if not args.no_save:
            csv_path = save_result(args.out, spec, variables, rows)
            print(f"Сохранено: {csv_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
