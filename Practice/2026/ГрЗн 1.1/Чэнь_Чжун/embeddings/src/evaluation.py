"""Filtered ranking, clustering and classification from the trained graph."""

from collections import Counter, defaultdict

import matplotlib
import numpy as np
from scipy.cluster.vq import kmeans2
from scipy.optimize import minimize
from scipy.special import expit

matplotlib.use("Agg")
from matplotlib import pyplot as plt

from lol_graph import SEED, SLOT_RELATION, SLOTS


def ranking_metrics(ranks, hits=(1, 3, 10)):
    ranks = np.asarray(ranks, dtype=float)
    return {
        "MR": float(ranks.mean()),
        "MRR": float((1.0 / ranks).mean()),
        **{f"Hits@{n}": float((ranks <= n).mean()) for n in hits},
    }


def frequency_scorer(train, relation_count, entity_count):
    """Score candidates by their observed endpoint count for this relation."""
    counts = {}
    for side, column in (("head", 0), ("tail", 2)):
        matrix = np.zeros((relation_count, entity_count), dtype=float)
        np.add.at(matrix, (train[:, 1], train[:, column]), 1)
        counts[side] = matrix

    def score(triples, side):
        return counts[side][triples[:, 1]]

    return score


def filtered_validation_ranks(candidate_scores, triples, observed):
    """Replace head and tail separately, filtering other known positive facts."""
    known_heads, known_tails = defaultdict(set), defaultdict(set)
    for head, relation, tail in observed:
        known_heads[relation, tail].add(head)
        known_tails[head, relation].add(tail)

    rows = []
    for start in range(0, len(triples), 128):
        batch = triples[start : start + 128]
        head_scores = candidate_scores(batch, "head")
        tail_scores = candidate_scores(batch, "tail")
        for (head, relation, tail), hs, ts in zip(batch, head_scores, tail_scores):
            hs[list(known_heads[relation, tail] - {head})] = -np.inf
            ts[list(known_tails[head, relation] - {tail})] = -np.inf
            rows.append((average_rank(hs, head), average_rank(ts, tail)))
    return np.asarray(rows)


def validation_metrics(ranks, triples):
    def summarize(part):
        return {
            "combined": ranking_metrics(part),
            "head": ranking_metrics(part[:, 0]),
            "tail": ranking_metrics(part[:, 1]),
        }

    labels = np.asarray([relation for _, relation, _ in triples])
    by_relation = {}
    for relation in sorted(set(labels)):
        part = ranks[labels == relation]
        by_relation[relation] = {"triples": len(part), **summarize(part)}
    return {"triples": len(triples), "prediction_count": int(ranks.size),
            **summarize(ranks), "by_relation": by_relation}


def average_rank(scores, correct):
    """Give tied scores their mean position."""
    ties = np.isclose(scores, scores[correct], atol=1e-12, rtol=1e-10)
    higher = (scores > scores[correct]) & ~ties
    return float(1 + higher.sum() + (ties.sum() - 1) / 2)


def adjusted_rand(labels, clusters):
    def pair_count(counts):
        return sum(n * (n - 1) // 2 for n in counts)

    total = pair_count([len(labels)])
    matching = pair_count(Counter(zip(labels, clusters)).values())
    same_label = pair_count(Counter(labels).values())
    same_cluster = pair_count(Counter(clusters).values())
    denominator = (same_label + same_cluster) * total - 2 * same_label * same_cluster
    if denominator == 0:
        return 1.0
    return 2 * (matching * total - same_label * same_cluster) / denominator


def cluster_vectors(heroes, vectors, figure_path):
    names = sorted(heroes)
    labels = [heroes[hero]["class"] for hero in names]
    vectors = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
    cluster_count = len(set(labels))
    best_inertia = np.inf
    for restart in range(20):
        centers, assigned = kmeans2(vectors, cluster_count, iter=100, minit="++", seed=SEED + restart)
        inertia = np.sum((vectors - centers[assigned]) ** 2)
        if len(set(assigned)) == cluster_count and inertia < best_inertia:
            best_inertia, clusters = inertia, assigned
    if not np.isfinite(best_inertia):
        raise ValueError("K-means yielded empty clusters on every restart")

    centered = vectors - vectors.mean(axis=0)
    _, singular, axes = np.linalg.svd(centered, full_matrices=False)
    projected = centered @ axes[:2].T
    explained = singular[:2] ** 2 / np.sum(singular**2)
    partition = [f"Cluster {number + 1}" for number in clusters]
    draw_cluster_plot(projected, explained, labels, partition, figure_path)
    points = [
        {
            "champion": hero, "primary_class": label, "cluster": cluster,
            "pc1": float(point[0]), "pc2": float(point[1]),
        }
        for hero, label, cluster, point in zip(names, labels, partition, projected)
    ]
    return {
        "champions": len(names), "clusters": cluster_count,
        "ARI": adjusted_rand(labels, partition), "PCA_explained": explained.tolist(),
        "primary_class_sizes": dict(sorted(Counter(labels).items())),
        "cluster_sizes": dict(sorted(Counter(partition).items())),
    }, points


def draw_cluster_plot(projected, explained, labels, partition, path):
    colors = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#405261"]
    fig, axes = plt.subplots(1, 2, figsize=(12, 5), sharex=True, sharey=True, layout="constrained")
    fig.suptitle(f"League of Legends · {len(labels)} champion embeddings", fontsize=16, fontweight="bold")
    for ax, title, groups in zip(axes, ("Data Dragon primary class", "K-means clusters"), (labels, partition)):
        for group, color in zip(sorted(set(groups)), colors):
            points = projected[np.asarray(groups) == group]
            ax.scatter(*points.T, c=color, edgecolors="white", linewidths=0.4, s=34, alpha=0.85, label=group)
        ax.set_title(title, loc="left", fontsize=12)
        ax.set_xlabel(f"PC1 ({explained[0]:.1%} variance)")
        ax.grid(alpha=0.16)
        ax.spines[["top", "right"]].set_visible(False)
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=3, frameon=False)
    axes[0].set_ylabel(f"PC2 ({explained[1]:.1%} variance)")
    fig.savefig(path, dpi=180)
    plt.close(fig)


def one_hot_neighborhood(champions, graph, train_heroes):
    """Encode observed stat or skill-property bins and sum across each hero's skills."""
    features = defaultdict(Counter)
    owner = {tail: head for head, rel, tail in graph if rel == "hasAbility"}
    for head, relation, tail in graph:
        if head.startswith("champion:") and relation.startswith("stat:"):
            features[head][relation, tail] += 1
        elif head in owner and relation != SLOT_RELATION:
            features[owner[head]][relation, tail] += 1
    # Do not use slot facts here. Slot supervision in the embedding is an auxiliary graph signal.
    keys = sorted({key for hero in train_heroes for key in features[f"champion:{hero}"]})
    matrix = [[features[f"champion:{hero}"][key] for key in keys] for hero in champions]
    return np.asarray(matrix, dtype=float)


def logistic_predictions(features, labels, is_train, regularization=0.01):
    train, test = features[is_train], features[~is_train]
    mean, scale = train.mean(axis=0), train.std(axis=0)
    scale[scale == 0] = 1
    train = np.column_stack((np.ones(len(train)), (train - mean) / scale))
    test = np.column_stack((np.ones(len(test)), (test - mean) / scale))
    y = labels[is_train]

    def objective(weights):
        logits = train @ weights
        loss = np.mean(np.logaddexp(0, logits) - y * logits)
        loss += regularization * (weights[1:] @ weights[1:]) / 2
        gradient = (train.T @ (expit(logits) - y)) / len(y)
        gradient[1:] += regularization * weights[1:]
        return loss, gradient

    result = minimize(objective, np.zeros(train.shape[1]), jac=True, method="L-BFGS-B")
    if not result.success:
        raise RuntimeError(f"Logistic regression did not converge: {result.message}")
    return (test @ result.x >= 0).astype(int)


def classify_features(heroes, train_heroes, embeddings, graph):
    names = sorted(heroes)
    labels = np.asarray([heroes[hero]["range_class"] for hero in names])
    is_train = np.asarray([hero in train_heroes for hero in names])
    test_labels = labels[~is_train]
    one_hot = one_hot_neighborhood(names, graph, train_heroes)
    majority = int(np.bincount(test_labels).argmax())
    predictions = {
        "embedding": logistic_predictions(embeddings, labels, is_train),
        "one_hot": logistic_predictions(one_hot, labels, is_train),
        "majority": np.full(test_labels.shape, majority),
    }
    accuracy = {name: float((predicted == test_labels).mean()) for name, predicted in predictions.items()}
    rows = [
        {"champion": hero, "truth": int(test_labels[i]),
         **{name: int(predicted[i]) for name, predicted in predictions.items()}}
        for i, hero in enumerate(np.asarray(names)[~is_train])
    ]
    return {
        "train_champions": int(is_train.sum()), "test_champions": int((~is_train).sum()),
        "test_class_sizes": dict(sorted(Counter(test_labels.tolist()).items())),
        "majority_class": majority, "one_hot_features": one_hot.shape[1], "accuracy": accuracy,
        "embedding_minus_majority_pp": 100 * (accuracy["embedding"] - accuracy["majority"]),
        "embedding_minus_one_hot_pp": 100 * (accuracy["embedding"] - accuracy["one_hot"]),
    }, rows


def slot_metrics(rows):
    return {
        "test_triples": len(rows),
        "metrics": ranking_metrics([row["rank"] for row in rows], hits=(1, 3)),
        "by_slot": {
            slot: ranking_metrics([row["rank"] for row in rows if row["correct_slot"] == slot], hits=(1, 3))
            for slot in SLOTS
        },
    }


def attribute_slot_scores(train, heads, context=()):
    """Fit naive Bayes on training properties, then score queries using observed properties."""
    fields = ("hasCooldownBand", "hasCastRangeBand")
    attributes = {(head, relation): tail for head, relation, tail in train if relation in fields}
    labels = {head: tail.removeprefix("slot:") for head, relation, tail in train if relation == SLOT_RELATION}

    def feature(table, head, field):
        return table.get((head, field), "<missing>")

    priors = Counter(labels.values())
    counts = Counter((label, field, feature(attributes, head, field))
                     for head, label in labels.items() for field in fields)
    cardinality = {field: len({feature(attributes, head, field) for head in labels}) + 1 for field in fields}
    observed = attributes | {(head, relation): tail for head, relation, tail in context if relation in fields}
    scores = np.asarray([
        [
            np.log((priors[label] + 1) / (len(labels) + len(SLOTS)))
            + sum(np.log((counts[label, field, feature(observed, head, field)] + 1) / (priors[label] + cardinality[field]))
                  for field in fields)
            for label in SLOTS
        ]
        for head in heads
    ])
    return scores, len(labels)


