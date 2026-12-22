"""Семь компетентностных вопросов: запросы SPARQL и оформление ответов."""

from collections import Counter
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pandas as pd
from rdflib import Literal, URIRef
from rdflib.namespace import RDF, RDFS

from ufc_graph import UFC, add_data, load_schema


QUESTIONS = {
    1: "Какие общие соперники есть у двух бойцов, которые не встречались между собой, и как каждый из них провёл эти бои?",
    2: "Какие бойцы победили наибольшее число разных чемпионов UFC и кого именно?",
    3: "Какие бойцы побеждали как минимум двух разных чемпионов UFC, но сами не выигрывали боёв за основной титул UFC?",
    4: "Какие тройки бойцов образуют круг побед в одной весовой категории: А победил Б, Б победил В, В победил А?",
    5: "Против соперников с какой стойкой выбранный боец имеет наибольшую и наименьшую долю побед?",
    6: "Каким бойцам потребовалось меньше всего боёв в UFC до первой победы за основной титул?",
    7: "Как изменились результаты выбранного бойца после достижения 30 лет?",
}

RULES = {
    "участник": """INSERT { ?бой ufc:участник ?боец }
WHERE {
  { ?бой ufc:победитель ?боец }
  UNION
  { ?бой ufc:проигравший ?боец }
}""",
    "победил": """INSERT { ?а ufc:победил ?б }
WHERE { ?бой ufc:победитель ?а ; ufc:проигравший ?б }""",
    "Чемпион": """INSERT { ?боец a ufc:Чемпион }
WHERE { ?бой a ufc:БойЗаТитул ; ufc:победитель ?боец }""",
}

# Внешние параметры передаются через initBindings, без вставки текста в запрос.
QUERIES = {n: (Path(__file__).resolve().parent.parent / "queries" / f"cq{n}.rq").read_text(encoding="utf-8")
           for n in range(1, 8)}


def build_graph():
    graph = load_schema()
    nodes = add_data(graph)
    for rule in RULES.values():
        graph.update(rule, initNs={"ufc": UFC})
    return graph, nodes


def run_query(graph, query, bindings=None):
    result = graph.query(query, initNs={"ufc": UFC, "rdfs": RDFS},
                         initBindings=bindings or {})
    return pd.DataFrame(list(result), columns=[str(v) for v in result.vars])


def bout_result(bout, fighter):
    if bout["исход"] == UFC["Ничья"]:
        return "Ничья"
    if bout["исход"] == UFC["БойНеСостоялся"]:
        return "Без результата"
    return "Победа" if bout["победитель"] == fighter else "Поражение"


def percentage(numerator, denominator):
    if denominator == 0:
        return "—"
    return (Decimal(100 * numerator) / denominator).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def summarize_bouts(frame, fighter, by_age, early_methods=()):
    age_groups = ("До 30 лет", "30 лет и старше")
    groups = {period: Counter() for period in age_groups} if by_age else {}
    for bout in frame.to_dict("records"):
        if by_age:
            fought, born = bout["дата"].toPython(), bout["рождение"].toPython()
            before_birthday = (fought.month, fought.day) < (born.month, born.day)
            age = fought.year - born.year - before_birthday
            group = age_groups[age >= 30]
        else:
            group = bout["стойка"] if pd.notna(bout["стойка"]) else "Неизвестна"
        counts = groups.setdefault(group, Counter())
        outcome = bout_result(bout, fighter)
        counts[outcome] += 1
        if by_age and outcome == "Победа" and bout["способ"] in early_methods:
            counts["Досрочная победа"] += 1

    group_column = "период" if by_age else "стойка"
    columns = [group_column, "боёв", "побед", "поражений", "ничьих", "NC"]
    if by_age:
        columns += ["досрочныхПобед", "победПроц", "досрочныхПроц"]
    else:
        columns += ["победПроц"]

    rows = []
    for group, counts in groups.items():
        wins, losses, draws, nc = (counts[outcome] for outcome in ("Победа", "Поражение", "Ничья", "Без результата"))
        total = wins + losses + draws + nc
        win_rate = "—" if group == "Неизвестна" else percentage(wins, total - nc)
        row = [group, total, wins, losses, draws, nc]
        if by_age:
            early_wins = counts["Досрочная победа"]
            row += [early_wins, win_rate, percentage(early_wins, wins)]
        else:
            row.append(win_rate)
        rows.append(row)
    if not by_age:
        rows.sort(key=lambda row: (-row[1], not isinstance(row[0], URIRef), str(row[0])))
    return pd.DataFrame(rows, columns=columns)


def answer_question(graph, number, bindings=None, query=None, names=None):
    """Выполняет короткий запрос и собирает таблицу компетентностного ответа."""
    query = QUERIES[number] if query is None else query
    if number == 1:
        first, second = bindings["первый"], bindings["второй"]
        if first == second:
            raise ValueError("Выберите двух разных бойцов.")
        if any((fight, UFC["участник"], second) in graph for fight in graph.subjects(UFC["участник"], first)):
            raise ValueError("Эти бойцы встречались в UFC. Для КВ1 выберите другую пару.")
        bouts = pd.concat([run_query(graph, query, {"боец": fighter, "другой": other})
                           for fighter, other in ((first, second), (second, first))])
        bouts["результат"] = [bout_result(row, row["боец"]) for row in bouts.to_dict("records")]
        bouts = bouts.sort_values(["соперник", "дата", "боец", "бой"], na_position="first", ignore_index=True)
        return bouts[["соперник", "боец", "дата", "результат", "способ", "бой"]]

    frame = run_query(graph, query, bindings)
    if number in (2, 3):
        names = labels(graph) if names is None else names
        frame["когоПобедил"] = frame.pop("чемпионы").map(
            lambda iris: "; ".join(sorted({names.get(URIRef(iri), iri) for iri in iris.split()})))
    elif number in (5, 7):
        early_methods = set(graph.subjects(RDF.type, UFC["ДосрочноеЗавершение"])) if number == 7 else ()
        frame = summarize_bouts(frame, bindings["выбранный"], by_age=number == 7, early_methods=early_methods)
    return frame


def cycle_bouts(graph, cycle):
    a, b, c, category = cycle
    rows = []
    for winner, loser in ((a, b), (b, c), (c, a)):
        for fight in graph.subjects(UFC["победитель"], winner):
            if ((fight, UFC["проигравший"], loser) in graph
                    and (fight, UFC["весоваяКатегория"], category) in graph):
                rows.append((winner, loser, graph.value(fight, UFC["дата"]),
                             graph.value(fight, UFC["способЗавершения"]), fight))
    rows.sort(key=lambda row: (str(row[2] or ""), str(row[4])))
    return pd.DataFrame(rows, columns=["победитель", "проигравший", "дата", "способ", "бой"])


def labels(graph):
    result = {}
    for node, label in graph.subject_objects(RDFS.label):
        if node not in result or label.language == "ru":
            result[node] = str(label)
    return result


def present(frame, names):
    def value(item):
        if isinstance(item, URIRef):
            return names.get(item, str(item).split("#")[-1])
        if isinstance(item, Literal):
            item = item.toPython()
        if isinstance(item, (datetime, date)):
            return item.strftime("%d.%m.%Y")
        if isinstance(item, Decimal):
            return float(item)
        return "—" if item is None else item
    result = frame.map(value)
    return result.rename(columns={
        "соперник": "Соперник", "боец": "Боец", "дата": "Дата",
        "результат": "Результат", "способ": "Способ", "бой": "Бой",
        "чемпионов": "Разных чемпионов", "когоПобедил": "Кого победил",
        "категория": "Категория", "стойка": "Стойка соперника",
        "боёв": "Боёв", "побед": "Побед", "поражений": "Поражений",
        "ничьих": "Ничьих", "победПроц": "Побед, %",
        "боёвДоТитула": "Боёв до титула включительно",
        "перваяДата": "Первая титульная победа", "титульныйБой": "Титульный бой",
        "период": "Возраст на дату боя", "досрочныхПобед": "Досрочных побед",
        "досрочныхПроц": "Досрочных среди побед, %",
    })


def check_fighter(graph, node, birthday=False):
    if (node, RDF.type, UFC["Боец"]) not in graph:
        raise ValueError("Боец отсутствует в графе: " + str(node))
    if birthday and not list(graph.objects(node, UFC["датаРождения"])):
        raise ValueError("У выбранного бойца неизвестна дата рождения.")
