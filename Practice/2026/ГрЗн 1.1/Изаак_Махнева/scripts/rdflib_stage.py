"""Текущий этап RDFLib: просмотр и проверка заполненного графа без SPARQL."""

from datetime import date, datetime
from decimal import Decimal

import pandas as pd
from rdflib import Literal, URIRef
from rdflib.namespace import OWL, RDF, RDFS, XSD

from ufc_graph import DATA, UFC


def label(graph, term):
    if isinstance(term, Literal):
        value = term.toPython()
        if isinstance(value, (datetime, date)):
            return value.strftime("%d.%m.%Y")
        return float(value) if isinstance(value, Decimal) else value
    values = list(graph.objects(term, RDFS.label))
    preferred = next((v for v in values if v.language == "ru"), values[0] if values else None)
    return str(preferred) if preferred is not None else str(term).split("#")[-1]


def graph_summary(graph, nodes):
    rows = [
        ("Бойцы", len(nodes)),
        ("Бои", len(set(graph.subjects(UFC["частьТурнира"], None)))),
        ("Турниры", len(set(graph.subjects(RDF.type, UFC["Турнир"])))) ,
        ("Страны", len(set(graph.subjects(RDF.type, UFC["Страна"])))) ,
        ("Позиции в рейтинге", len(set(graph.subjects(RDF.type, UFC["ПозицияВРейтинге"])))) ,
        ("Классы онтологии", sum(isinstance(x, URIRef) for x in set(graph.subjects(RDF.type, OWL.Class)))),
        ("Всего RDF-триплетов", len(graph)),
    ]
    return pd.DataFrame(rows, columns=["Содержимое графа", "Количество"])


def fighter_table(graph, fighters):
    properties = {"Дата рождения": "датаРождения", "Рост, см": "ростСм",
                  "Размах рук, см": "размахРукСм", "Стойка": "стойка"}
    rows = []
    for fighter in fighters:
        row = {"Боец": label(graph, fighter)}
        for title, prop in properties.items():
            value = graph.value(fighter, UFC[prop])
            row[title] = label(graph, value) if value is not None else "Неизвестно"
        rows.append(row)
    return pd.DataFrame(rows)


def triple_table(graph, subject, properties=None):
    if properties is None:
        triples = list(graph.triples((subject, None, None)))
    else:
        triples = [(subject, p, o) for p in properties for o in graph.objects(subject, p)]
    return pd.DataFrame([(label(graph, s), "тип (rdf:type)" if p == RDF.type else label(graph, p),
                          label(graph, o)) for s, p, o in triples],
                        columns=["Субъект", "Свойство", "Объект / значение"])


def validate_graph(graph, nodes):
    """Проверки исходных фактов; не выполняют OWL-вывод и не отвечают на КВ."""
    fighters = pd.read_csv(DATA / "fighters.csv", dtype=str).fillna("")
    fights = pd.read_csv(DATA / "fights.csv", dtype=str).fillna("")
    events = pd.read_csv(DATA / "events.csv", dtype=str).fillna("")
    checks = []

    def check(title, condition):
        if not condition:
            raise AssertionError(title)
        checks.append((title, "Пройдено"))

    check("Все бойцы CSV представлены разными RDF-ресурсами",
          len(nodes) == len(fighters) == len(set(nodes.values())) and
          set(graph.subjects(RDF.type, UFC["Боец"])) == set(nodes.values()))
    bouts = set(graph.subjects(UFC["частьТурнира"], None))
    check("Число боёв и турниров совпадает с CSV",
          len(bouts) == len(fights) and len(set(graph.subjects(RDF.type, UFC["Турнир"]))) == len(events))
    check("Каждый бой относится ровно к одному существующему турниру",
          all(len(v := list(graph.objects(b, UFC["частьТурнира"]))) == 1 and
              (v[0], RDF.type, UFC["Турнир"]) in graph for b in bouts))
    known_fighters = set(nodes.values())
    correct_outcomes = True
    correct_participants = True
    for bout in bouts:
        winners = set(graph.objects(bout, UFC["победитель"]))
        losers = set(graph.objects(bout, UFC["проигравший"]))
        explicit = set(graph.objects(bout, UFC["участник"]))
        # В онтологии победитель и проигравший — подсвойства участника.
        participants = winners | losers | explicit
        correct_participants &= len(participants) == 2 and participants <= known_fighters
        outcomes = list(graph.objects(bout, UFC["исход"]))
        correct_outcomes &= len(outcomes) == 1
        if outcomes == [UFC["Победа"]]:
            correct_outcomes &= len(winners) == len(losers) == 1 and winners.isdisjoint(losers)
        else:
            correct_outcomes &= not winners and not losers and len(explicit) == 2
    check("У каждого боя два участника с учётом подсвойств онтологии", correct_participants)
    check("Победитель и проигравший согласованы с исходом боя", correct_outcomes)
    check("У каждого боя указаны категория и способ завершения",
          all(len(list(graph.objects(b, UFC["весоваяКатегория"]))) == 1 and
              len(list(graph.objects(b, UFC["способЗавершения"]))) == 1 for b in bouts))
    expected = {(nodes[r.winner_id], nodes[r.loser_id]) for r in fights.itertuples() if r.outcome == "Win"}
    actual = {(graph.value(b, UFC["победитель"]), graph.value(b, UFC["проигравший"]))
              for b in bouts if graph.value(b, UFC["исход"]) == UFC["Победа"]}
    check("Все пары победитель / проигравший совпадают с CSV", actual == expected)
    types = {"дата": XSD.dateTime, "датаРождения": XSD.dateTime,
             "ростСм": XSD.decimal, "размахРукСм": XSD.decimal,
             "раунд": XSD.positiveInteger, "времяВРаундеСек": XSD.nonNegativeInteger}
    check("Даты и числовые значения имеют типы из онтологии",
          all(isinstance(v, Literal) and v.datatype == datatype and v.toPython() is not None
              for prop, datatype in types.items() for v in graph.objects(None, UFC[prop])))
    for r in fighters.itertuples():
        node = nodes[r.fighter_id]
        for field, prop in (("birth_date", "датаРождения"), ("stance", "стойка"),
                            ("height_cm", "ростСм"), ("reach_cm", "размахРукСм")):
            check_value = bool(getattr(r, field)) == bool(list(graph.objects(node, UFC[prop])))
            if not check_value:
                raise AssertionError(f"Полнота свойства {prop}: {r.name}")
    check("Наличие и пропуски параметров бойцов сохранены при импорте", True)
    return pd.DataFrame(checks, columns=["Проверка", "Результат"])


def completeness(graph, nodes):
    rows = [(title, sum(bool(list(graph.objects(node, UFC[prop]))) for node in nodes.values()), len(nodes))
            for title, prop in [("Дата рождения", "датаРождения"), ("Рост", "ростСм"),
                                ("Размах рук", "размахРукСм"), ("Стойка", "стойка")]]
    return pd.DataFrame(rows, columns=["Параметр", "Известен у бойцов", "Всего бойцов"])
