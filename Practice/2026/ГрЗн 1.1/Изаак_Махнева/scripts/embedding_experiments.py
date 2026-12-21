"""Оценка эмбеддингов UFC на скрытых парах и визуализация."""

from collections import Counter, defaultdict

import numpy as np
from scipy.sparse import csr_matrix
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, adjusted_rand_score, f1_score, roc_auc_score


def split_pairs(wins, seed):
    """Все направления одной пары попадают в одну выборку."""
    pairs = sorted({tuple(sorted(edge)) for edge in wins})
    degree = Counter(fighter for pair in pairs for fighter in pair)
    held_out = set()
    target = max(1, round(0.1 * len(pairs)))
    for index in np.random.default_rng(seed).permutation(len(pairs)):
        a, b = pairs[index]
        # Оставляем хотя бы одну обучающую пару у каждого бойца.
        if degree[a] > 1 and degree[b] > 1:
            held_out.add(index)
            degree[a] -= 1
            degree[b] -= 1
            if len(held_out) == 2 * target:
                break
    if len(held_out) < 2 * target:
        raise ValueError("Недостаточно пар для отложенных выборок.")
    held_out = sorted(held_out)
    # Перемешиваем перед делением, чтобы порядок IRI не влиял на выборку.
    held_out = np.random.default_rng(seed + 1).permutation(held_out)
    calibration = {pairs[index] for index in held_out[:target]}
    test = {pairs[index] for index in held_out[target:]}
    train = wins - {edge for edge in wins if tuple(sorted(edge)) in calibration | test}
    return train, calibration, test


def split_training_triples(train_wins, validation_wins, profile, type_pairs, seed, win_relation):
    """Разбиваем внешний train на две части с одинаковым набором узлов."""
    train = {(a, win_relation, b) for a, b in train_wins}
    validation = {(a, win_relation, b) for a, b in validation_wins}
    rng = np.random.default_rng(seed)
    for relation in sorted({r for _, r, _ in profile}):
        triples = sorted(triple for triple in profile if triple[1] == relation)
        cut = round(0.15 * len(triples))
        order = rng.permutation(len(triples))
        validation.update(triples[i] for i in order[:cut])
        train.update(triples[i] for i in order[cut:])

    # У каждого объекта есть два разных типа из RDF. Чередуем их по каждому классу.
    by_class = defaultdict(list)
    for concrete, individual in type_pairs:
        by_class[concrete[2]].append((concrete, individual))
    for pairs in by_class.values():
        for i, (concrete, individual) in enumerate(pairs):
            first, second = (concrete, individual) if i % 2 == 0 else (individual, concrete)
            train.add(first)
            validation.add(second)
    return train, validation


def ranking_metrics(ranks):
    ranks = np.array(ranks)
    return {
        "queries": len(ranks),
        "MR": float(ranks.mean()),
        "MRR": float(np.mean(1 / ranks)),
        **{f"Hits@{k}": float(np.mean(ranks <= k)) for k in (1, 3, 10)},
    }


def rank_triples(vectors, relations, truths, known, train, *, win_relation, fighters):
    """Ранжируем правильную тройку среди подстановок головы или хвоста."""
    from scipy.special import expit

    from embedding_model import score_matrix

    def rank(values, candidates, truth):
        trial = values[candidates]
        higher = np.count_nonzero(trial > values[truth])
        tied = np.count_nonzero(trial == values[truth])
        return float(higher + (1 + tied) / 2)

    rows = []
    for relation in sorted({r for _, r, _ in truths}):
        pairs = sorted((h, t) for h, r, t in truths if r == relation)
        known_heads, known_tails = defaultdict(set), defaultdict(set)
        for h, r, t in known:
            if r == relation:
                known_heads[t].add(h)
                known_tails[h].add(t)
        heads = tails = sorted(fighters)
        if relation != win_relation:
            heads, tails = sorted(known_tails), sorted(known_heads)
        head_ids = {node: i for i, node in enumerate(heads)}
        tail_ids = {node: i for i, node in enumerate(tails)}
        scores = score_matrix(vectors[heads], vectors[tails], relations[relation])
        head_count = Counter(h for h, r, _ in train if r == relation)
        tail_count = Counter(t for _, r, t in train if r == relation)
        head_baseline = np.array([head_count[node] for node in heads])
        tail_baseline = np.array([tail_count[node] for node in tails])
        head_pool, tail_pool = set(heads), set(tails)
        for h, t in pairs:
            tasks = (
                ("head", h, t, head_pool, known_heads[t], head_ids, scores[:, tail_ids[t]], head_baseline),
                ("tail", t, h, tail_pool, known_tails[h], tail_ids, scores[head_ids[h]], tail_baseline),
            )
            for side, truth, fixed, pool, alternatives, indices, values, baseline in tasks:
                candidates = [indices[node] for node in (pool - alternatives - {fixed}) | {truth}]
                target = indices[truth]
                # Сигмоида монотонна. Сортируем исходные баллы, сохраняя различия на краях диапазона.
                rows.append((h, relation, t, side, len(candidates), float(expit(values[target])),
                             rank(values, candidates, target), rank(baseline, candidates, target)))
    return rows


def rank_summary(rows):
    return {"ComplEx": ranking_metrics([row[-2] for row in rows]),
            "frequency": ranking_metrics([row[-1] for row in rows])}


def classify_pairs(vectors, scores, wins, train, calibration_pairs, test_pairs):
    """Сравниваем классификаторы на бойцах со скрытым исходом пары."""

    def examples(pairs):
        # Если оба направления известны как победы, единственной метки нет.
        directed = sorted((a, b) for a, b in wins if tuple(sorted((a, b))) in pairs and (b, a) not in wins)
        if not directed:
            raise ValueError("В выборке нет пар с однозначным победителем.")
        forward = np.array(directed, dtype=np.int64)
        return np.concatenate([forward, forward[:, ::-1]]), np.repeat([1, 0], len(forward))

    def one_hot_features(pairs):
        rows = np.repeat(np.arange(len(pairs)), 2)
        columns = pairs + [0, len(vectors)]
        return csr_matrix((np.ones(len(rows)), (rows, columns.ravel())),
                          shape=(len(pairs), 2 * len(vectors)))

    def embedding_features(pairs):
        a, b = vectors[pairs[:, 0]], vectors[pairs[:, 1]]
        a_real, a_imag = np.split(a, 2, axis=1)
        b_real, b_imag = np.split(b, 2, axis=1)
        return np.concatenate([a - b, a_imag * b_real - a_real * b_imag], axis=1)

    calibration, y_calibration = examples(calibration_pairs)
    test, y_test = examples(test_pairs)
    a, b = test.T
    wins_train = Counter(h for h, _ in train)
    losses_train = Counter(t for _, t in train)
    rate = np.array([(wins_train[i] + 1) / (wins_train[i] + losses_train[i] + 2)
                     for i in range(len(vectors))])
    majority = int(np.bincount(y_test).argmax())
    estimates = {
        "majority_test": np.full(len(test), 2 * majority - 1),
        "train_win_rate": rate[a] - rate[b],
        "ComplEx_direction": scores[a, b] - scores[b, a],
    }
    coefficients = {}
    for name, features in (("one_hot", one_hot_features), ("embeddings", embedding_features)):
        classifier = LogisticRegression(fit_intercept=False, max_iter=500)
        classifier.fit(features(calibration), y_calibration)
        estimates[name] = classifier.decision_function(features(test))
        coefficients[name] = classifier.coef_[0]

    metrics = {}
    for name, estimate in estimates.items():
        prediction = estimate > 0
        metrics[name] = {"accuracy": float(accuracy_score(y_test, prediction)),
                         "F1": float(f1_score(y_test, prediction, zero_division=0)),
                         "ROC_AUC": float(roc_auc_score(y_test, estimate))}
    return {"calibration_pairs": len(calibration) // 2, "test_pairs": len(test) // 2,
            "test_class_counts": np.bincount(y_test).tolist(), "majority_test_class": majority,
            "metrics": metrics}, coefficients["embeddings"]


def advantage_scores(vectors, coefficients):
    """Баллы классификатора для направленных пар без явного массива признаков пар."""
    real, imag = np.split(vectors, 2, axis=1)
    strength = vectors @ coefficients[:vectors.shape[1]]
    interaction = (imag * coefficients[vectors.shape[1]:]) @ real.T
    return strength[:, None] - strength[None, :] + (interaction - interaction.T)


def plot_clusters(vectors, fighters, divisions, labels, output, seed):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    category_names = sorted({divisions[i] for i in fighters})
    category_index = np.array([category_names.index(divisions[i]) for i in fighters])
    points = vectors[fighters]
    clusters = KMeans(n_clusters=len(category_names), n_init=20, random_state=seed).fit_predict(points)
    pca = PCA(n_components=2)
    coordinates = pca.fit_transform(points)
    variance = pca.explained_variance_ratio_
    colors = plt.get_cmap("tab20").colors[::2] + plt.get_cmap("tab20").colors[1::2]
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 6.25), layout="constrained", sharex=True, sharey=True)
    for ax, groups, names, title in (
        (axes[0], category_index, [labels[d] for d in category_names], "Основная весовая категория"),
        (axes[1], clusters, [f"Кластер {i + 1}" for i in range(len(category_names))], "Кластеры KMeans"),
    ):
        for index, name in enumerate(names):
            xy = coordinates[groups == index]
            ax.scatter(*xy.T, color=colors[index], label=name, s=12, alpha=0.72, edgecolors="none")
        ax.set(title=title, xlabel=f"PC1 · {variance[0]:.1%}")
        ax.grid(alpha=0.17, zorder=0)
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.13), ncol=3, fontsize=8, frameon=False)
    axes[0].set_ylabel(f"PC2 · {variance[1]:.1%}")
    fig.suptitle(f"UFC · эмбеддинги {len(fighters):,} бойцов".replace(",", " "), fontsize=16)
    fig.savefig(output, dpi=160)
    plt.close(fig)
    return {"fighters": len(fighters), "clusters": len(category_names),
            "ARI": float(adjusted_rand_score(category_index, clusters)), "PCA_variance": variance.tolist()}
