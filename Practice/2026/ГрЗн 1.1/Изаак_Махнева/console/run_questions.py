import argparse
import sys
from pathlib import Path

import pandas as pd
from rdflib import Graph
from rdflib.namespace import RDF, RDFS

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from competency import QUESTIONS, answer_question, check_fighter, cycle_bouts, labels, present
from ufc_graph import UFC

GRAPH_FILE = ROOT / "data" / "processed" / "ufc-knowledge-graph.ttl"
CONSOLE_ROW_LIMIT = 100


def find_fighter(g, name):
    matches = {s for s, text in g.subject_objects(RDFS.label)
               if str(text).casefold() == name.strip().casefold()
               and (s, RDF.type, UFC["Боец"]) in g}
    if not matches:
        raise ValueError(f"Боец «{name}» не найден. Введите полное имя на русском или английском.")
    if len(matches) > 1:
        raise ValueError(f"Найдено несколько бойцов с именем «{name}». Выберите другого бойца.")
    return matches.pop()


def run_question(g, number, first="Хабиб Нурмагомедов", second="Чарльз Оливейра", fighter="Дастин Порье"):
    bindings = {}
    if number == 1:
        a, b = find_fighter(g, first), find_fighter(g, second)
        bindings = {"первый": a, "второй": b}
        print(f"\nБойцы: {first} и {second}")
    elif number in (5, 7):
        selected = find_fighter(g, fighter)
        check_fighter(g, selected, birthday=number == 7)
        bindings = {"выбранный": selected}
        print(f"\nБоец: {fighter}")

    print(f"\nКВ{number}. {QUESTIONS[number]}")
    print("Выполняется запрос...", flush=True)
    names = labels(g)
    raw = answer_question(g, number, bindings, names=names)
    table = present(raw, names)

    output = ROOT / "data" / "results" / f"cq{number}.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(output, index=False, encoding="utf-8-sig")
    print(f"\nНайдено строк: {len(table)}")
    if table.empty:
        print("По заданным условиям совпадений нет.")
    else:
        print(table.head(CONSOLE_ROW_LIMIT).to_string(index=False, max_colwidth=55, float_format=lambda x: f"{x:.1f}"))
        if len(table) > CONSOLE_ROW_LIMIT:
            print(f"Показаны первые {CONSOLE_ROW_LIMIT} строк.")

    if number == 4 and not raw.empty:
        print("Бои, подтверждающие первый круг:")
        for winner, loser, _, _, fight in cycle_bouts(g, raw.iloc[0]).itertuples(index=False, name=None):
            print(f"{names[winner]} → {names[loser]}: {names[fight]}")

    if number == 5 and not table.empty:
        rates = pd.to_numeric(table["Побед, %"], errors="coerce")
        if rates.notna().any():
            for title, rate in (("Наибольшая", rates.max()), ("Наименьшая", rates.min())):
                stances = table.loc[rates == rate, "Стойка соперника"]
                print(f"{title} доля побед: {rate:.1f}% — {'; '.join(stances)}")
    print(f"Полный ответ: {output}\n")
    return raw


def main():
    parser = argparse.ArgumentParser(description="Семь компетентностных вопросов к графу UFC")
    parser.add_argument("question", nargs="?", type=int, choices=range(1, 8))
    parser.add_argument("--first", default="Хабиб Нурмагомедов")
    parser.add_argument("--second", default="Чарльз Оливейра")
    parser.add_argument("--fighter", default="Дастин Порье")
    args = parser.parse_args()

    if not GRAPH_FILE.exists():
        print("Сначала запустите console/build_graph.py.")
        return 1
    print("Загрузка графа...", flush=True)
    g = Graph()
    g.parse(GRAPH_FILE, format="turtle")
    if not any(g.triples((None, UFC["победил"], None))):
        print("Обновите граф: запустите console/build_graph.py.")
        return 1
    print(f"Граф загружен: {len(g)} триплетов.")

    if args.question:
        try:
            run_question(g, args.question, args.first, args.second, args.fighter)
        except ValueError as error:
            print(error)
            return 1
        return 0

    while True:
        for number, question in QUESTIONS.items():
            print(f"{number}. {question}")
        choice = input("\nНомер вопроса (1–7), 0 — выход: ").strip()
        if choice == "0":
            return 0
        if choice not in {str(n) for n in QUESTIONS}:
            print("Введите число от 0 до 7.\n")
            continue
        number = int(choice)
        first, second, fighter = args.first, args.second, args.fighter
        if number == 1:
            first = input(f"Первый боец [{first}]: ").strip() or first
            second = input(f"Второй боец [{second}]: ").strip() or second
        elif number in (5, 7):
            fighter = input(f"Боец [{fighter}]: ").strip() or fighter
        try:
            run_question(g, number, first, second, fighter)
        except ValueError as error:
            print(f"Ошибка: {error}\n")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        sys.exit(main())
    except (EOFError, KeyboardInterrupt):
        print("\nРабота завершена.")

# Из корня проекта:
# .\.venv\Scripts\python.exe console\run_questions.py
# Сразу выполнить КВ3:
# .\.venv\Scripts\python.exe console\run_questions.py 3
# Из папки console:
# ..\.venv\Scripts\python.exe run_questions.py
