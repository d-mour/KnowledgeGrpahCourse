import json
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import quote

from rdflib import Graph, Literal, Namespace
from rdflib.namespace import DCTERMS, RDFS, SKOS

SRC = Path(__file__).resolve().parent
ROOT = SRC.parent
RDF_DIR = ROOT / "ontology" / "rdf"
SOURCES = ROOT / "data"
QUERIES = ROOT / "queries"
OUTPUT = ROOT / "results"
DEFAULT_ONTOLOGY = ROOT / "ontology" / "Гардероб.ttl"
DEFAULT_GRAPH = SOURCES / "Граф.nt.gz"

WG = Namespace("https://example.org/wardrobe/ontology#")
DATA = Namespace("https://example.org/wardrobe/data/")
VOCAB = Namespace("https://example.org/wardrobe/vocab/fashionpedia/")
FP = Namespace(f"{VOCAB}category/")


@contextmanager
def atomic_output(target):
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, delete=False) as temp:
        path = Path(temp.name)

    try:
        yield path
        if target.exists():
            path.chmod(target.stat().st_mode & 0o777)
        path.replace(target)
    finally:
        path.unlink(missing_ok=True)


def vocabulary():
    source = (SOURCES / "fashionpedia.json").read_bytes()
    manifest = json.loads((SOURCES / "snapshots.json").read_text())
    if sha256(source).hexdigest() != manifest["fashionpedia"]["sha256"]:
        raise ValueError("Изменился исходный словарь Fashionpedia")

    graph = Graph().parse(RDF_DIR / "vocabulary.ttl")
    dictionary = json.loads(source)
    for key, kind in (("categories", "category"), ("attributes", "attribute")):
        for row in dictionary[key]:
            term = VOCAB[f"{kind}/{row['id']}"]
            group = quote(row["supercategory"], safe="")

            graph.add((term, SKOS.prefLabel, Literal(row["name"], lang="en")))
            graph.add((term, SKOS.notation, Literal(str(row["id"]))))
            graph.add((term, DCTERMS.identifier, Literal(row["taxonomy_id"])))
            graph.add((term, SKOS.broader, VOCAB[f"{kind}-group/{group}"]))

    return graph


def sample_graph():
    graph = vocabulary()
    graph.parse(RDF_DIR / "ontology.ttl")
    graph.parse(RDF_DIR / "examples.ttl")
    return graph


def label(graph, value):
    if value is None:
        return "По указанным ролям тип не определён"
    if isinstance(value, Literal):
        return str(value)

    names = sorted(graph.objects(value, RDFS.label), key=str)
    names.extend(sorted(graph.objects(value, SKOS.prefLabel), key=str))
    for name in names:
        if name.language == "ru":
            return str(name)

    return str(names[0]) if names else str(value)
