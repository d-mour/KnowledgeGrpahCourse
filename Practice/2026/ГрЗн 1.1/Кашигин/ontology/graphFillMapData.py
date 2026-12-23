import json
import re
from rdflib import Graph, Namespace, Literal, URIRef
from rdflib.namespace import RDF, OWL, RDFS, XSD

g = Graph()
g.parse("Ontology_MarverRivalsBase.rdf", format="xml")
NS = Namespace("http://www.semanticweb.org/eviljellyfish/ontologies/2026/11/untitled-ontology-16#")

GAMEMODES = {
    "Convoy" : NS.GameModeConvoy,
    "Convergence" : NS.GameModeConvergence,
    "Domination" : NS.GameModeDomination
}

ENVIRONMENT_TAGS = {
    "chokepoint" : NS.Chokepoint,
    "highGround" : NS.HighGround,
    "pit" : NS.Pit,
    "openArea" : NS.OpenArea,
    "flankRoutes" : NS.FlankRoutes,
    "coverDense" : NS.CoverDense,
    "steepIncline" : NS.SteepIncline,
    "dynamicGeometry" : NS.DynamicGeometry,
    "teleporters" : NS.Teleporters,
    "mapScanMechanic" : NS.MapScanMechanic,
    "tightCorners" : NS.TightCorners,
    "blindSpots" : NS.BlindSpots,
    "crossfireAngles" : NS.CrossfireAngles,
    "longSightlines" : NS.LongSightlines
}

def create_uri(prefix: str, value: str) -> URIRef:
    clean = re.sub(r'[^a-zA-Z0-9_]', '_', value.strip())
    clean = re.sub(r'_+', '_', clean).strip('_')
    return NS[f"{prefix}_{clean}"]

with open("../rawdata/json/maps.json", "r", encoding="utf-8") as f:
    records = json.load(f)

for item in records:
    map_name = item.get("mapName")
    map_uri = create_uri("Map", map_name)
    # print(f"{map_uri}\n")
    g.add((map_uri, RDF.type, OWL.NamedIndividual))
    g.add((map_uri, RDF.type, NS.Map))
    g.add((map_uri, RDFS.label, Literal(map_name, lang="en")))
    g.add((map_uri, NS.hasMap, map_uri))

    mode_name = item.get("mode")
    if mode_name:
        g.add((map_uri, NS.hasGameMode, GAMEMODES[mode_name]))

    cp_count = item.get("checkpointCount")
    if cp_count is not None:
        g.add((map_uri, NS.hasCheckpointCount, Literal(int(cp_count), datatype=XSD.integer)))

    for checkpoint in item.get("checkpoints"):
        stage_uri = create_uri("MapStage" + str(checkpoint.get("checkpointOrder")), map_name)
        # print(f"{stage_uri}\n")
        g.add((stage_uri, RDF.type, OWL.NamedIndividual))
        g.add((stage_uri, RDF.type, NS.MapStage))
        g.add((map_uri, NS.hasMapStage, stage_uri))
        g.add((stage_uri, NS.partOfMap, map_uri))
        for tag in checkpoint.get("checkpointTags"):
            g.add((stage_uri, NS.hasEnvironment, ENVIRONMENT_TAGS[tag]))

g.serialize(destination="Ontology_MarvelRivalsFilledWithMaps.rdf", format="xml")
print(f"Готово! Всего триплетов в графе: {len(g)}")