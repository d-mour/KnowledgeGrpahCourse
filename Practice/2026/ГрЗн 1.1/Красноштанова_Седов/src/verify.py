"""Проверить ограничения гардероба, вывод OWL и ответы на учебном примере."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from owlrl import DeductiveClosure, OWLRL_Semantics
from pyshacl import validate
from rdflib import Graph, URIRef
from rdflib.namespace import OWL, RDF

from wardrobe import DATA as D
from wardrobe import DEFAULT_ONTOLOGY, FP, QUERIES, RDF_DIR, SRC, sample_graph
from wardrobe import WG as W


def check_answers(graph, closure, queries):
    answers = {}
    for path, count in zip(queries, [1, 1, 2, 1, 6, 7, 2, 9]):
        query_graph = closure if path.name.startswith("08_") else graph
        rows = list(query_graph.query(path.read_text()))
        assert len(rows) == count, (path.name, len(rows), count)
        answers[int(path.name[:2])] = rows
    assert {tuple(row) for row in answers[1]} == {(D["demo/candidate/sweater"],)}
    assert {tuple(row) for row in answers[2]} == {
        (
            D["demo/candidate/split-dress"],
            D["polyvore/item/207512310_1"],
            D["demo/item/blouse"],
            D["demo/item/skirt"],
        )
    }
    assert {str(row.source).split("/")[-1]: int(row["count"]) for row in answers[3]} == {
        "polyvore": 0,
        "fashionstylist": 0,
    }
    assert {(row.outfit, row.selected, row.role) for row in answers[6]} == {
        (D["demo/candidate/" + outfit], D["demo/item/" + item], W[role])
        for outfit, item, roles in [
            ("dress", "dress", ("BaseUpper", "BaseLower")),
            ("merge-dress", "dress", ("BaseUpper", "BaseLower")),
            ("split-dress", "skirt", ("BaseLower",)),
            ("sweater", "sweater", ("BaseUpper",)),
            ("sweater", "trousers", ("BaseLower",)),
        ]
        for role in roles
    }
    overlap = graph + Graph()
    extra_entry = D["test/extra-top"]
    overlap.add((D["demo/candidate/dress"], W.hasEntry, extra_entry))
    overlap.add((extra_entry, W.item, D["demo/item/blouse"]))
    overlap.add((extra_entry, W.fillsRole, W.BaseUpper))
    overlap_rows = overlap.query(queries[5].read_text())
    assert {r.role for r in overlap_rows if r.outfit == D["demo/candidate/dress"]} == {
        W.BaseLower
    }

    assert {row.item for row in answers[7]} == {D["demo/item/bag"], D["demo/item/hat"]}
    assert {(row.item, row.role) for row in answers[5]} == {
        (D["demo/item/" + item], W[role])
        for item, roles in {
            "blouse": ("BaseUpper", "MidLayer"),
            "sweater": ("BaseUpper", "MidLayer"),
            "dress": ("BaseUpper", "BaseLower"),
        }.items()
        for role in roles
    }
    assert {(row.outfit, row.kind) for row in answers[8]} == {
        (D["demo/candidate/" + outfit], W[kind])
        for outfit, kinds in {
            "dress": ("OnePieceBaseOutfit",),
            "merge-dress": ("OnePieceBaseOutfit", "LayeredOutfit"),
            "split-dress": ("SeparateBaseOutfit",),
            "sweater": ("SeparateBaseOutfit", "LayeredOutfit"),
        }.items()
        for kind in kinds
    } | {
        (D["polyvore/outfit/207512310"], W.OnePieceBaseOutfit),
        (D["fashionstylist/Female/outfit/b157"], W.SeparateBaseOutfit),
        (D["fashionstylist/Female/outfit/b157"], W.LayeredOutfit),
    }
    assert answers[4][0].category == FP["23"]
    dress_entry = D["demo/entry/dress/1"]
    assert set(graph.objects(dress_entry, W.fillsRole)) == {W.BaseUpper, W.BaseLower}
    assert set(graph.objects(D["demo/entry/merge-dress/1"], W.replacesEntry)) == {
        D["fashionstylist/Female/entry/b157/p856"],
        D["fashionstylist/Female/entry/b157/p857"],
    }
    assert graph.value(D["demo/entry/split-dress/1"], W.item) != graph.value(
        D["demo/entry/split-dress/2"], W.item
    )
    return {path.name: len(answers[int(path.name[:2])]) for path in queries}


def invalid_cases(graph):
    cases = []

    def case(name, remove, add, message, invalid_candidates=None):
        cases.append((name, remove, add, message, invalid_candidates))

    dress_entry = D["demo/entry/dress/1"]
    dress = D["demo/candidate/dress"]
    sweater = D["demo/candidate/sweater"]
    split = D["demo/candidate/split-dress"]
    merge = D["demo/candidate/merge-dress"]
    case(
        "foreign wardrobe item",
        [(D["demo/wardrobe"], W.hasItem, D["demo/item/boots"])],
        [],
        "вне гардероба",
        {dress, split, merge},
    )
    case(
        "all selected items are required",
        [],
        [(D["demo/request/sweater"], W.selectedItem, D["demo/item/dress"])],
        "нет выбранной",
    )
    case(
        "missing required role",
        [(dress_entry, W.fillsRole, W.BaseUpper)],
        [],
        "нет обязательной роли",
        {dress},
    )
    case(
        "same physical inventory item twice",
        [(D["demo/entry/split-dress/2"], W.item, D["demo/item/skirt"])],
        [(D["demo/entry/split-dress/2"], W.item, D["demo/item/blouse"])],
        "использована в комплекте дважды",
        {split},
    )
    case(
        "required footwear missing from selected sweater outfit",
        [(D["demo/entry/sweater/4"], W.fillsRole, W.Footwear)],
        [],
        "нет обязательной роли",
        {sweater},
    )
    case(
        "sweater outfit uses shoes from another wardrobe",
        [(D["demo/wardrobe"], W.hasItem, D["demo/item/sneakers"])],
        [],
        "вне гардероба",
        {sweater},
    )
    case(
        "wrong reference outfit",
        [],
        [
            (
                D["demo/entry/dress/2"],
                W.replacesEntry,
                D["fashionstylist/Female/entry/b157/p858"],
            )
        ],
        "другому исходному",
    )
    case(
        "candidate role absent in reference",
        [],
        [(D["demo/entry/sweater/2"], W.fillsRole, W.MidLayer)],
        "нет соответствия в исходном",
    )
    case(
        "lost reference role",
        [(dress_entry, W.fillsRole, W.BaseUpper)],
        [],
        "потеряна роль вещи",
    )
    case(
        "one role maps to two reference entries",
        [],
        [(dress_entry, W.replacesEntry, D["fashionstylist/Female/entry/b157/p856"])],
        "заменяет несколько одинаковых ролей",
    )
    case(
        "reference role assigned twice",
        [],
        [(D["demo/entry/split-dress/2"], W.fillsRole, W.BaseUpper)],
        "назначена дважды",
    )
    case(
        "replacement has no common role",
        [],
        [(D["demo/entry/dress/2"], W.replacesEntry, D["polyvore/entry/207512310/1"])],
        "нет общей роли",
    )
    case(
        "coat is not a base upper",
        [],
        [(D["demo/entry/sweater/1"], W.fillsRole, W.BaseUpper)],
        "не разрешена для категории",
    )
    case(
        "reference item source is required",
        list(graph.triples((D["polyvore/item/207512310_1"], W.sourceDataset, None))),
        [],
        "MinCountConstraintComponent",
    )
    case(
        "category must be an item category",
        [(D["demo/item/blouse"], W.hasCategory, FP["0"])],
        [(D["demo/item/blouse"], W.hasCategory, FP["31"])],
        "NodeConstraintComponent",
    )
    case(
        "one item per entry",
        [],
        [(dress_entry, W.item, D["demo/item/boots"])],
        "MaxCountConstraintComponent",
    )
    case(
        "one outfit per entry",
        [],
        [(sweater, W.hasEntry, dress_entry)],
        "MaxCountConstraintComponent",
    )
    case(
        "selected item belongs to wardrobe",
        [],
        [(D["demo/request/skirt"], W.selectedItem, D["polyvore/item/207512310_1"])],
        "Выбранная вещь отсутствует в гардеробе",
    )
    return cases


def check_invalid_cases(graph, shapes, query):
    candidates = {D["demo/candidate/sweater"]}
    checked = []
    for name, removed, added, wanted, invalid in invalid_cases(graph):
        bad = graph + Graph()
        for triple in removed:
            assert triple in bad, (name, "mutation refers to absent triple", triple)
            bad.remove(triple)
        for triple in added:
            assert triple not in bad, (name, "mutation adds an existing triple", triple)
            bad.add(triple)
        valid, _, text = validate(bad, shacl_graph=shapes, inference="none")
        assert not valid and wanted in text, (name, wanted, text)
        if invalid is not None:
            remaining = {row.outfit for row in bad.query(query)}
            assert remaining == candidates - invalid, (name, remaining)
        checked.append({"case": name, "intended_violation_detected": True})
    return checked


def check_inference(graph, closure, queries):
    dress = D["demo/candidate/dress"]
    dress_entry = D["demo/entry/dress/1"]
    errors = list(
        closure.objects(None, URIRef("http://www.daml.org/2002/03/agents/agent-ont#error"))
    )
    assert not errors, errors
    expected_types = {
        "dress": W.WholeBodyGarmentDescription,
        "coat": W.WholeBodyGarmentDescription,
        "blouse": W.UpperBodyGarmentDescription,
        "sweater": W.UpperBodyGarmentDescription,
        "trousers": W.LowerBodyGarmentDescription,
        "skirt": W.LowerBodyGarmentDescription,
        "boots": W.FootwearDescription,
        "sneakers": W.FootwearDescription,
        "bag": W.AccessoryDescription,
        "hat": W.AccessoryDescription,
    }
    for name, cls in expected_types.items():
        assert (D["demo/item/" + name], RDF.type, cls) in closure, (name, cls)
    assert (dress_entry, W.entryOf, dress) in closure
    assert (D["demo/item/dress"], W.usedInEntry, dress_entry) in closure
    assert (D["demo/item/dress"], W.inWardrobe, D["demo/wardrobe"]) in closure
    assert (D["polyvore/entry/207512310/1"], W.replacedByEntry, dress_entry) in closure
    assert (D["polyvore/entry/207512310/1"], W.replacesEntry, dress_entry) not in closure
    assert (dress, W.containsItem, D["demo/item/dress"]) in closure
    assert (D["demo/item/coat"], W.fillsRole, W.BaseUpper) not in closure
    assert (W.replacesEntry, RDF.type, OWL.FunctionalProperty) not in closure
    assert (W.replacesEntry, RDF.type, OWL.SymmetricProperty) not in closure
    assert (W.replacesEntry, RDF.type, OWL.TransitiveProperty) not in closure
    for path in queries:
        if path.name.startswith("08_"):
            assert all(row.kind is None for row in graph.query(path.read_text()))
            targeted = graph + Graph()
            targeted.update((RDF_DIR / "classify_outfits.ru").read_text())
            assert set(targeted.query(path.read_text())) == set(closure.query(path.read_text()))
            continue
        raw = set(graph.query(path.read_text()))
        inferred = set(closure.query(path.read_text()))
        assert raw == inferred, ("query changed under entailment", path.name)
    return len(expected_types)


def check_classes(graph, closure, queries):
    dress = D["demo/candidate/dress"]
    merge = D["demo/candidate/merge-dress"]
    dress_entry = D["demo/entry/dress/1"]
    expected_entry_classes = {
        "SeparateUpperEntry": [
            "demo/entry/split-dress/1",
            "demo/entry/sweater/2",
            "fashionstylist/Female/entry/b157/p856",
        ],
        "SeparateLowerEntry": [
            "demo/entry/split-dress/2",
            "demo/entry/sweater/3",
            "fashionstylist/Female/entry/b157/p857",
        ],
        "CombinedBaseEntry": [
            "demo/entry/dress/1",
            "demo/entry/merge-dress/1",
            "polyvore/entry/207512310/1",
        ],
        "LayerEntry": [
            "demo/entry/merge-dress/3",
            "demo/entry/sweater/1",
            "fashionstylist/Female/entry/b157/p855",
        ],
        "FootwearEntry": [
            "demo/entry/dress/2",
            "demo/entry/merge-dress/2",
            "demo/entry/split-dress/3",
            "demo/entry/sweater/4",
            "polyvore/entry/207512310/2",
            "fashionstylist/Female/entry/b157/p858",
        ],
        "AccessoryEntry": [
            "polyvore/entry/207512310/3",
            "polyvore/entry/207512310/4",
        ],
    }
    expected_outfit_classes = {
        "OnePieceBaseOutfit": [
            "demo/candidate/dress",
            "demo/candidate/merge-dress",
            "polyvore/outfit/207512310",
        ],
        "SeparateBaseOutfit": [
            "demo/candidate/split-dress",
            "demo/candidate/sweater",
            "fashionstylist/Female/outfit/b157",
        ],
        "LayeredOutfit": [
            "demo/candidate/merge-dress",
            "demo/candidate/sweater",
            "fashionstylist/Female/outfit/b157",
        ],
    }
    expected_classification = {**expected_entry_classes, **expected_outfit_classes}
    for name, paths in expected_classification.items():
        cls = W[name]
        assert not list(graph.subjects(RDF.type, cls)), ("class asserted in source", name)
        actual = set(closure.subjects(RDF.type, cls))
        expected = {D[path] for path in paths}
        assert actual == expected, (name, actual, expected)
    assert (D["demo/entry/sweater/1"], RDF.type, W.CombinedBaseEntry) not in closure
    assert (D["demo/item/dress"], RDF.type, W.CombinedBaseEntry) not in closure

    scenario = graph + Graph()
    other_entry = D["test/blouse-as-layer"]
    scenario.add((other_entry, RDF.type, W.OutfitEntry))
    scenario.add((other_entry, W.item, D["demo/item/blouse"]))
    scenario.add((other_entry, W.fillsRole, W.MidLayer))
    scenario.remove((dress_entry, W.fillsRole, W.BaseLower))
    DeductiveClosure(OWLRL_Semantics).expand(scenario)
    assert (other_entry, RDF.type, W.LayerEntry) in scenario
    assert (other_entry, RDF.type, W.SeparateUpperEntry) not in scenario
    assert (D["demo/entry/split-dress/1"], RDF.type, W.SeparateUpperEntry) in scenario
    assert (dress_entry, RDF.type, W.CombinedBaseEntry) not in scenario
    assert (dress, RDF.type, W.OnePieceBaseOutfit) not in scenario
    assert (merge, RDF.type, W.OnePieceBaseOutfit) in scenario
    assert {
        (row.outfit, row.kind)
        for row in scenario.query(queries[7].read_text())
        if row.outfit == dress
    } == {(dress, None)}
    return {name: len(paths) for name, paths in expected_classification.items()}


def check_release(graph, inferred, queries):
    compact = Graph().parse(DEFAULT_ONTOLOGY)
    assert not list(compact.triples((None, OWL.imports, None)))

    for path in queries:
        original = graph
        if path.name.startswith("08_"):
            DeductiveClosure(OWLRL_Semantics).expand(compact)
            original = inferred

        query = path.read_text()
        assert set(original.query(query)) == set(compact.query(query)), path.name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Сохранить результаты в JSON")
    args = parser.parse_args()

    graph = sample_graph()
    shapes = Graph().parse(RDF_DIR / "shapes.ttl")
    valid, _, report = validate(graph, shacl_graph=shapes, meta_shacl=True, inference="none")
    assert valid, report

    queries = sorted(QUERIES.glob("*.rq"))
    assert [int(path.name[:2]) for path in queries] == list(range(1, 9))
    inferred = graph + Graph()
    DeductiveClosure(OWLRL_Semantics).expand(inferred)

    answers = check_answers(graph, inferred, queries)
    negative = check_invalid_cases(graph, shapes, queries[0].read_text())
    item_types = check_inference(graph, inferred, queries)
    classification = check_classes(graph, inferred, queries)
    check_release(graph, inferred, queries)

    demo = subprocess.run(
        [sys.executable, str(SRC / "demo.py"), "--example-error"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "нет обязательной роли" in demo.stdout, demo.stdout

    result = {
        "triples": len(graph),
        "shacl_conforms": True,
        "queries": answers,
        "negative_cases": negative,
        "classification": classification,
        "classification_is_inferred": True,
        "roles_depend_on_outfit": True,
        "missing_role_changes_classification": True,
        "owl_rl_reported_errors": 0,
        "inferred_personal_item_types_checked": item_types,
        "inverse_properties_and_property_chain_checked": True,
        "queries_1_to_7_stable_under_owl_rl": True,
        "query_8_uses_inferred_classes": True,
        "release_preserves_answers": True,
        "error_demo_works": True,
    }
    output = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output + "\n")
    print(output)


if __name__ == "__main__":
    main()
