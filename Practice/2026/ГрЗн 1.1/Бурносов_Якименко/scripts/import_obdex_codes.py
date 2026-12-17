"""Import generic ignition/fuel/air-related OBD-II codes from the OBDex JSON catalog."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from urllib.request import Request, urlopen

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCTERMS, OWL, RDF, RDFS, XSD

ROOT = Path(__file__).resolve().parents[1]
OWL_PATH = ROOT / "ontology" / "obd-vehicle-codes.owl"
TTL_PATH = ROOT / "ontology" / "obd-vehicle-codes.ttl"
N = Namespace("https://example.org/obd-vehicle-codes#")
DATA_URL = "https://foerbsnavi.github.io/OBDex/generic.json"
PROJECT_URL = "https://github.com/foerbsnavi/OBDex"
CODE_PATTERN = re.compile(r"^P[0-3][0-9A-F]{3}$")

# These terms are a retrieval filter for the project's scope, not asserted
# classes or causes. The source record's diagnosis remains its own description.
SCOPE_TERMS = (
    "fuel", "injector", "injection", "ignition", "spark", "coil", "misfire",
    "mixture", "lean", "rich", "air/fuel", "fuel/air", "air intake", "throttle",
    "oxygen sensor", "o2 sensor", "mass airflow", "maf sensor", "map sensor",
    "fuel pressure", "fuel pump", "fuel rail", "combustion", "cylinder",
)


def fetch_catalog() -> list[dict]:
    request = Request(DATA_URL, headers={"User-Agent": "itmo-obd-ontology/1.0"})
    with urlopen(request, timeout=60) as response:
        payload = json.load(response)
    if not isinstance(payload, list):
        raise ValueError("OBDex JSON должен содержать список записей")
    return payload


def english_values(value):
    """Return text from a string or the source's localized {en, de} object."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return str(value.get("en", ""))
    return ""


def scope_text(record: dict) -> str:
    parts = [english_values(record.get("title"))]
    parts.extend(str(item).replace("_", " ").replace("-", " ")
                 for item in record.get("affected_components", []) if item)
    return " ".join(parts).casefold()


def relevant(record: dict) -> bool:
    code = str(record.get("code", "")).upper()
    if not CODE_PATTERN.fullmatch(code) or record.get("category") != "powertrain":
        return False
    text = scope_text(record)
    if not any(term in text for term in SCOPE_TERMS):
        return False

    # This project is limited to gasoline engines. Exclude records that the
    # source itself describes only in a diesel context, unless it also names
    # gasoline/petrol applicability.
    full_text = " ".join((text, english_values(record.get("description")))).casefold()
    applicability = record.get("applies_to") or {}
    engine_apps = " ".join(str(value) for value in applicability.get("engines", [])).casefold()
    diesel_only_context = ("diesel" in full_text or "diesel" in engine_apps)
    gasoline_context = any(term in (full_text + " " + engine_apps) for term in ("gasoline", "petrol", "spark-ignition"))
    return not (diesel_only_context and not gasoline_context)


def base_code_values() -> set[str]:
    path = ROOT / "data" / "vehicle_codes.csv"
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return {row["code"].strip().upper() for row in csv.DictReader(stream) if row.get("code")}


def prune_obsolete_imports(graph: Graph, records: list[dict], selected_codes: set[str]) -> int:
    """Remove only stale OBDex-imported individuals, preserving authored and NHTSA data."""
    sources_by_code = {}
    for record in records:
        code = str(record.get("code", "")).upper()
        sources_by_code[code] = {
            URIRef(source) for source in record.get("sources", [])
            if isinstance(source, str) and source.startswith(("https://", "http://"))
        }

    protected = base_code_values()
    removed = 0
    obdex_sources = {URIRef(PROJECT_URL), URIRef(DATA_URL)}

    # Clean up records written by the first importer revision, which added
    # their code IRI but did not yet materialize the codeValue property.
    for code_iri in list(graph.subjects(RDF.type, N.DiagnosticCode)):
        local = str(code_iri).rsplit("#", 1)[-1].upper()
        has_value = any(graph.objects(code_iri, N.codeValue))
        if (not has_value and CODE_PATTERN.fullmatch(local)
                and local not in protected
                and not any(graph.subjects(N.mentionsCode, code_iri))):
            graph.remove((code_iri, None, None))
            removed += 1

    obdex_subjects = (
        set(graph.subjects(DCTERMS.source, URIRef(PROJECT_URL)))
        | set(graph.subjects(DCTERMS.source, URIRef(DATA_URL)))
    )
    for code_iri in obdex_subjects:
        code_value = str(next(iter(graph.objects(code_iri, N.codeValue)),
                               str(code_iri).rsplit("#", 1)[-1])).upper()
        if code_value in selected_codes:
            continue
        for source in obdex_sources | sources_by_code.get(code_value, set()):
            graph.remove((code_iri, DCTERMS.source, source))
        referenced_by_report = any(graph.subjects(N.mentionsCode, code_iri))
        if code_value in protected:
            continue
        if referenced_by_report:
            # Keep the mention and the code identifier, but not OBDex text for
            # an entry that no longer matches the project's gasoline scope.
            graph.remove((code_iri, N.definitionText, None))
            for label in list(graph.objects(code_iri, RDFS.label)):
                if getattr(label, "language", None) == "en":
                    graph.remove((code_iri, RDFS.label, label))
        else:
            graph.remove((code_iri, None, None))
            removed += 1
    return removed


def existing_code_iri(graph: Graph, code_value: str):
    matches = {subject for subject, _, value in graph.triples((None, N.codeValue, None))
               if str(value).upper() == code_value}
    if len(matches) > 1:
        raise ValueError(f"В онтологии несколько индивидов со значением {code_value}")
    return next(iter(matches), N[code_value])


def add_diagnostic_details(graph: Graph, code, record: dict) -> None:
    """Keep the catalog's wording and attach details to the existing code."""
    for prop, label in (
        (N.symptomText, "описание симптома"),
        (N.possibleCauseText, "описание возможной причины"),
        (N.affectedComponentText, "компонент по каталогу"),
    ):
        graph.add((prop, RDF.type, OWL.DatatypeProperty))
        graph.add((prop, RDFS.label, Literal(label, lang="ru")))
        graph.add((prop, RDFS.domain, N.DiagnosticCode))
        graph.add((prop, RDFS.range, RDF.langString))

    for symptom in record.get("symptoms", []):
        value = english_values(symptom).strip()
        if value and not value.lower().startswith(("safety note:", "warning:", "do not ", "note:")):
            graph.add((code, N.symptomText, Literal(value, lang="en")))
    for cause in record.get("common_causes", []):
        value = english_values(cause.get("label")).strip()
        if value:
            graph.add((code, N.possibleCauseText, Literal(value, lang="en")))
    for component in record.get("affected_components", []):
        if isinstance(component, str) and component.strip():
            value = component.strip().replace("_", " ")
            graph.add((code, N.affectedComponentText, Literal(value, lang="en")))


def add_record(graph: Graph, record: dict) -> tuple[str, bool]:
    code_value = str(record.get("code", "")).upper()
    if not CODE_PATTERN.fullmatch(code_value):
        raise ValueError(f"Некорректный generic powertrain DTC: {code_value!r}")

    code = existing_code_iri(graph, code_value)
    is_new = not any(graph.triples((code, RDF.type, N.DiagnosticCode)))
    graph.add((code, RDF.type, OWL.NamedIndividual))
    graph.add((code, RDF.type, N.DiagnosticCode))
    graph.set((code, N.codeValue, Literal(code_value, datatype=XSD.string)))

    title = english_values(record.get("title")).strip()
    description = english_values(record.get("description")).strip()
    if title and not any(graph.objects(code, RDFS.label)):
        graph.add((code, RDFS.label, Literal(f"{code_value} — {title}", lang="en")))
    # Do not replace project-authored Russian descriptions or existing code
    # labels. The external text is added only when the code has no description.
    if description and not any(graph.objects(code, N.definitionText)):
        graph.add((code, N.definitionText, Literal(description, datatype=XSD.string)))

    graph.add((code, DCTERMS.source, URIRef(PROJECT_URL)))
    graph.add((code, DCTERMS.source, URIRef(DATA_URL)))
    add_diagnostic_details(graph, code, record)
    for source in record.get("sources", []):
        if isinstance(source, str) and source.startswith(("https://", "http://")):
            graph.add((code, DCTERMS.source, URIRef(source)))
    return code_value, is_new


def main():
    records = fetch_catalog()
    selected = [record for record in records if relevant(record)]
    if not selected:
        raise RuntimeError("В каталоге не найдено кодов по фильтру зажигания/топливоподачи/впуска")

    graph = Graph().parse(OWL_PATH)
    graph.bind("obd", N)
    selected_codes = {str(record["code"]).upper() for record in selected}
    removed_count = prune_obsolete_imports(graph, records, selected_codes)
    new_count = 0
    for record in selected:
        _, is_new = add_record(graph, record)
        new_count += int(is_new)

    graph.serialize(OWL_PATH, format="xml")
    graph.serialize(TTL_PATH, format="turtle")
    print(f"Записей в каталоге OBDex: {len(records)}")
    print(f"Отобрано кодов силового агрегата по тематике проекта: {len(selected)}")
    print(f"Новых кодов добавлено: {new_count}; существующие описания сохранены")
    if removed_count:
        print(f"Удалено устаревших OBDex-записей вне текущей выборки: {removed_count}")
    print(f"Сохранено: {OWL_PATH.relative_to(ROOT)} и {TTL_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
