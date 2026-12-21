"""Независимая сверка семи SPARQL-ответов с CSV и граничными примерами."""

import csv
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from rdflib import Graph, Literal
from rdflib.namespace import RDF, XSD

from competency import answer_question, build_graph
from ufc_graph import METHOD, STANCE, UFC, WEIGHT_CLASS

ROOT = Path(__file__).resolve().parent.parent


def read(name):
    with (ROOT / "data" / "processed" / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def percentage(numerator, denominator):
    if not denominator:
        return None
    return (Decimal(1000 * numerator) / denominator).quantize(Decimal(1), rounding=ROUND_HALF_UP) / 10


def number(term):
    return None if str(term) == "—" else Decimal(str(term))


def stats(bouts, fighter):
    result = {"боёв": len(bouts), "побед": 0, "поражений": 0, "ничьих": 0, "NC": 0,
              "досрочныхПобед": 0}
    for bout in bouts:
        if bout["outcome"] == "Draw":
            result["ничьих"] += 1
        elif bout["outcome"] == "NoContest":
            result["NC"] += 1
        elif bout["winner_id"] == fighter:
            result["побед"] += 1
            result["досрочныхПобед"] += bout["method"] in ("KO_TKO", "Submission", "DoctorStoppage")
        else:
            result["поражений"] += 1
    return result


def compare_stats(row, expected, finish=False, unknown=False):
    keys = ["боёв", "побед", "поражений", "ничьих", "NC"]
    if finish:
        keys.append("досрочныхПобед")
    for key in keys:
        assert int(row[key]) == expected[key], (key, row[key], expected[key])
    expected_rate = None if unknown else percentage(expected["побед"], expected["боёв"] - expected["NC"])
    assert number(row["победПроц"]) == expected_rate, (row, expected_rate)
    if finish:
        assert number(row["досрочныхПроц"]) == percentage(expected["досрочныхПобед"], expected["побед"])


def verify_csv():
    fighters = read("fighters")
    fights = read("fights")
    by_id = {x["fighter_id"]: x for x in fighters}
    by_name = {x["name"]: x["fighter_id"] for x in fighters}
    graph, nodes = build_graph()
    reverse = {v: k for k, v in nodes.items()}
    assert len(set(graph.subjects(UFC["частьТурнира"], None))) == len(fights)
    winners = [x for x in fights if x["outcome"] == "Win"]
    champions = {x["winner_id"] for x in winners if x["title_fight"] == "undisputed"}
    assert set(graph.subjects(RDF.type, UFC["Чемпион"])) == {nodes[x] for x in champions}
    won_over = defaultdict(set)
    for bout in winners:
        won_over[bout["winner_id"]].add(bout["loser_id"])
    assert set(graph.subject_objects(UFC["победил"])) == {
        (nodes[a], nodes[b]) for a, losers in won_over.items() for b in losers}

    first, second = by_name["Khabib Nurmagomedov"], by_name["Charles Oliveira"]
    def opponents(fighter):
        return {x["fighter_b_id"] if x["fighter_a_id"] == fighter else x["fighter_a_id"]
                for x in fights if fighter in (x["fighter_a_id"], x["fighter_b_id"])}
    assert second not in opponents(first)
    common = opponents(first) & opponents(second)
    expected = []
    for fighter in (first, second):
        for bout in fights:
            participants = {bout["fighter_a_id"], bout["fighter_b_id"]}
            if fighter not in participants:
                continue
            opponent = next(iter(participants - {fighter}))
            if opponent in common:
                outcome = {"Draw": "Ничья", "NoContest": "Без результата"}.get(
                    bout["outcome"], "Победа" if bout["winner_id"] == fighter else "Поражение")
                expected.append((fighter, opponent, bout["date"], outcome, METHOD[bout["method"]]))
    result = answer_question(graph, 1, {"первый": nodes[first], "второй": nodes[second]})
    actual = [(reverse[r["боец"]], reverse[r["соперник"]], r["дата"].toPython().date().isoformat(),
               str(r["результат"]), str(r["способ"]).split("#")[-1]) for _, r in result.iterrows()]
    assert Counter(actual) == Counter(expected)
    print(f"КВ1: {len(result)} встреч с общими соперниками — OK", flush=True)

    for n in (2, 3):
        expected = {fid: len(losers & champions) for fid, losers in won_over.items()
                    if len(losers & champions) >= (2 if n == 3 else 1) and (n != 3 or fid not in champions)}
        result = answer_question(graph, n)
        actual = {reverse[r["боец"]]: int(r["чемпионов"]) for _, r in result.iterrows()}
        assert actual == expected
        print(f"КВ{n}: {len(result)} бойцов, разные чемпионы и отсутствие титула — OK", flush=True)

    edges = defaultdict(lambda: defaultdict(set))
    for bout in winners:
        edges[bout["weight_class"]][bout["winner_id"]].add(bout["loser_id"])
    expected = set()
    for category, adj in edges.items():
        for a in list(adj):
            for b in adj[a]:
                for c in adj.get(b, set()):
                    if a in adj.get(c, set()) and len({a, b, c}) == 3 and str(nodes[a]) < min(str(nodes[b]), str(nodes[c])):
                        expected.add((a, b, c, WEIGHT_CLASS[category]))
    result = answer_question(graph, 4)
    actual = {(reverse[r["А"]], reverse[r["Б"]], reverse[r["В"]], str(r["категория"]).split("#")[-1])
              for _, r in result.iterrows()}
    assert actual == expected
    assert len(result) == len(actual)
    print(f"КВ4: {len(result)} направленных кругов с общей категорией, без повторов — OK", flush=True)

    fighter = by_name["Dustin Poirier"]
    own = [b for b in fights if fighter in (b["fighter_a_id"], b["fighter_b_id"])]
    groups = defaultdict(list)
    for bout in own:
        opponent = bout["fighter_b_id"] if bout["fighter_a_id"] == fighter else bout["fighter_a_id"]
        stance = STANCE.get(by_id[opponent]["stance"], "Неизвестна")
        groups[stance].append(bout)
    result = answer_question(graph, 5, {"выбранный": nodes[fighter]})
    assert len(result) == len(groups)
    for _, row in result.iterrows():
        stance = str(row["стойка"]).split("#")[-1]
        compare_stats(row, stats(groups[stance], fighter), unknown=stance == "Неизвестна")
    print("КВ5: стойки, исходы и знаменатели процентов — OK", flush=True)

    expected = {}
    for fid in champions:
        first_date = min(b["date"] for b in winners if b["winner_id"] == fid and b["title_fight"] == "undisputed")
        own_bouts = [b for b in fights if fid in (b["fighter_a_id"], b["fighter_b_id"])]
        assert all(b["date"] for b in own_bouts), ("Неизвестная дата у чемпиона", fid)
        # Даты достаточно: у этих чемпионов нет нескольких встреч в день первой титульной победы.
        assert sum(b["date"] == first_date for b in own_bouts) == 1
        expected[fid] = (sum(b["date"] <= first_date for b in own_bouts), first_date)
    result = answer_question(graph, 6)
    actual = {reverse[r["боец"]]: (int(r["боёвДоТитула"]), r["перваяДата"].toPython().date().isoformat())
              for _, r in result.iterrows()}
    assert actual == expected
    print(f"КВ6: {len(result)} чемпионов, первый основной титул и все бои до него — OK", flush=True)

    birthday = date.fromisoformat(by_id[fighter]["birth_date"])
    groups = {"До 30 лет": [], "30 лет и старше": []}
    for bout in own:
        d = date.fromisoformat(bout["date"])
        age = d.year - birthday.year - ((d.month, d.day) < (birthday.month, birthday.day))
        groups["До 30 лет" if age < 30 else "30 лет и старше"].append(bout)
    result = answer_question(graph, 7, {"выбранный": nodes[fighter]})
    assert len(result) == 2
    for _, row in result.iterrows():
        compare_stats(row, stats(groups[str(row["период"])] , fighter), finish=True)
    print("КВ7: возраст на дату боя, обе группы и досрочные победы — OK", flush=True)


def verify_boundaries():
    g = Graph()
    f, o = UFC.test_fighter, UFC.test_opponent
    g.add((f, UFC["датаРождения"], Literal("1990-06-15T00:00:00", datatype=XSD.dateTime)))
    g.add((o, UFC["стойка"], UFC["Левосторонняя"]))
    g.add((UFC["КО_ТКО"], RDF.type, UFC["ДосрочноеЗавершение"]))
    cases = [
        ("2020-06-14", "Win", True),   # за день до 30 лет
        ("2020-06-15", "Win", False),  # ровно 30 лет
        ("2020-06-16", "Draw", False),
        ("2020-06-17", "NoContest", False),
    ]
    for i, (d, outcome, won) in enumerate(cases):
        bout = UFC[f"test_bout_{i}"]
        for p in (f, o):
            g.add((bout, UFC["участник"], p))
        g.add((bout, UFC["дата"], Literal(d + "T00:00:00", datatype=XSD.dateTime)))
        g.add((bout, UFC["исход"], UFC[{"Win": "Победа", "Draw": "Ничья", "NoContest": "БойНеСостоялся"}[outcome]]))
        g.add((bout, UFC["способЗавершения"], UFC["КО_ТКО"]))
        if outcome == "Win":
            g.add((bout, UFC["победитель"], f if won else o))
    result = answer_question(g, 7, {"выбранный": f})
    rows = {str(r["период"]): r for _, r in result.iterrows()}
    assert int(rows["До 30 лет"]["побед"]) == 1
    assert int(rows["30 лет и старше"]["боёв"]) == 3
    assert int(rows["30 лет и старше"]["побед"]) == 0
    assert number(rows["30 лет и старше"]["досрочныхПроц"]) is None
    result = answer_question(g, 5, {"выбранный": f})
    assert number(result.iloc[0]["победПроц"]) == Decimal("33.3")
    # Неизвестная стойка не превращается в поражение и не получает процент.
    g.remove((o, UFC["стойка"], None))
    result = answer_question(g, 5, {"выбранный": f})
    assert str(result.iloc[0]["стойка"]) == "Неизвестна"
    assert number(result.iloc[0]["победПроц"]) is None
    # Нет боёв у бойца с известной датой рождения: две группы, обе без процентов.
    empty = UFC.test_empty
    g.add((empty, UFC["датаРождения"], Literal("1990-01-01T00:00:00", datatype=XSD.dateTime)))
    result = answer_question(g, 7, {"выбранный": empty})
    assert len(result) == 2
    assert all(int(r["боёв"]) == 0 and number(r["победПроц"]) is None for _, r in result.iterrows())
    print("Граничные случаи: день 30-летия, ничья, NC, неизвестная стойка, пустые группы — OK", flush=True)


if __name__ == "__main__":
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    verify_boundaries()
    verify_csv()
