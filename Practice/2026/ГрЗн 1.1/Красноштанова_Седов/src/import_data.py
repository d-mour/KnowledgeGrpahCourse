"""Собрать RDF-граф из комплектов Polyvore и FashionStylist."""

import argparse
import csv
import gzip
import json
import tarfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.graph import DATASET_DEFAULT_GRAPH_ID
from rdflib.namespace import DCTERMS, RDF, RDFS, SKOS
from rdflib.parser import InputSource

from catalog_mapping import POLYVORE_IDS, stylist_category
from wardrobe import (
    DATA,
    DEFAULT_GRAPH,
    FP,
    RDF_DIR,
    SOURCES,
    WG,
    atomic_output,
    sample_graph,
)

SCHEMA = Namespace("https://schema.org/")
LOCAL = Namespace("https://example.org/wardrobe/vocab/local/")


@dataclass(frozen=True)
class Item:
    key: str
    title: str
    source_category: str
    category: int | None


@dataclass
class Outfit:
    key: str
    title: str
    dataset: URIRef
    source_url: str
    entries: list[tuple[int, str, Item]]


def new_graph():
    return Graph(store="Oxigraph", identifier=DATASET_DEFAULT_GRAPH_ID)


def load_corpus(path):
    graph = new_graph()
    with gzip.open(path, "rb") as stream:
        source = InputSource()
        source.setByteStream(stream)
        graph.parse(source=source, format="ox-nt", transactional=False)
    return graph


def check_file(path, metadata, fetch):
    if path.is_file():
        if sha256(path.read_bytes()).hexdigest() != metadata["sha256"]:
            raise ValueError(f"Изменился исходный файл: {path.name}")
        return

    if not fetch:
        raise FileNotFoundError(f"{path}: для загрузки укажите --fetch")

    with urlopen(metadata["url"], timeout=60) as response:
        data = response.read()
    if sha256(data).hexdigest() != metadata["sha256"]:
        raise ValueError(f"Контрольная сумма загрузки не совпала: {path.name}")

    with atomic_output(path) as temporary:
        temporary.write_bytes(data)


def check_sources(raw, fetch=False):
    manifest = json.loads((SOURCES / "snapshots.json").read_text())
    check_file(SOURCES / "fashionpedia.json", manifest["fashionpedia"], fetch)
    for name, metadata in manifest["datasets"].items():
        check_file(raw / name, metadata, fetch)
    return manifest["datasets"]


def add_source_category(graph, source, code, name):
    category = DATA[f"{source}/category/{code}"]
    graph.add((category, RDF.type, SKOS.Concept))
    graph.add((category, SKOS.notation, Literal(code)))
    if name:
        graph.add((category, SKOS.prefLabel, Literal(name, lang="en")))
    return category


def add_item(graph, item, dataset, raw_category, in_outfit=True):
    node = DATA[item.key]
    graph.add((node, RDF.type, SCHEMA.Product))
    graph.add((node, DCTERMS.identifier, Literal(item.key)))
    graph.add((node, DCTERMS.isPartOf, dataset))
    graph.add((node, DCTERMS.type, raw_category))
    if item.title:
        graph.add((node, RDFS.label, Literal(item.title, lang="en")))

    if item.category is not None:
        graph.add((node, RDF.type, WG.ItemDescription))
        graph.add((node, WG.hasCategory, FP[str(item.category)]))
        graph.add((node, WG.sourceDataset, dataset))
        if in_outfit:
            graph.add((node, RDF.type, WG.ReferenceItem))

    return node


def entry_roles(item, items, allowed):
    roles = allowed[item.category]
    if len(roles) == 1 or item.category in (10, 11):
        return roles
    if item.source_category == "inner_top":
        return (WG.BaseUpper,)

    tops = [other for other in items if other.category in (0, 1, 2, 10, 11)]
    if item.source_category == "mid_layer_top":
        for other in tops:
            if other.key != item.key and (
                other.source_category == "inner_top" or other.category in (10, 11)
            ):
                return (WG.MidLayer,)

    if len(tops) == 1:
        return (WG.BaseUpper,)
    return ()


def write_look(graph, outfit, allowed, curated):
    node = DATA[outfit.key]
    graph.add((node, RDF.type, SCHEMA.ItemList))
    graph.add((node, DCTERMS.isPartOf, outfit.dataset))
    graph.add((node, DCTERMS.source, URIRef(outfit.source_url)))
    graph.add((node, DCTERMS.identifier, Literal(outfit.key)))
    if outfit.title:
        graph.add((node, RDFS.label, Literal(outfit.title, lang="en")))

    counts = Counter(outfits=1, entries=len(outfit.entries), entries_with_roles=0)
    items = [item for _, _, item in outfit.entries]
    for position, entry_key, item in outfit.entries:
        entry = DATA[entry_key]
        product = DATA[item.key]
        graph.add((node, SCHEMA.itemListElement, entry))
        graph.add((entry, RDF.type, SCHEMA.ListItem))
        graph.add((entry, SCHEMA.position, Literal(position)))
        graph.add((entry, SCHEMA.item, product))

        if item.category is None:
            counts["no_shared_category"] += 1
            continue

        roles = curated.get(entry) or entry_roles(item, items, allowed)
        if not roles:
            counts["ambiguous_role"] += 1
            continue
        if not allowed[item.category].issuperset(roles):
            raise ValueError(f"Недопустимая роль в позиции {entry_key}")

        graph.add((node, WG.hasEntry, entry))
        graph.add((entry, RDF.type, WG.OutfitEntry))
        graph.add((entry, WG.item, product))
        for role in roles:
            graph.add((entry, WG.fillsRole, role))
        counts["entries_with_roles"] += 1

    if counts["entries_with_roles"]:
        counts["outfits_with_roles"] = 1
        graph.add((node, RDF.type, WG.Outfit))
        graph.add((node, RDF.type, WG.ReferenceOutfit))
        graph.add((node, WG.sourceDataset, outfit.dataset))
    return counts


def load_polyvore(graph, raw, files, allowed, curated):
    dataset = DATA["dataset/polyvore"]
    source_url = files["polyvore.tar.gz"]["url"]
    categories = {}
    for line in (raw / "category_id.txt").read_text().splitlines():
        if line.strip():
            code, name = line.split(maxsplit=1)
            categories[code] = add_source_category(graph, "polyvore", code, name)

    totals = {}
    seen = set()
    with tarfile.open(raw / "polyvore.tar.gz", "r:gz") as archive:
        for split in ("train", "valid", "test"):
            counts = Counter()
            with archive.extractfile(f"{split}_no_dup.json") as source:
                records = json.load(source)

            for row in records:
                key = str(row["set_id"])
                if key in seen:
                    raise ValueError(f"Повторный комплект Polyvore: {key}")
                seen.add(key)

                outfit_key = f"polyvore/outfit/{key}"
                graph.add((DATA[outfit_key], DCTERMS.isPartOf, DATA[f"polyvore/split/{split}"]))
                entries = []
                positions = set()

                for record in row["items"]:
                    position = int(record["index"])
                    if position in positions:
                        raise ValueError(f"Повторная позиция Polyvore: {key}/{position}")
                    positions.add(position)

                    code = str(record["categoryid"])
                    if code not in categories:
                        categories[code] = add_source_category(graph, "polyvore", code, "")

                    item = Item(
                        f"polyvore/item/{key}_{position}",
                        record["name"].strip(),
                        code,
                        POLYVORE_IDS.get(code),
                    )
                    add_item(graph, item, dataset, categories[code])
                    entries.append((position, f"polyvore/entry/{key}/{position}", item))

                outfit = Outfit(outfit_key, row["name"], dataset, source_url, entries)
                counts.update(write_look(graph, outfit, allowed, curated))

            totals[split] = dict(counts)
            print(f"Polyvore {split}: {counts['outfits']} комплектов", flush=True)
    return totals


def read_table(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def stylist_looks(path):
    looks = {}
    for row in read_table(path):
        key = row["outfitID"].strip()
        tokens = row["items"].replace("，", ",").split(",")
        ids = [token.strip() for token in tokens if token.strip()]
        if key in looks or len(ids) != len(set(ids)):
            raise ValueError(f"Повторный комплект или позиция: {path.name}, {key}")
        looks[key] = (row, ids)
    return looks


def stylist_items(graph, path, section, dataset, used, colors):
    catalog = {}
    for row in read_table(path):
        item_id = row["itemID"].strip()
        if item_id in catalog:
            raise ValueError(f"Повторная карточка: {section}/{item_id}")

        group = row["category"].strip()
        title = row["title"].strip()
        item = Item(
            f"fashionstylist/{section}/item/{item_id}",
            title,
            group,
            stylist_category(group, title),
        )
        catalog[item_id] = item

        category = add_source_category(graph, "fashionstylist", group, group)
        product = add_item(graph, item, dataset, category, in_outfit=item_id in used)
        for field, prop in (("color", SCHEMA.color), ("materials", SCHEMA.material)):
            value = row[field].strip()
            if value:
                graph.add((product, prop, Literal(value, lang="en")))

        color = row["color"].strip().lower()
        if item.category is not None and color in colors:
            graph.add((product, WG.hasAttribute, colors[color]))

    missing = used - catalog.keys()
    if missing:
        raise ValueError(f"Нет карточек FashionStylist {section}: {sorted(missing)}")
    return catalog


def load_stylist(graph, raw, files, allowed, curated):
    dataset = DATA["dataset/fashionstylist"]
    colors = {}
    for color in ("black", "white", "red", "off-white", "khaki", "tan"):
        if (LOCAL[color], SKOS.inScheme, WG.AttributeScheme) in graph:
            colors[color] = LOCAL[color]

    totals = {}
    for section in ("Female", "Male", "Child"):
        look_file = f"{section}-look_en.csv"
        looks = stylist_looks(raw / look_file)
        used = {item_id for _, ids in looks.values() for item_id in ids}
        catalog = stylist_items(
            graph, raw / f"{section}-label_en.csv", section, dataset, used, colors
        )
        counts = Counter(
            item_cards=len(catalog), cards_outside_outfits=len(catalog.keys() - used)
        )

        prefix = f"fashionstylist/{section}"
        for key, (row, ids) in looks.items():
            outfit_key = f"{prefix}/outfit/{key}"
            entries = []
            for position, item_id in enumerate(ids, start=1):
                entries.append((position, f"{prefix}/entry/{key}/{item_id}", catalog[item_id]))

            outfit = Outfit(outfit_key, row["look"], dataset, files[look_file]["url"], entries)
            counts.update(write_look(graph, outfit, allowed, curated))

            for field in ("season", "occasion"):
                value = row[field].strip()
                if value:
                    graph.add((DATA[outfit_key], SCHEMA.keywords, Literal(value, lang="en")))

        totals[section] = dict(counts)
        print(f"FashionStylist {section}: {counts['outfits']} комплектов", flush=True)
    return totals


def save_corpus(graph, path):
    with (
        atomic_output(path) as temporary,
        temporary.open("wb") as raw,
        gzip.GzipFile(filename="", mode="wb", fileobj=raw, compresslevel=4, mtime=0) as stream,
    ):
        graph.serialize(stream, format="ox-nt")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=SOURCES / "raw")
    parser.add_argument("--output", type=Path, default=DEFAULT_GRAPH)
    parser.add_argument(
        "--fetch", action="store_true", help="Скачать отсутствующие исходные файлы"
    )
    args = parser.parse_args()

    files = check_sources(args.raw_dir, args.fetch)
    graph = new_graph()
    for triple in sample_graph():
        graph.add(triple)

    allowed = defaultdict(set)
    for category, role in graph.subject_objects(WG.mayFillRole):
        category_id = int(str(category).rsplit("/", 1)[1])
        allowed[category_id].add(role)

    curated = defaultdict(set)
    for entry, role in graph.subject_objects(WG.fillsRole):
        curated[entry].add(role)

    stats = {
        "Polyvore": load_polyvore(graph, args.raw_dir, files, allowed, curated),
        "FashionStylist": load_stylist(graph, args.raw_dir, files, allowed, curated),
    }
    graph.update((RDF_DIR / "classify_outfits.ru").read_text())
    stats["triples"] = len(graph)
    save_corpus(graph, args.output)
    print(json.dumps(stats, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
