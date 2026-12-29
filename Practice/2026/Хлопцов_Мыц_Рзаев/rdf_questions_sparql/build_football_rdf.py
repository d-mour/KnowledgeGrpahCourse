from pathlib import Path
from tempfile import TemporaryDirectory

from rdflib import RDF

from football_graph import EX, ROOT, SEASON_FILES
from football_derived import enrich_season
from football_model import map_season
from football_rdf import season_to_graph
from validate_football_graph import validate_graph
from parsers import football_data_co_uk, transfermarkt


def write_season(year, output):
    csv_path = ROOT / f"data/raw/football-data.co.uk/E0_{year}.csv"
    archive = ROOT / "data/raw/transfermarkt/archive"

    results = football_data_co_uk.read_matches(csv_path)
    matches = transfermarkt.read_matches(archive, year)
    season = map_season(results, matches, year)
    enrich_season(season)
    graph = season_to_graph(season)

    print(f"Проверка наполнения: {validate_graph(graph)}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as directory:
        temp = Path(directory) / output.name
        graph.serialize(destination=temp, format="turtle")
        temp.replace(output)
    print(f"Матчей: {sum(1 for _ in graph.subjects(RDF.type, EX.Match))}")
    print(f"RDF-троек: {len(graph)}")
    print(output)


if __name__ == "__main__":
    for year, output in SEASON_FILES.items():
        write_season(year, output)
