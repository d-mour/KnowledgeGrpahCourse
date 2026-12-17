"""Compare graph representations on the four frozen, author-disjoint test folds."""
import argparse
import json
import re
from collections import Counter
from itertools import chain
from pathlib import Path

import numpy as np
import pandas as pd
from rdflib import Graph, Namespace, RDFS
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.preprocessing import normalize

SEED = 42
ALIASES = {
    "babydoll", "babydolldance", "babydolltrend", "babydolldancetrend",
    "bicep", "biceps", "bicepstrend", "biceptrend", "bicepchallenge",
    "bicepflexchallenge", "bicepflexing", "bicepflextrend",
    "boo", "booo", "boooo", "bootrend", "skullcap", "skullcaptrend",
    "67", "6767", "67meme", "sixseven", "universallanguage", "unitedby67",
}
IGNORED = {"tiktok", "trend", "challenge", "meme", "memes", "video", "edit",
           "viral", "dance", "sound", "song", "about", "original", "like"}
GENERIC_SOUND = re.compile(
    r"original (sound|audio)|son original|som original|sonido original|"
    r"orijinal ses|suono originale|originalton|الصوت الأصلي|"
    r"オリジナル|оригинальн|звук оригинал|nhạc nền|suara asli", re.I
)


def read_csv(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def name_filter(trends, graph_path):
    graph = Graph().parse(graph_path, format="turtle")
    pilot = Namespace("https://example.org/tiktok-kg/pilot#")
    labels = [str(graph.value(pilot[f"trend_{trend}"], RDFS.label) or trend) for trend in trends]
    aliases = set(ALIASES)
    for name in chain(labels, (trend.replace("_", " ") for trend in trends)):
        words = re.findall(r"[a-z0-9]+", name.casefold())
        aliases.update(word for word in words if len(word) >= 4 and word not in IGNORED)
        for size in range(2, min(len(words), 6) + 1):
            for i in range(len(words) - size + 1):
                phrase = words[i:i + size]
                if any(word not in IGNORED and len(word) >= 4 for word in phrase):
                    aliases.add("".join(phrase))

    def is_name(value):
        compact = re.sub(r"[^a-z0-9]", "", value.casefold())
        return bool({compact, compact.removesuffix("trend"),
                     compact.removesuffix("challenge")} & aliases)

    return is_name


def features(row, is_name):
    values = {f"tag:{tag.casefold()}": 1 for tag in json.loads(row.hashtags_json)
              if tag and not is_name(tag)}
    if row.sound_id not in ("", "0"):
        values[f"id:{row.sound_id}"] = 1
    title = row.sound_title.casefold().strip()
    if title and not GENERIC_SOUND.search(title):
        title = " ".join(re.findall(r"[^\W_]+", title))
        if len(title) >= 4 and not is_name(title):
            values[f"title:{title}"] = 1
    return values


def probabilities(raw, temperature):
    # Row normalization keeps combination weights comparable across score scales.
    weights = np.maximum(raw, 0) ** (1 / temperature)
    totals = weights.sum(axis=1, keepdims=True)
    return np.divide(weights, totals, where=totals > 0, out=np.zeros_like(weights))


def graph_components(train, test, classes, is_name):
    """Project from video to observed feature nodes and through training videos."""
    encoder = DictVectorizer()
    x = encoder.fit_transform([features(row, is_name) for row in train.itertuples(index=False)])
    z = encoder.transform([features(row, is_name) for row in test.itertuples(index=False)])
    columns = encoder.get_feature_names_out()
    counts = np.asarray(x.sum(axis=0)).ravel()
    relation_weights = np.array([3 if c.startswith("id:") else 1.5 if c.startswith("title:")
                                 else 1 for c in columns])
    idf = np.log1p(len(train) / np.maximum(counts, 1))
    weight = np.sqrt(relation_weights) * (idf / idf.max()) ** 0.7
    train_weighted = normalize(x.multiply(weight).tocsr())
    test_weighted = normalize(z.multiply(weight).tocsr())
    y_train = train.trend_id.to_numpy()
    targets = (y_train[:, None] == classes[None, :]).astype(float)
    prior = targets.sum(axis=0) / len(train)
    direct = (test_weighted @ train_weighted.T).toarray()
    graph_neighbours = (train_weighted @ train_weighted.T).toarray()
    np.fill_diagonal(graph_neighbours, 0)
    # The second transition uses only the training graph.
    walk = probabilities(direct, 0.55) @ probabilities(graph_neighbours, 0.55)
    class_adjustment = np.maximum(1, targets.sum(axis=0)) ** 0.25
    paths = {
        "one_hop": probabilities((direct ** 2 @ targets) / class_adjustment, 1),
        "two_hop": probabilities((walk @ targets) / class_adjustment, 1),
    }
    embedding = TruncatedSVD(n_components=min(96, x.shape[1] - 1),
                             n_iter=9, random_state=SEED)
    u = normalize(embedding.fit_transform(train_weighted))
    v = normalize(embedding.transform(test_weighted))
    linear = LogisticRegression(C=9, max_iter=400, class_weight="balanced")
    sparse = LogisticRegression(C=12, max_iter=400, class_weight="balanced")
    paths["svd"] = linear.fit(u, y_train).predict_proba(v)
    paths["sparse"] = sparse.fit(train_weighted, y_train).predict_proba(test_weighted)
    paths["prior"] = np.broadcast_to(prior, paths["svd"].shape)
    assert np.array_equal(linear.classes_, classes)
    return paths


# Alternatives are fixed up front; only the inner folds select the weights.
BLENDS = [
    (a, b, c, 1 - a - b - c)
    for a in (0, 0.25, 0.5, 0.75, 1)
    for b in (0, 0.10, 0.25)
    for c in (0, 0.25, 0.5, 0.75, 1)
    if a + b + c <= 1
]


def blend(paths, weights):
    return sum(w * paths[key] for w, key in zip(weights, ("one_hop", "two_hop", "svd", "sparse"))
               if w) + 0.001 * paths["prior"]


def ranking(scores, gold, classes):
    true_scores = scores[np.arange(len(gold)), np.searchsorted(classes, gold)]
    return 1 + (scores > true_scores[:, None]).sum(axis=1) + (
        (scores == true_scores[:, None]).sum(axis=1) - 1) / 2


def choose_blend(train, classes, is_name):
    splitter = StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=SEED)
    out = []
    for a, b in splitter.split(train, train.trend_id, groups=train.handle):
        fit, valid = train.iloc[a], train.iloc[b]
        if set(fit.trend_id) != set(classes):
            continue
        out.append((graph_components(fit, valid, classes, is_name), valid.trend_id.to_numpy()))
    if not out:
        return (0.5, 0.10, 0.25, 0.15)

    def objective(weights):
        ranks = np.concatenate([ranking(blend(parts, weights), gold, classes)
                                for parts, gold in out])
        return (np.mean(ranks == 1), np.mean(1 / ranks))

    return max(BLENDS, key=objective)


def summarize(results):
    rows = []
    for name, group in results.groupby("model", sort=False):
        ranks = group["rank"].to_numpy(dtype=float)
        rows.append({
            "model": name, "videos": len(group), "top1_correct": int((group.predicted == group.gold).sum()),
            "accuracy": (group.predicted == group.gold).mean(),
            "balanced_accuracy": balanced_accuracy_score(group.gold, group.predicted),
            "Hits@3": np.nanmean(ranks <= 3) if np.isfinite(ranks).all() else np.nan,
            "MR": np.mean(ranks), "MRR": np.mean(1 / ranks),
        })
    return pd.DataFrame(rows)


def compare(base, reference, additions, graph_path):
    assert base.video_id.is_unique and reference.video_id.is_unique and additions.video_id.is_unique
    assert set(base.video_id).isdisjoint(additions.video_id)
    classes = np.array(sorted(reference.trend_id.unique()))
    is_name = name_filter(sorted(set(base.trend_id) | set(additions.trend_id)), graph_path)
    eligible = base.set_index("video_id").loc[reference.video_id].reset_index()
    assert (eligible.trend_id.to_numpy() == reference.trend_id.to_numpy()).all()
    results = []
    folds = []
    for name, column in [("ComplEx (исходный)", "complex"), ("ComplEx + логрегрессия (исходный)", "embeddings"),
                         ("One-hot (исходный)", "one_hot"), ("Совпадения (исходный)", "exact_match")]:
        for row in reference.itertuples(index=False):
            results.append(dict(model=name, fold=row.fold, video_id=row.video_id, gold=row.trend_id,
                                predicted=getattr(row, column),
                                rank=float(row.complex_rank) if column == "complex" else np.nan))
    for fold in sorted(reference.fold.unique()):
        train = eligible.loc[reference.fold.ne(fold).to_numpy()]
        test = eligible.loc[reference.fold.eq(fold).to_numpy()]
        assert set(train.handle).isdisjoint(test.handle)
        subset = additions[additions.trend_id.isin(classes) & ~additions.handle.isin(test.handle)]
        assert set(subset.handle).isdisjoint(test.handle)
        weights = choose_blend(train, classes, is_name)
        print(f"Часть {fold}: {len(train)} исходных, {len(subset)} новых, {len(test)} проверочных",
              flush=True)
        folds.append(dict(fold=fold, original_train=len(train), extra_train=len(subset), test=len(test),
                          weights=str(weights)))
        for label, fit in [("520 роликов", train), ("с добором", pd.concat([train, subset]))]:
            if label == "с добором" and not len(additions):
                continue
            parts = graph_components(fit, test, classes, is_name)
            for method, scores in [("SVD графа + логрегрессия", parts["svd"]),
                                   ("Ранжирование по графу", blend(parts, weights))]:
                guesses = classes[scores.argmax(axis=1)]
                ranks = ranking(scores, test.trend_id.to_numpy(), classes)
                for row, pred, rank in zip(test.itertuples(index=False), guesses, ranks):
                    results.append(dict(model=f"{method} ({label})", fold=fold, video_id=row.video_id,
                                        gold=row.trend_id, predicted=pred, rank=rank))
    predictions = pd.DataFrame(results)
    return summarize(predictions), predictions, pd.DataFrame(folds)


def compare_expanded_classes(base, additions, reference, folds, graph_path):
    """Test the 40-class task on the original videos, with new rows only in training."""
    import ast

    classes = np.array(sorted(base.trend_id.unique()))
    is_name = name_filter(classes, graph_path)
    fold_by_video = reference.set_index("video_id").fold
    covered = base[base.video_id.isin(fold_by_video.index)].copy()
    covered["fold"] = covered.video_id.map(fold_by_video)
    fold_by_author = covered.groupby("handle").fold.first().to_dict()
    assert covered.groupby("handle").fold.nunique().max() == 1
    rare = base[~base.video_id.isin(fold_by_video.index)].copy()
    part_sizes = Counter(zip(covered.trend_id, covered.fold))
    for handle, group in rare.groupby("handle", sort=True):
        if handle in fold_by_author:
            continue
        chosen = min(sorted(folds.fold), key=lambda fold: (
            sum(part_sizes[(label, fold)] for label in group.trend_id),
            sum(part_sizes[(label, fold)] for label in classes),
        ))
        fold_by_author[handle] = chosen
        part_sizes.update((label, chosen) for label in group.trend_id)
    fixed = base.assign(fold=base.handle.map(fold_by_author))
    predictions = []
    for record in folds.itertuples(index=False):
        test = fixed[fixed.fold.eq(record.fold)]
        fit = pd.concat([fixed[~fixed.fold.eq(record.fold)],
                         additions[~additions.handle.isin(test.handle)]])
        assert set(fit.handle).isdisjoint(test.handle)
        assert set(fit.trend_id) == set(classes)
        paths = graph_components(fit, test, classes, is_name)
        weights = ast.literal_eval(record.weights)
        for method, scores in [("SVD графа + логрегрессия (40 классов)", paths["svd"]),
                               ("Ранжирование по графу (40 классов)", blend(paths, weights))]:
            ranks = ranking(scores, test.trend_id.to_numpy(), classes)
            for row, pred, rank in zip(test.itertuples(index=False),
                                       classes[scores.argmax(axis=1)], ranks):
                predictions.append(dict(model=method, fold=record.fold, video_id=row.video_id,
                                        gold=row.trend_id, predicted=pred, rank=rank))
    return summarize(pd.DataFrame(predictions)), pd.DataFrame(predictions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True, help="Распакованный локальный пакет")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    base = read_csv(args.data_dir / "video_metadata_520.csv")
    reference = read_csv(args.data_dir / "fixed_reference_predictions.csv")
    additions = read_csv(args.data_dir / "new_video_metadata.csv")
    graph = args.data_dir / "tiktok_knowledge_graph.ttl"
    metrics, predictions, folds = compare(base, reference, additions, graph)
    metrics.to_csv(args.output_dir / "comparison_metrics.csv", index=False)
    predictions.to_csv(args.output_dir / "comparison_predictions.csv", index=False)
    folds.to_csv(args.output_dir / "comparison_folds.csv", index=False)
    print(metrics.round(4).to_string(index=False))
    if len(additions):
        expanded, expanded_predictions = compare_expanded_classes(
            base, additions, reference, folds, graph)
        expanded.to_csv(args.output_dir / "expanded_classes_metrics.csv", index=False)
        expanded_predictions.to_csv(args.output_dir / "expanded_classes_predictions.csv", index=False)
        print(expanded.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
