import sys
from pathlib import Path

from rdflib import Graph
from rdflib.namespace import RDF

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from ufc_graph import UFC, add_data
from rdflib_stage import label, validate_graph

GRAPH_FILE = ROOT / "data" / "processed" / "ufc-knowledge-graph.ttl"


def main():
    g = Graph()
    g.parse(ROOT / "ontology" / "ufc-ontology.ttl", format="turtle")
    g.bind("ufc", UFC)
    print(f"Онтология загружена: {len(g)} триплетов.")

    fighters = add_data(g)
    print(f"После добавления данных: {len(g)} триплетов.")

    for property in (UFC["победитель"], UFC["проигравший"]):
        for fight, fighter in list(g.subject_objects(property)):
            g.add((fight, UFC["участник"], fighter))

    for fight, winner in g.subject_objects(UFC["победитель"]):
        loser = g.value(fight, UFC["проигравший"])
        g.add((winner, UFC["победил"], loser))

    for fight in g.subjects(RDF.type, UFC["БойЗаТитул"]):
        winner = g.value(fight, UFC["победитель"])
        if winner is not None:
            g.add((winner, RDF.type, UFC["Чемпион"]))

    print(f"Бойцов: {len(fighters)}")
    print(f"Боёв: {len(set(g.subjects(UFC['частьТурнира'], None)))}")
    print(f"Турниров: {len(set(g.subjects(RDF.type, UFC['Турнир'])))}")
    print(f"Всего триплетов после трёх правил: {len(g)}")
    print("\nПроверки:")
    print(validate_graph(g, fighters).to_string(index=False))

    khabib = UFC["Хабиб_Нурмагомедов"]
    poirier = UFC["Дастин_Порье"]
    fight = next(f for f in g.subjects(UFC["победитель"], khabib)
                 if (f, UFC["проигравший"], poirier) in g)
    print("\nПример фактов из графа:")
    for property in ("победитель", "проигравший", "дата", "весоваяКатегория", "способЗавершения"):
        value = g.value(fight, UFC[property])
        print(f"{label(g, fight)} → {property} → {label(g, value)}")

    g.serialize(destination=GRAPH_FILE, format="turtle")
    print(f"\nГраф сохранён: {GRAPH_FILE}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()

# Из корня проекта:
# .\.venv\Scripts\python.exe console\build_graph.py
# Из папки console:
# ..\.venv\Scripts\python.exe build_graph.py
