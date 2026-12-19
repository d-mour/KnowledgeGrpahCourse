"""Сверить полный граф с исходными таблицами и проверить восемь запросов."""

import argparse
import csv
import json
import tarfile
from collections import Counter, defaultdict
from pathlib import Path

from rdflib import Literal
from rdflib.namespace import DCTERMS, SKOS

from import_data import check_sources, load_corpus
from wardrobe import DATA, DEFAULT_GRAPH, QUERIES, SOURCES, VOCAB, WG, sample_graph

PREFIXES = """PREFIX wg: <https://example.org/wardrobe/ontology#>
PREFIX schema: <https://schema.org/>
"""


def select(graph, query):
    return graph.query(PREFIXES + query)


def short(term):
    return str(term).removeprefix(str(DATA))


def original_records(raw):
    entries, cards, looks = set(), set(), set()
    with tarfile.open(raw / "polyvore.tar.gz") as archive:
        for split in ("train", "valid", "test"):
            with archive.extractfile(f"{split}_no_dup.json") as stream:
                for record in json.load(stream):
                    key = str(record["set_id"])
                    outfit = f"polyvore/outfit/{key}"
                    looks.add(outfit)
                    for item in record["items"]:
                        pos = item["index"]
                        node = f"polyvore/item/{key}_{pos}"
                        cards.add(node)
                        entries.add((outfit, f"polyvore/entry/{key}/{pos}", node, pos))
    for section in ("Female", "Male", "Child"):
        root = f"fashionstylist/{section}"
        with (raw / f"{section}-label_en.csv").open(encoding="utf-8-sig", newline="") as stream:
            cards.update(f"{root}/item/{r['itemID']}" for r in csv.DictReader(stream))
        with (raw / f"{section}-look_en.csv").open(encoding="utf-8-sig", newline="") as stream:
            for record in csv.DictReader(stream):
                key = record["outfitID"]
                outfit = f"{root}/outfit/{key}"
                looks.add(outfit)
                ids = [
                    v.strip()
                    for v in record["items"].replace("，", ",").split(",")
                    if v.strip()
                ]
                for pos, pid in enumerate(ids, 1):
                    entries.add(
                        (outfit, f"{root}/entry/{key}/{pid}", f"{root}/item/{pid}", pos)
                    )
    return looks, entries, cards


def check_membership(graph, outfits, entries, cards):
    rows = select(
        graph,
        """
        SELECT ?outfit ?entry ?item ?pos WHERE {
            ?outfit schema:itemListElement ?entry .
            ?entry schema:item ?item ; schema:position ?pos .
        }
    """,
    )
    actual = {
        (short(row.outfit), short(row.entry), short(row.item), int(row.pos)) for row in rows
    }
    assert actual == entries, (len(actual - entries), len(entries - actual))

    products = select(graph, "SELECT ?item WHERE { ?item a schema:Product }")
    assert {short(row.item) for row in products} == cards

    lists = select(graph, "SELECT ?outfit WHERE { ?outfit a schema:ItemList }")
    assert {short(row.outfit) for row in lists} == outfits


def check_vocabulary(graph):
    dictionary = json.loads((SOURCES / "fashionpedia.json").read_text())
    for kind, key in (("category", "categories"), ("attribute", "attributes")):
        for row in dictionary[key]:
            term = VOCAB[f"{kind}/{row['id']}"]
            assert (term, SKOS.prefLabel, Literal(row["name"], lang="en")) in graph
            assert (term, DCTERMS.identifier, Literal(row["taxonomy_id"])) in graph
    return len(dictionary["categories"]) + len(dictionary["attributes"])


def read_roles(graph, raw_outfits, raw_entries):
    members = {(outfit, entry, item) for outfit, entry, item, _ in raw_entries}
    roles_by_category = defaultdict(set)
    for category, role in graph.subject_objects(WG.mayFillRole):
        roles_by_category[category].add(role)

    outfits = defaultdict(lambda: defaultdict(set))
    annotated = set()
    rows = select(
        graph,
        """
        SELECT ?outfit ?entry ?item ?category ?role WHERE {
            ?outfit wg:hasEntry ?entry .
            ?entry wg:item ?item ; wg:fillsRole ?role .
            ?item wg:hasCategory ?category .
        }
    """,
    )
    for row in rows:
        outfit = short(row.outfit)
        entry = short(row.entry)
        item = short(row.item)
        category = int(str(row.category).rsplit("/", 1)[1])
        assert row.role in roles_by_category[row.category], (entry, row.role)

        if outfit in raw_outfits:
            assert (outfit, entry, item) in members, (outfit, entry, item)
            annotated.add(entry)

        outfits[outfit][(entry, item, category)].add(row.role)

    return outfits, len(annotated)


def expected_outfits(outfits, raw_outfits):
    kinds = set()
    dress_counts = Counter()
    for outfit in outfits:
        uppers = set()
        lowers = set()
        one_piece = set()
        dresses = set()
        outerwear = set()
        shoes = set()
        has_layer = False

        for (_, item, category), roles in outfits.get(outfit, {}).items():
            if category in (0, 1, 2, 3, 4, 5) and WG.BaseUpper in roles:
                uppers.add(item)
            if category in (6, 7, 8) and WG.BaseLower in roles:
                lowers.add(item)
            if category in (9, 10, 11, 12) and {WG.BaseLower, WG.BaseUpper} <= roles:
                one_piece.add(item)
                if category == 10:
                    dresses.add(item)
            if WG.OuterLayer in roles:
                outerwear.add(item)
            if WG.Footwear in roles:
                shoes.add(item)
            if roles & {WG.MidLayer, WG.OuterLayer}:
                has_layer = True

        types = set()
        if one_piece:
            types.add(WG.OnePieceBaseOutfit)
        if uppers and lowers:
            types.add(WG.SeparateBaseOutfit)
        if has_layer:
            types.add(WG.LayeredOutfit)

        kinds.update((DATA[outfit], kind) for kind in types or {None})
        if outfit in raw_outfits:
            matches = any(
                len({dress, coat, shoe}) == 3
                for dress in dresses
                for coat in outerwear
                for shoe in shoes
            )
            if matches:
                source = outfit.split("/", 1)[0]
                dress_counts[source] += 1

    return kinds, dress_counts


def check_queries(graph, kinds, dress_counts, raw_entries):
    files = sorted(QUERIES.glob("*.rq"))
    assert [int(path.name[:2]) for path in files] == list(range(1, 9))
    queries = {int(path.name[:2]): path.read_text() for path in files}
    answers = {number: list(graph.query(query)) for number, query in queries.items()}

    assert {tuple(row) for row in answers[1]} == {(DATA["demo/candidate/sweater"],)}
    assert {tuple(row) for row in answers[2]} == {
        (
            DATA["demo/candidate/split-dress"],
            DATA["polyvore/item/207512310_1"],
            DATA["demo/item/blouse"],
            DATA["demo/item/skirt"],
        )
    }
    counts = {short(row.source).split("/")[-1]: int(row["count"]) for row in answers[3]}
    assert counts == {source: dress_counts[source] for source in ("fashionstylist", "polyvore")}

    categories = defaultdict(set)
    item_categories = {
        short(item): category for item, category in graph.subject_objects(WG.hasCategory)
    }
    for outfit, _entry, item, _position in raw_entries:
        category = item_categories.get(item)
        if category is not None:
            source = outfit.split("/", 1)[0]
            categories[source].add(category)
    assert {row.category for row in answers[4]} == categories["polyvore"] & categories[
        "fashionstylist"
    ]

    sample = sample_graph()
    for number in (5, 6, 7):
        assert set(answers[number]) == set(sample.query(queries[number])), number
    assert {tuple(row) for row in answers[8]} == kinds
    return {number: len(rows) for number, rows in answers.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph", type=Path, default=DEFAULT_GRAPH)
    parser.add_argument("--raw-dir", type=Path, default=SOURCES / "raw")
    args = parser.parse_args()

    check_sources(args.raw_dir)
    outfits, entries, cards = original_records(args.raw_dir)
    graph = load_corpus(args.graph)
    check_membership(graph, outfits, entries, cards)
    terms = check_vocabulary(graph)
    roles, annotated_count = read_roles(graph, outfits, entries)
    kinds, dress_counts = expected_outfits(roles, outfits)
    answers = check_queries(graph, kinds, dress_counts, entries)

    print(
        json.dumps(
            {
                "triples": len(graph),
                "source_outfits": len(outfits),
                "source_positions": len(entries),
                "source_item_records": len(cards),
                "source_positions_with_roles": annotated_count,
                "matching_input_membership": True,
                "matching_fashionpedia_terms": terms,
                "query_rows": answers,
                "question_3": dict(dress_counts),
                "question_8_no_type": sum(kind is None for _, kind in kinds),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
