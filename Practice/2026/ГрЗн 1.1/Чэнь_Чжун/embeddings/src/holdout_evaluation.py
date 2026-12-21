"""Score calibration and frozen-parameter inference for held-out champions."""

from collections import Counter, defaultdict

import numpy as np

from complex_model import score_query
from evaluation import (
    attribute_slot_scores, average_rank, filtered_validation_ranks,
    frequency_scorer, ranking_metrics, slot_metrics, validation_metrics,
)
from lol_graph import SEED, SLOT_RELATION, SLOTS


FOCUS_RELATIONS = ("hasCastRangeBand", SLOT_RELATION, "hasCooldownBand")
WEIGHTS = (0.0, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 1.0)


def standardized(scores):
    scale = scores.std(axis=1, keepdims=True)
    return (scores - scores.mean(axis=1, keepdims=True)) / np.where(scale > 0, scale, 1.0)


def reserve_calibration(fit, fraction=0.18):
    """Reserve facts while retaining the full training vocabulary."""
    def keys(triple):
        h, r, t = triple
        return h, ("relation", r), t

    counts = Counter(key for triple in fit for key in keys(triple))
    calibration = set()
    for index in np.random.default_rng(SEED + 2).permutation(len(fit)):
        triple = fit[index]
        if all(counts[key] > 1 for key in keys(triple)):
            calibration.add(triple)
            counts.subtract(keys(triple))
            if len(calibration) >= round(fraction * len(fit)):
                break
    return [triple for triple in fit if triple not in calibration], sorted(calibration)


def blend_scorer(complex_scores, frequency, weights):
    def score(queries, side):
        alpha = np.asarray([weights[side].get(int(r), weights[side][None]) for r in queries[:, 1]])[:, None]
        graph_scores = standardized(complex_scores(queries, side))
        prior = standardized(np.log1p(frequency(queries, side)))
        return (1 - alpha) * graph_scores + alpha * prior

    return score


def tune_prior(train, calibration, fitted, entity_ids, relation_ids, encode):
    fit, queries = encode(train), encode(calibration)
    observed = np.vstack((fit, queries))
    frequency = frequency_scorer(fit, len(relation_ids), len(entity_ids))
    scored = np.stack([
        filtered_validation_ranks(
            blend_scorer(fitted.candidate_scores, frequency, {"head": {None: alpha}, "tail": {None: alpha}}),
            queries, observed,
        )
        for alpha in WEIGHTS
    ])
    relation_numbers = queries[:, 1]
    deployed = {"head": {}, "tail": {}}
    details = {"head": {}, "tail": {}}
    for col, side in enumerate(deployed):
        groups = {None: np.ones(len(queries), dtype=bool)}
        groups.update({relation_ids[r]: relation_numbers == relation_ids[r] for r in FOCUS_RELATIONS})
        for relation, mask in groups.items():
            if mask.sum() < 10:
                continue
            mrrs = (1.0 / scored[:, mask, col]).mean(axis=1)
            winner = int(mrrs.argmax())
            deployed[side][relation] = WEIGHTS[winner]
            label = "default" if relation is None else next(name for name, rid in relation_ids.items() if rid == relation)
            details[side][label] = {
                "prior_weight": WEIGHTS[winner], "queries": int(mask.sum()), "calibration_MRR": float(mrrs[winner]),
            }
    return deployed, details


def compare_rankings(model, train, validation, entity_count, relation_count, weights, encode):
    fit, queries = encode(train), encode(validation)
    observed = np.vstack((fit, queries))
    frequency = frequency_scorer(fit, relation_count, entity_count)
    scorers = {
        "complex": model.candidate_scores,
        "relation_frequency": frequency,
        "complex_plus_frequency": blend_scorer(model.candidate_scores, frequency, weights),
    }
    ranks = {name: filtered_validation_ranks(score, queries, observed) for name, score in scorers.items()}
    metrics = {name: validation_metrics(values, validation) for name, values in ranks.items()}
    rows = [
        {"triple": triple, "rank": {
            name: {"head": float(arr[i, 0]), "tail": float(arr[i, 1])} for name, arr in ranks.items()
        }}
        for i, triple in enumerate(validation)
    ]
    return metrics, rows


def encode_observed_nodes(model, fit, context, entity_ids, relation_ids):
    """Estimate local vectors from allowed facts while keeping the fitted model fixed."""
    owners = {tail: head for head, rel, tail in context if rel == "hasAbility"}
    fit_owners = {tail: head for head, rel, tail in fit if rel == "hasAbility"}
    observations, domains = defaultdict(list), defaultdict(set)
    for head, relation, tail in sorted(context):
        if relation != "hasAbility":
            if relation == SLOT_RELATION:
                raise ValueError("Slot labels are unavailable during node inference")
            observations[head].append((relation, tail))
    for _, relation, tail in fit:
        domains[relation].add(tail)
    domains = {relation: sorted(values) for relation, values in domains.items()}
    relation_vectors = {rel: model.relations[i] for rel, i in relation_ids.items()}
    vectors = {name: model.entities[i] for name, i in entity_ids.items()}
    properties = {name: [] for name in sorted(set(observations) | set(owners) | set(owners.values()))}
    for node, facts in observations.items():
        for rel, value in facts:
            if value in vectors and rel in domains:
                others = [vectors[v] for v in domains[rel] if v != value]
                if others:
                    properties[node].append(("head", rel, vectors[value], np.asarray(others)))

    dim = model.entities.shape[1]

    def estimate(facts):
        lhs = np.eye(dim) * 0.5
        rhs = np.zeros(dim)
        for side, relation, correct, alternatives in facts:
            rel_vector = relation_vectors[relation]
            contrasts = score_query(side, correct, rel_vector) - score_query(side, alternatives, rel_vector)
            scale = np.sqrt(np.mean(np.sum(contrasts**2, axis=1)))
            if scale > 0:
                contrasts /= scale
                lhs += contrasts.T @ contrasts / len(contrasts)
                rhs += contrasts.mean(axis=0)
        return np.linalg.solve(lhs, rhs)

    ability_vectors = {name: estimate(facts) for name, facts in properties.items() if name.startswith("ability:")}
    hero_abilities = defaultdict(list)
    for ability, hero in sorted(owners.items()):
        hero_abilities[hero].append(ability)

    hero_vectors = {}
    for hero in (name for name in properties if name.startswith("champion:")):
        negative_abilities = np.asarray([vectors[a] for a, owner in fit_owners.items() if owner != hero])
        # Fix the set of distractors and the scale of inferred and fitted neighbors per fact.
        negative_abilities = unit_rows(negative_abilities)
        facts = list(properties[hero])
        for ability in hero_abilities[hero]:
            ability_vector = ability_vectors[ability]
            if np.linalg.norm(ability_vector):
                facts.append(("head", "hasAbility", unit_rows(ability_vector), negative_abilities))
        hero_vectors[hero] = estimate(facts)

    refined_abilities = {}
    fit_heroes = sorted(set(fit_owners.values()))
    for ability, initial in ability_vectors.items():
        if ability in owners:
            owner = owners[ability]
            negative_owners = unit_rows(np.asarray([vectors[hero] for hero in fit_heroes if hero != owner]))
            own_fact = ("tail", "hasAbility", unit_rows(hero_vectors[owner]), negative_owners)
            refined_abilities[ability] = estimate([*properties[ability], own_fact])
        else:
            refined_abilities[ability] = initial
    return hero_vectors | refined_abilities


def unit_rows(vectors):
    norm = np.linalg.norm(vectors, axis=-1, keepdims=True)
    return vectors / np.where(norm > 0, norm, 1)


def slot_components(model, fit, context, queries, entity_ids, relation_ids):
    inferred = encode_observed_nodes(model, fit, context, entity_ids, relation_ids)
    heads = [head for head, _, _ in queries]
    slots = model.entities[[entity_ids[f"slot:{slot}"] for slot in SLOTS]]
    head_vectors = np.asarray([inferred[head] for head in heads])
    complex_scores = score_query("tail", head_vectors, model.relations[relation_ids[SLOT_RELATION]]) @ slots.T
    attributes, label_count = attribute_slot_scores(fit, heads, context)
    return complex_scores, attributes, label_count


def slot_fusion(complex_scores, attributes, weight):
    return (1 - weight) * standardized(complex_scores) + weight * standardized(attributes)


def tune_slots(complex_scores, attributes, queries):
    correct = [SLOTS.index(tail.removeprefix("slot:")) for _, _, tail in queries]
    evaluations = []
    for weight in WEIGHTS:
        ranks = [average_rank(row, i) for row, i in zip(slot_fusion(complex_scores, attributes, weight), correct)]
        evaluations.append(ranking_metrics(ranks, hits=(1, 3)))
    def quality(index):
        return evaluations[index]["MRR"], evaluations[index]["Hits@1"]

    fusion = max(range(1, len(WEIGHTS) - 1), key=quality)
    overall = max(range(len(WEIGHTS)), key=quality)
    preferred = {0.0: "complex", 1.0: "attribute_naive_bayes"}.get(WEIGHTS[overall], "fusion")
    return WEIGHTS[fusion], preferred, [{"attribute_weight": w, **v} for w, v in zip(WEIGHTS, evaluations)]


def report_slots(complex_scores, attributes, queries, weight, fit_slot_labels):
    methods = {
        "complex": complex_scores, "attribute_naive_bayes": attributes,
        "fusion": slot_fusion(complex_scores, attributes, weight),
    }
    rows = {}
    for method, scores in methods.items():
        rows[method] = [
            {"ability": head, "correct_slot": tail.removeprefix("slot:"),
             "rank": average_rank(row, SLOTS.index(tail.removeprefix("slot:"))),
             "scores": dict(zip(SLOTS, row.tolist()))}
            for (head, _, tail), row in zip(queries, scores)
        ]
    return {
        "fit_slot_labels": fit_slot_labels, "attribute_weight": weight,
        "methods": {name: slot_metrics(data) for name, data in rows.items()},
    }, rows
