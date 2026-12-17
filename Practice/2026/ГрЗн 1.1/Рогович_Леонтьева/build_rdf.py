"""Сборка графа из схемы и локальной выгрузки ORC за 2019 год."""
import ast
import json
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean, median, stdev
from tempfile import NamedTemporaryFile

from rdflib import BNode, Graph, Literal, Namespace, OWL, RDF, RDFS, XSD
from rdflib.collection import Collection

HERE = Path(__file__).resolve().parent
SAIL = Namespace("http://example.org/sailing-ontology#")
BOAT_CLASSES = {
    "J 70": "J70", "J-70": "J70", "J-70 ONE DESIGN": "J70",
    "LASER SB 20": "SB20", "SB 20": "SB20", "SB20": "SB20", "SB20 ONE DESIGN": "SB20",
}
SIZE_FIELDS = {
    "loa": "lengthOverall", "beam": "beam", "draft": "draft",
    "displacement": "displacement", "genoa": "genoaArea", "main": "mainSailArea",
    "spinnaker": "symmetricSpinnakerArea", "spinnaker_asym": "asymmetricSpinnakerArea",
    "crew": "crewWeight", "wetted_surface": "wettedSurface",
}
VMG_FIELDS = {
    "beat_angle": "beatAngle", "beat_vmg": "beatVMG",
    "run_angle": "runAngle", "run_vmg": "runVMG",
}


def decimal(value):
    return Literal(str(value), datatype=XSD.decimal)


def individual(graph, name, class_iri):
    node = SAIL[name]
    graph.add((node, RDF.type, OWL.NamedIndividual))
    graph.add((node, RDF.type, class_iri))
    return node


def add_yacht(graph, row, boat_class, slug, source):
    boat = row["boat"]
    yacht = individual(graph, f"Yacht_{slug}", SAIL[boat_class])
    graph.add((yacht, SAIL.boatName, Literal(row["name"])))
    graph.add((yacht, SAIL.sailNumber, Literal(row["sailnumber"])))
    graph.add((yacht, SAIL.countryCode, Literal(row["country"])))

    record = individual(graph, f"ORC_{slug}", SAIL.ORCRecord)
    graph.add((yacht, SAIL.hasORCRecord, record))
    graph.add((record, SAIL.hasDataSource, source))
    graph.add((record, SAIL.sourceBoatType, Literal(boat["type"])))
    graph.add((record, SAIL.builderName, Literal(boat["builder"])))
    graph.add((record, SAIL.designerName, Literal(boat["designer"])))
    graph.add((record, SAIL.buildYear, Literal(int(boat["year"]))))
    for field, prop in SIZE_FIELDS.items():
        graph.add((record, SAIL[prop], decimal(boat["sizes"][field])))
    for prop in ("gph", "osn"):
        graph.add((record, SAIL[prop], decimal(row["rating"][prop])))
    return yacht, record


def add_predictions(graph, record, slug, boat_class, vpp, speeds_by_condition):
    # Один столбец поляры соответствует одной скорости истинного ветра.
    for index, wind in enumerate(vpp["speeds"]):
        vmg = individual(graph, f"VMG_{slug}_TWS{wind}", SAIL.VMGResult)
        graph.add((record, SAIL.hasVMGResult, vmg))
        graph.add((vmg, SAIL.isVMGResultOf, record))
        graph.add((vmg, SAIL.trueWindSpeed, decimal(wind)))
        for field, prop in VMG_FIELDS.items():
            graph.add((vmg, SAIL[prop], decimal(vpp[field][index])))

        for angle in vpp["angles"]:
            speed = vpp[angle][index]
            point = individual(graph, f"PP_{slug}_TWS{wind}_TWA{angle}", SAIL.PolarPoint)
            graph.add((record, SAIL.hasPolarPoint, point))
            graph.add((point, SAIL.isPolarPointOf, record))
            graph.add((point, SAIL.trueWindSpeed, decimal(wind)))
            graph.add((point, SAIL.trueWindAngle, decimal(angle)))
            graph.add((point, SAIL.boatSpeed, decimal(speed)))
            speeds_by_condition[boat_class, wind, angle].append(speed)


def add_statistics(graph, speeds_by_condition, distinct_profiles):
    for (boat_class, wind, angle), speeds in speeds_by_condition.items():
        stat = individual(graph, f"Stat_{boat_class}_TWS{wind}_TWA{angle}", SAIL.SpeedStatistic)
        graph.add((stat, SAIL.statYachtClass, Literal(boat_class)))
        graph.add((stat, SAIL.trueWindSpeed, decimal(wind)))
        graph.add((stat, SAIL.trueWindAngle, decimal(angle)))
        graph.add((stat, SAIL.recordCount, Literal(len(speeds))))
        graph.add((stat, SAIL.distinctRecordCount, Literal(len(distinct_profiles[boat_class]))))
        graph.add((stat, SAIL.medianSpeed, decimal(median(speeds))))
        graph.add((stat, SAIL.meanSpeed, decimal(f"{mean(speeds):.4f}")))
        graph.add((stat, SAIL.minSpeed, decimal(min(speeds))))
        graph.add((stat, SAIL.maxSpeed, decimal(max(speeds))))
        if len(speeds) > 1:
            graph.add((stat, SAIL.stdDevSpeed, decimal(f"{stdev(speeds):.4f}")))


def build_graph():
    graph = Graph()
    graph.parse(HERE / "sailing_schema.ttl", format="turtle")
    source = individual(graph, "ORC_Data_ALL2019", SAIL.DataSource)
    graph.add((source, RDFS.label, Literal("ORC ALL2019 (github.com/jieter/orc-data)")))
    graph.add((source, RDFS.comment, Literal("Расчётные прогнозы VPP, не измерения на воде.", lang="ru")))

    rows = ast.literal_eval((HERE / "ALL2019.json").read_text(encoding="utf-8"))
    yachts = {}
    speeds_by_condition = defaultdict(list)
    distinct_profiles = defaultdict(set)
    for row in rows:
        boat_class = BOAT_CLASSES.get(row["boat"]["type"])
        if boat_class is None:
            continue
        slug = re.sub(r"[^A-Za-z0-9]+", "_", row["sailnumber"]).strip("_")
        if slug in yachts:
            raise ValueError(f"Повтор идентификатора яхты: {slug}")
        yacht, record = add_yacht(graph, row, boat_class, slug, source)
        yachts[slug] = yacht
        vpp = row["vpp"]
        add_predictions(graph, record, slug, boat_class, vpp, speeds_by_condition)
        profile = json.dumps({str(key): value for key, value in vpp.items()}, sort_keys=True)
        distinct_profiles[boat_class].add(profile)

    distinct_yachts = BNode()
    members = BNode()
    Collection(graph, members, list(yachts.values()))
    graph.add((distinct_yachts, RDF.type, OWL.AllDifferent))
    graph.add((distinct_yachts, OWL.distinctMembers, members))
    add_statistics(graph, speeds_by_condition, distinct_profiles)
    return graph


if __name__ == "__main__":
    graph = build_graph()
    output = HERE / "sailing_yachts_populated.ttl"
    turtle = graph.serialize(format="turtle", encoding="utf-8")
    with NamedTemporaryFile(dir=HERE, delete=False) as temporary:
        temporary.write(turtle)
    Path(temporary.name).replace(output)
    print(f"{output.name} — {len(graph)} троек")
