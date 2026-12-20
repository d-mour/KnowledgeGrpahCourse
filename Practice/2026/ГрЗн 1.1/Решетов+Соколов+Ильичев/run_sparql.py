#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SPARQL-запросы к графу CS2 через rdflib.

    python run_sparql.py                # прогнать все запросы
    python run_sparql.py 7              # только запрос №7
    python run_sparql.py 1 3 7          # несколько запросов
    python run_sparql.py --list         # список запросов
    python run_sparql.py 1 --all-results # все скины, по одному на строку

Запросы хранятся в папке sparql/*.rq и доступны также для GraphDB.
Скрипт работает по полному cs2_knowledge_graph.ttl. Для вопроса 8 он материализует связи,
выводимые аксиомами owl:inverseOf. Полное OWL 2 RL/RDFS-замыкание можно
запустить флагом --full-reasoning.
"""

import argparse
import sys
import time
from pathlib import Path

from rdflib import Graph, Namespace, URIRef
from rdflib.namespace import OWL


CS2 = Namespace("http://example.org/cs2#")
PROJECT_DIR = Path(__file__).resolve().parent
QUERY_DIR = PROJECT_DIR / "sparql"

Q = []


def q(topic, title, query_file, kind="select"):
    Q.append((len(Q) + 1, topic, title, query_file, kind))


q("FILTER NOT EXISTS", "Скины из кейсов, не входящие ни в одну коллекцию", "01_case_without_collection.rq")
q("FILTER NOT EXISTS", "Коллекции, в которых нет скинов Covert", "02_collections_without_covert.rq")
q("Подзапрос + AVG + FILTER", "Предметы Covert дороже средней цены предметов Covert", "03_covert_above_average.rq")
q("ASK + VALUES + property path", "Есть ли более редкий скин дешевле менее редкого при том же оружии и износе", "04_rarity_price_anomalies.rq", "ask")
q("Пересечение связей", "Скины одновременно из коллекции и сувенирного набора", "05_collection_and_souvenir_drop.rq")
q("Пересечение связей", "Коллекции со скинами, выпадающими из кейсов и сувенирных наборов", "06_collections_case_and_souvenir.rq")
q("GROUP BY + COUNT DISTINCT + HAVING", "Коллекции с пятью и более классами оружия", "07_collections_five_weapon_classes.rq")
q("owl:inverseOf из модели", "Коллекции и число связей containsSkin, выведенных из онтологии", "08_reasoner_contains_skin.rq")
q("Подзапросы + GROUP BY + сравнение", "Износ, у которого больше дорогих скинов StatTrak, чем обычных", "09_wear_stattrak_vs_normal_over_100.rq")


def add_inverse_facts(graph):
    """Материализовать утверждения по аксиомам owl:inverseOf из графа."""
    inverse_axioms = list(graph.subject_objects(OWL.inverseOf))
    inferred_count = 0

    for prop, inverse in inverse_axioms:
        forward_facts = list(graph.triples((None, prop, None)))
        reverse_facts = list(graph.triples((None, inverse, None)))

        for subject, _, obj in forward_facts:
            inferred = (obj, inverse, subject)
            if inferred not in graph:
                graph.add(inferred)
                inferred_count += 1

        for subject, _, obj in reverse_facts:
            inferred = (obj, prop, subject)
            if inferred not in graph:
                graph.add(inferred)
                inferred_count += 1

    return inferred_count


def load_graph(full_reasoning=False, infer_inverse=False):
    graph = Graph()
    graph.bind("cs2", CS2)
    graph.parse(str(PROJECT_DIR / "cs2_ontology.ttl"), format="turtle")
    graph.parse(str(PROJECT_DIR / "cs2_knowledge_graph.ttl"), format="turtle")
    print("Источник данных: cs2_knowledge_graph.ttl")

    if full_reasoning:
        try:
            from owlrl import DeductiveClosure, OWLRL_Semantics
        except ImportError as exc:
            raise SystemExit(
                "Для полного OWL-вывода установите пакет: python -m pip install owlrl"
            ) from exc
        print("Применяю правила OWL 2 RL и RDFS...")
        DeductiveClosure(OWLRL_Semantics, rdfs_closure=True).expand(graph)
    elif infer_inverse:
        count = add_inverse_facts(graph)
        print(f"Применены аксиомы owl:inverseOf: выведено связей {count:,}")

    return graph


def show(result, graph, kind="select", limit=25, all_results=False):
    if kind == "ask":
        print("   ->", "Да" if result.askAnswer else "Нет")
        return

    rows = list(result)
    print(f"   -> {len(rows)} строк")
    all_vars = [str(value) for value in result.vars]
    label_aliases = {
        "skin": "skinName",
        "item": "itemName",
        "collection": "collectionName",
        "weapon": "weaponName",
        "wear": "wearName",
        "quality": "qualityName",
    }
    visible_indexes = [
        i for i, name in enumerate(all_vars)
        if label_aliases.get(name) not in all_vars
    ]
    if rows:
        print("      " + " | ".join(all_vars[i] for i in visible_indexes))
    displayed_rows = rows if all_results else rows[:limit]
    for row in displayed_rows:
        values = []
        for i in visible_indexes:
            value = row[i]
            if value is None:
                values.append("")
            elif isinstance(value, URIRef):
                values.append(value.n3(graph.namespace_manager).replace("\n", " "))
            else:
                values.append(str(value).replace("\r", " ").replace("\n", " "))
        print("      " + " | ".join(values))
    if not all_results and len(rows) > limit:
        print(f"      ... показаны первые {limit} строк")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Запуск SPARQL-запросов к графу CS2.")
    parser.add_argument("numbers", nargs="*", type=int, help="номера запросов; по умолчанию запускаются все")
    parser.add_argument("--query", dest="query_number", type=int, help="запустить один запрос по номеру")
    parser.add_argument("--list", action="store_true", help="показать список запросов")
    parser.add_argument(
        "--all-results",
        action="store_true",
        help="печатать все строки результата, по одной на строку",
    )
    parser.add_argument(
        "--full-reasoning",
        action="store_true",
        help="применить полное OWL 2 RL/RDFS-замыкание; может занять много времени",
    )
    args = parser.parse_args()

    if args.query_number is not None:
        args.numbers.append(args.query_number)

    if args.list:
        for number, topic, title, _, _ in Q:
            print(f"{number:2d}. [{topic}] {title}")
        return

    known_numbers = {number for number, *_ in Q}
    invalid_numbers = sorted(set(args.numbers) - known_numbers)
    if invalid_numbers:
        parser.error(f"нет запросов с номерами: {', '.join(map(str, invalid_numbers))}")

    selected_numbers = set(args.numbers) if args.numbers else known_numbers
    started = time.perf_counter()
    graph = load_graph(
        full_reasoning=args.full_reasoning,
        infer_inverse=8 in selected_numbers,
    )
    print(f"Загружено {len(graph):,} троек за {time.perf_counter() - started:.1f} с\n")

    for number, topic, title, query_file, kind in Q:
        if args.numbers and number not in args.numbers:
            continue
        print(f"{number}. [{topic}] {title}")
        query_started = time.perf_counter()
        query_text = (QUERY_DIR / query_file).read_text(encoding="utf-8")
        result = graph.query(query_text)
        show(result, graph, kind, all_results=args.all_results)
        print(f"   ({time.perf_counter() - query_started:.2f} с)\n")


if __name__ == "__main__":
    main()
