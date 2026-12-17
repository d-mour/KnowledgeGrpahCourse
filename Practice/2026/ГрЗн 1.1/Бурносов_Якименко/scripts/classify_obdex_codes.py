"""Create a reviewable, title-based specificity classification for OBDex codes."""
from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCTERMS, OWL, RDF, RDFS

ROOT = Path(__file__).resolve().parents[1]
OWL_PATH = ROOT / "ontology" / "obd-vehicle-codes.owl"
TTL_PATH = ROOT / "ontology" / "obd-vehicle-codes.ttl"
REPORT_PATH = ROOT / "reports" / "obdex_specificity_classification.csv"
N = Namespace("https://example.org/obd-vehicle-codes#")
OBDEX = "https://github.com/foerbsnavi/OBDex"

SPECIFICITY = {
    N.GeneralCode: "Общий код",
    N.SystemSpecificCode: "Код с указанием системы",
    N.ComponentSpecificCode: "Код с указанием компонента",
    N.ElementSpecificCode: "Код с указанием конкретного элемента",
}
ELEMENT_PATTERN = re.compile(
    r"\b(?:bank|cylinder)\s*(?:number\s*)?[1-9]\b"
    r"|\bsensor\s*[1-9]\b|\bcircuit\b|\b(primary|secondary) circuit\b",
    re.IGNORECASE,
)
COMPONENT_TERMS = (
    "sensor", "injector", "injection valve", "pump", "rail", "regulator",
    "coil", "spark plug", "valve", "catalyst", "catalytic converter", "turbocharger",
    "supercharger", "throttle", "maf", "map", "camshaft", "crankshaft",
    "manifold absolute pressure", "barometric pressure", "pressure sensor",
    "temperature sensor", "egr", "evap", "thermostat", "filter", "actuator", "solenoid",
)
SYSTEM_TERMS = (
    "fuel system", "ignition system", "air system", "air/fuel", "fuel/air",
    "fuel trim", "fuel pressure", "fuel control", "fuel delivery", "fuel temperature",
    "intake air temperature", "coolant temperature", "mixture", "emission control system",
    "powertrain system",
)
METHOD_NOTE = (
    "Предварительно классифицировано скриптом по английскому заголовку OBDex; "
    "результат требует предметной проверки."
)


def get_label(graph: Graph, code) -> str:
    labels = list(graph.objects(code, RDFS.label))
    english = next((str(label) for label in labels if getattr(label, "language", None) == "en"), "")
    label = english or (str(labels[0]) if labels else str(code).rsplit("#", 1)[-1])
    return re.sub(r"^P[0-9A-F]{4}\s*[—-]\s*", "", label, flags=re.IGNORECASE)


def infer_specificity(title: str):
    normalized = " ".join(title.casefold().replace("/", " / ").split())
    if ELEMENT_PATTERN.search(normalized):
        return N.ElementSpecificCode, "найдены банк, цилиндр, номер датчика или цепь"
    if any(term in normalized for term in COMPONENT_TERMS):
        return N.ComponentSpecificCode, "в названии указан компонент"
    if any(term in normalized for term in SYSTEM_TERMS):
        return N.SystemSpecificCode, "в названии указана система или состав смеси"
    return N.GeneralCode, "название не содержит распознанного указания на систему/компонент"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Записать предварительные классы в OWL/Turtle")
    args = parser.parse_args()

    graph = Graph().parse(OWL_PATH)
    selected = sorted(
        {code for code in graph.subjects(N.codeValue, None)
         if (code, DCTERMS.source, URIRef(OBDEX)) in graph},
        key=lambda code: str(code),
    )
    if not selected:
        raise RuntimeError("В графе нет кодов, импортированных из OBDex")

    annotations = [N.classificationMethod]
    for prop in annotations:
        graph.add((prop, RDF.type, OWL.AnnotationProperty))
        graph.set((prop, RDFS.label, Literal("метод классификации", lang="ru")))

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    counts = {name: 0 for name in SPECIFICITY.values()}
    manual_count = 0
    applied = 0
    for code in selected:
        code_value = str(next(iter(graph.objects(code, N.codeValue))))
        title = get_label(graph, code)
        current = [cls for cls in SPECIFICITY if (code, RDF.type, cls) in graph]
        already_auto = any(graph.objects(code, N.classificationMethod))
        if current and not already_auto:
            category = SPECIFICITY[current[0]]
            rule = "сохранена существующая ручная классификация"
            status = "manual"
            manual_count += 1
        else:
            cls, rule = infer_specificity(title)
            category = SPECIFICITY[cls]
            status = "эвристическая" if already_auto or args.apply else "предложена"
            if args.apply:
                for existing in SPECIFICITY:
                    graph.remove((code, RDF.type, existing))
                graph.add((code, RDF.type, cls))
                graph.set((code, N.classificationMethod, Literal(METHOD_NOTE, lang="ru")))
                applied += 1
        counts[category] += 1
        rows.append({
            "code": code_value,
            "title_en": title,
            "specificity_class": next(name for name, label in SPECIFICITY.items() if label == category).split("#")[-1],
            "category_ru": category,
            "status": status,
            "rule": rule,
        })

    with REPORT_PATH.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["code", "title_en", "specificity_class", "category_ru", "status", "rule"])
        writer.writeheader()
        writer.writerows(rows)

    if args.apply:
        graph.bind("obd", N)
        graph.serialize(OWL_PATH, format="xml")
        graph.serialize(TTL_PATH, format="turtle")
        print(f"Записано предварительных классификаций: {applied}")
    else:
        print("Режим предварительного просмотра; онтология не изменена.")
    print(f"Кодов OBDex в отчёте: {len(rows)}")
    print(f"Сохранено ручных классификаций: {manual_count}")
    for label, count in counts.items():
        print(f"{label}: {count}")
    print(f"Таблица: {REPORT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
