"""Run the champion-held-out experiment using the existing CPU environment."""

import argparse
import json
import os
from pathlib import Path

# Limit BLAS threads before importing numerical libraries.
for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

import numpy as np

from complex_model import ComplEx
from evaluation import classify_features, cluster_vectors
from lol_graph import (
    GROWTH_BOUNDS, ROOT, SEED, SLOT_RELATION, build_graph,
    load_dataset, split_champions, split_with_coverage,
)
from holdout_evaluation import (
    compare_rankings, encode_observed_nodes, report_slots, reserve_calibration,
    slot_components, tune_prior, tune_slots,
)


DIMENSION = 24
MODEL_SETTINGS = {
    "epochs": 70,
    "negatives": 6,
    "batch_size": 384,
    "learning_rate": 0.02,
    "regularization": 0.00001,
}


def write_json(path, value):
    path.write_text(
        json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
        encoding="utf-8",
    )


def entities_in(graph):
    return {node for head, _, tail in graph for node in (head, tail)}


def fit_model(triples, shared_vocabulary=None):
    old_entities, old_relations = shared_vocabulary or ({}, {})
    entity_names = [*old_entities, *sorted(entities_in(triples) - old_entities.keys())]
    relation_names = [*old_relations, *sorted({r for _, r, _ in triples} - old_relations.keys())]
    entity_ids = {name: i for i, name in enumerate(entity_names)}
    relation_ids = {name: i for i, name in enumerate(relation_names)}

    def encode(rows):
        return np.asarray([(entity_ids[h], relation_ids[r], entity_ids[t]) for h, r, t in rows])

    model = ComplEx(len(entity_ids), len(relation_ids), dimension=DIMENSION, seed=SEED)
    if shared_vocabulary:
        initial = ComplEx(len(old_entities), len(old_relations), dimension=DIMENSION, seed=SEED)
        model.entities[:len(old_entities)] = initial.entities
        model.relations[:len(old_relations)] = initial.relations
        model.rng = initial.rng
    model.fit(encode(triples), inverse_functional=(relation_ids["hasAbility"],), **MODEL_SETTINGS)
    return model, entity_ids, relation_ids, encode


def champion_slice(edges, heroes, abilities):
    return sorted(
        (h, r, t) for h, r, t in edges
        if (abilities[h]["champion"] if h in abilities else h.removeprefix("champion:")) in heroes
    )


def assert_held_out(fit, context):
    new_nodes = {
        node for node in entities_in(context) if node.startswith(("champion:", "ability:"))
    }
    if new_nodes & entities_in(fit):
        raise AssertionError("A held-out champion or ability is present in the fitted graph")


def champion_vectors(heroes, model, fit, context, entity_ids, relation_ids):
    inferred = encode_observed_nodes(model, fit, context, entity_ids, relation_ids)
    return np.stack([inferred[f"champion:{hero}"] for hero in sorted(heroes)])


def run(output):
    output.mkdir(parents=True, exist_ok=True)
    heroes, abilities = load_dataset(include_growth=True)
    train_heroes, test_heroes = split_champions(heroes)
    context, train_slots, test_slots = build_graph(heroes, abilities, test_heroes)
    train_context = champion_slice(context, train_heroes, abilities)
    test_context = champion_slice(context, test_heroes, abilities)
    dev_heroes = set(np.random.default_rng(SEED + 3).permutation(sorted(train_heroes))[:26].tolist())
    dev_train = train_heroes - dev_heroes
    dev_context = champion_slice(train_context, dev_heroes, abilities)
    dev_fit, dev_reserved = reserve_calibration(champion_slice(
        set(train_context) | train_slots, dev_train, abilities,
    ), fraction=0.28)
    dev_queries = champion_slice(train_slots, dev_heroes, abilities)
    assert_held_out(dev_fit + dev_reserved, dev_context)
    assert_held_out(dev_fit + dev_reserved, test_context)

    print("CPU · tuning slot fusion on 26 held-out development champions", flush=True)
    dev_model, dev_entities, dev_relations, _ = fit_model(dev_fit)
    dev_scores, dev_attributes, dev_labels = slot_components(
        dev_model, dev_fit, dev_context, dev_queries, dev_entities, dev_relations,
    )
    slot_weight, preferred_slot_method, slot_grid = tune_slots(dev_scores, dev_attributes, dev_queries)
    dev_slot_metrics, dev_slot_rows = report_slots(dev_scores, dev_attributes, dev_queries, slot_weight, dev_labels)

    fit, validation = split_with_coverage(set(train_context) | train_slots)
    assert_held_out(fit + validation, test_context)
    prior_fit, prior_queries = reserve_calibration(fit)
    print(f"Calibrating frequency prior on {len(prior_queries)} facts from the training partition", flush=True)
    calibration_model, cal_entities, cal_relations, cal_encode = fit_model(prior_fit)
    weights, prior_details = tune_prior(
        prior_fit, prior_queries, calibration_model, cal_entities, cal_relations, cal_encode,
    )

    print(f"Fitting the final graph on {len(fit)} training triples from 130 champions", flush=True)
    model, entity_ids, relation_ids, encode = fit_model(fit)
    if cal_entities != entity_ids or cal_relations != relation_ids:
        raise AssertionError("Prior calibration and final fit must have the same graph vocabulary")
    rank_metrics, rank_rows = compare_rankings(
        model, fit, validation, len(entity_ids), len(relation_ids), weights, encode,
    )
    test_queries = sorted(test_slots)
    test_scores, test_attributes, test_labels = slot_components(
        model, fit, test_context, test_queries, entity_ids, relation_ids,
    )
    test_slot_metrics, test_slot_rows = report_slots(
        test_scores, test_attributes, test_queries, slot_weight, test_labels,
    )

    context_fit = [triple for triple in fit if triple[1] != SLOT_RELATION]
    context_all = sorted(context_fit + test_context)
    base_vectors = champion_vectors(heroes, model, fit, context_all, entity_ids, relation_ids)
    base_clusters, base_points = cluster_vectors(heroes, base_vectors, output / "clusters_base.png")

    print("Training the slot-free classification and growth-stat clustering ablations", flush=True)
    slot_free, sf_entities, sf_relations, _ = fit_model(context_fit)
    classifier_vectors = champion_vectors(heroes, slot_free, context_fit, context_all, sf_entities, sf_relations)
    classification, class_rows = classify_features(heroes, train_heroes, classifier_vectors, context_all)
    classification["paired_outcomes"] = {
        "both_correct": sum(row["embedding"] == row["one_hot"] == row["truth"] for row in class_rows),
        "embedding_only": sum(row["embedding"] == row["truth"] != row["one_hot"] for row in class_rows),
        "one_hot_only": sum(row["one_hot"] == row["truth"] != row["embedding"] for row in class_rows),
        "both_wrong": sum(row["embedding"] == row["one_hot"] != row["truth"] for row in class_rows),
    }

    growth_context, _, _ = build_graph(heroes, {}, test_heroes, GROWTH_BOUNDS)
    growth_train = champion_slice(growth_context, train_heroes, abilities)
    growth_test = champion_slice(growth_context, test_heroes, abilities)
    growth_fit, growth_valid = split_with_coverage(growth_train)
    extended_fit = sorted(fit + growth_fit)
    assert_held_out(extended_fit + growth_valid, test_context + growth_test)
    extended, growth_entities, growth_relations, _ = fit_model(extended_fit, (entity_ids, relation_ids))
    growth_vectors = champion_vectors(
        heroes, extended, extended_fit, sorted(context_all + growth_fit + growth_test),
        growth_entities, growth_relations,
    )
    growth_clusters, growth_points = cluster_vectors(heroes, growth_vectors, output / "clusters_growth.png")

    metrics = {
        "protocol": "champion_holdout",
        "split": {
            "seed": SEED, "train_champions": len(train_heroes), "test_champions": len(test_heroes),
            "fit_triples": len(fit), "validation_triples": len(validation),
            "entities_in_both_internal_splits": len(entity_ids), "relations_in_both_internal_splits": len(relation_ids),
            "outer_test_champion_or_ability_nodes_in_fit": 0,
            "outer_test_observed_context": len(test_context),
            "prior_fit_triples": len(prior_fit), "prior_calibration_triples": len(prior_queries),
            "slot_dev_train_champions": len(dev_train), "slot_dev_query_champions": len(dev_heroes),
            "growth_extra_fit_triples": len(growth_fit), "growth_extra_validation_triples": len(growth_valid),
        },
        "model": {"name": "ComplEx", "negative_sampling": "functional", "dimension": DIMENSION, **MODEL_SETTINGS},
        "ranking": {"calibration": prior_details, "methods": rank_metrics},
        "slots": {"preferred_on_development": preferred_slot_method, "weight_grid_development": slot_grid,
                  "development": dev_slot_metrics, "test": test_slot_metrics},
        "classification_slot_free": classification,
        "clustering": {"base": base_clusters, "growth": growth_clusters, "growth_fields": list(GROWTH_BOUNDS)},
    }
    write_json(output / "metrics.json", metrics)
    write_json(output / "graph.json", {
        "outer_train_champions": sorted(train_heroes), "outer_test_champions": sorted(test_heroes),
        "outer_test_observed_context": test_context, "outer_test_slots": test_queries,
        "embedding_train": fit, "embedding_validation": validation,
        "prior_calibration_fit": prior_fit, "prior_calibration_queries": prior_queries,
        "slot_dev_champions": sorted(dev_heroes), "slot_dev_context": dev_context,
        "slot_dev_fit": dev_fit, "slot_dev_reserved": dev_reserved, "slot_dev_queries": dev_queries,
        "classification_slot_free_fit": context_fit,
        "growth_extra_fit": growth_fit, "growth_extra_validation": growth_valid, "growth_extra_test_context": growth_test,
        "ability_source_ids": {ability: row["source_id"] for ability, row in sorted(abilities.items())},
    })
    write_json(output / "predictions.json", {
        "ranking": rank_rows, "slots_development": dev_slot_rows, "slots_test": test_slot_rows,
        "classification_slot_free": class_rows, "clustering": {"base": base_points, "growth": growth_points},
    })
    np.savez_compressed(
        output / "embeddings.npz", entity_names=list(entity_ids), entity_vectors=model.entities,
        relation_names=list(relation_ids), relation_vectors=model.relations,
        champion_names=sorted(heroes), clustering_base=base_vectors, clustering_growth=growth_vectors,
        classification_slot_free=classifier_vectors,
    )
    for name, result in rank_metrics.items():
        combined = result["combined"]
        print(f"Ranking {name}: MRR={combined['MRR']:.4f} Hits@10={combined['Hits@10']:.2%}")
    for name, result in test_slot_metrics["methods"].items():
        print(f"Slot test {name}: Hits@1={result['metrics']['Hits@1']:.2%}")
    print("Aligned classification:", classification["accuracy"])
    print(f"Clustering ARI: base={base_clusters['ARI']:.4f}, growth={growth_clusters['ARI']:.4f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "champion_holdout")
    run(parser.parse_args().out.resolve())
