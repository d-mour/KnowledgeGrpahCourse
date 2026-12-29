from pathlib import Path

from rdflib import Graph, Namespace, RDF

ROOT = Path(__file__).resolve().parent

EX = Namespace("http://example.org/footballkg#")
ONTOLOGY = ROOT / "football_ontology_hierarchy.ttl"
SEASON_FILES = {
    2024: ROOT / "data/rdf/epl_2024_25.ttl",
    2025: ROOT / "data/rdf/epl_2025_26.ttl",
}


def load_graph():
    graph = Graph()
    graph.bind("ex", EX)
    for path in (ONTOLOGY, *SEASON_FILES.values()):
        graph.parse(path, format="turtle")
    return graph


if __name__ == "__main__":
    graph = load_graph()
    print(f"Загружено RDF-троек: {len(graph)}")
    for name in ("League", "Season", "Team", "Match", "Player"):
        count = sum(1 for _ in graph.subjects(RDF.type, EX[name]))
        print(f"{name}: {count}")
