# -*- coding: utf-8 -*-
"""Пункты 6-8 практикума: кластеризация, классификация и предсказание недостающих связей
с помощью векторов, выученных моделью (TransE)."""
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import accuracy_score, adjusted_rand_score
from xgboost import XGBClassifier


# ---------------------------------------------------------------- 6. Кластеризация
def clustering(kg, sides, n_clusters=2, seed=0):
    """6.1: кластеризуем персонажей по их векторам; ожидаемые кластеры — сторона
    (герой / злодей) по роду занятий. Связи hasOccupation в обучение не попадали.
    6.3: PCA до 2D — только для рисунка; KMeans работает в исходном пространстве векторов (100 измерений у TransE).
    """
    chars = sorted(c for c in sides if kg.has(c))
    X = kg.embeddings(chars)
    xy = PCA(n_components=2, random_state=seed).fit_transform(X)
    km = KMeans(n_clusters=n_clusters, n_init=50, max_iter=500, random_state=seed)
    clusters = km.fit_predict(X)
    # Номера кластеров KMeans произвольны: перенумеруем по доле героев (больше героев -> cluster0),
    # чтобы цвета на двух рисунках соответствовали друг другу. На ARI это не влияет.
    is_hero = np.array([sides[c] == "hero" for c in chars])
    order = sorted(range(n_clusters), key=lambda k: -is_hero[clusters == k].mean())
    clusters = np.array([order.index(k) for k in clusters])
    df = pd.DataFrame({"character": chars, "x": xy[:, 0], "y": xy[:, 1],
                       "side": [sides[c] for c in chars],
                       "cluster": [f"cluster{k}" for k in clusters]})
    ari = adjusted_rand_score(df["side"], df["cluster"])
    return df, ari


def plot_clusters(df, path=None, names=None):
    """6.4 и 6.6: две картинки рядом — ожидаемые классы и найденные KMeans кластеры."""
    import matplotlib
    matplotlib.use("Agg") if path else None
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(14, 6.5))
    for ax, hue, title in ((axes[0], "side", "Ожидаемые классы: герой / злодей"),
                           (axes[1], "cluster", "Кластеры KMeans")):
        for value, part in df.groupby(hue):
            ax.scatter(part["x"], part["y"], s=14, alpha=0.7, label=value)
        for _, row in df.iterrows():
            if names and row["character"] in names:
                ax.annotate(names[row["character"]], (row["x"], row["y"]), fontsize=7)
        ax.set_title(title)
        ax.set_xlabel("PCA 1")
        ax.set_ylabel("PCA 2")
        ax.legend()
    fig.tight_layout()
    if path:
        fig.savefig(path, dpi=120)
        plt.close(fig)
    return fig


# ---------------------------------------------------------------- 7. Классификация
def onehot_dataset(triples, train_chars, test_chars):
    """7.4.2: базовое представление без модели — one-hot по соседям персонажа в графе
    (с какими причудами, организациями, сражениями, арками он связан)."""
    neigh = {}
    for s, p, o in triples:
        neigh.setdefault(s, set()).add(f"{p}>{o}")
        neigh.setdefault(o, set()).add(f"{p}<{s}")
    vocab = sorted({f for c in train_chars for f in neigh.get(c, ())})
    pos = {f: i for i, f in enumerate(vocab)}

    def encode(chars):
        X = np.zeros((len(chars), len(vocab)))
        for i, c in enumerate(chars):
            for f in neigh.get(c, ()):
                if f in pos:
                    X[i, pos[f]] = 1
        return X
    return encode(train_chars), encode(test_chars)


def classification(kg, sides, debut, cutoff, triples, seed=0):
    """7.1: признак — сторона персонажа (герой / злодей); данные — его вектор TransE.
    7.2: обучающая и тестовая части — по критерию п. 2.3 (номер главы): в обучении
    персонажи, дебютировавшие до главы cutoff, в тесте — более поздние.
    7.3: XGBoost. 7.4: сравнение с самым частым классом и с one-hot представлением."""
    chars = sorted(c for c in sides if c in debut and kg.has(c))
    train_c = [c for c in chars if debut[c] < cutoff]
    test_c = [c for c in chars if debut[c] >= cutoff]
    y_tr = np.array([int(sides[c] == "villain") for c in train_c])   # 1 — злодей, 0 — герой
    y_te = np.array([int(sides[c] == "villain") for c in test_c])

    def xgb():
        return XGBClassifier(n_estimators=500, max_depth=5, random_state=seed,
                             eval_metric="logloss")

    emb_clf = xgb().fit(kg.embeddings(train_c), y_tr)
    pred = emb_clf.predict(kg.embeddings(test_c))
    acc_emb = accuracy_score(y_te, pred)

    majority = np.bincount(y_te).argmax()            # 7.4.1: самый частый класс в тесте
    acc_major = accuracy_score(y_te, np.full_like(y_te, majority))

    O_tr, O_te = onehot_dataset(triples, train_c, test_c)   # 7.4.2: one-hot вместо векторов
    acc_onehot = accuracy_score(y_te, xgb().fit(O_tr, y_tr).predict(O_te))

    return {
        "train_size": len(y_tr), "test_size": len(y_te),
        "test_classes": {"герои": int((y_te == 0).sum()), "злодеи": int((y_te == 1).sum())},
        "accuracy_embeddings": acc_emb,
        "accuracy_majority": acc_major,
        "accuracy_onehot": acc_onehot,
        "onehot_features": O_tr.shape[1],
        "predictions": pd.DataFrame({"character": test_c, "debut": [debut[c] for c in test_c],
                                     "true": [sides[c] for c in test_c],
                                     "pred": ["villain" if p else "hero" for p in pred]}),
    }


# ---------------------------------------------------------------- 8. Предсказание связей
def softmax(scores):
    """Вероятность каждого триплета среди кандидатов: softmax оценок модели.
    (Оценка TransE — минус расстояние ||h + r - t||, её сигмоида почти всегда ~0.)"""
    e = np.exp(scores - scores.max())
    return e / e.sum()


def rank_metrics(ranks):
    ranks = np.asarray(ranks, dtype=float)
    return {"MR": ranks.mean(), "MRR": (1 / ranks).mean(),
            "Hits@1": (ranks <= 1).mean(), "Hits@3": (ranks <= 3).mean(),
            "Hits@10": (ranks <= 10).mean()}


def link_prediction(kg, test_triples, candidates, known):
    """8.1: предсказываемый тип сущности — персонаж-победитель в связи «defeated».
    8.2: для каждого тестового триплета (победитель, defeated, побеждённый) победитель
    заменяется на всех остальных персонажей (8.2.1), модель даёт вероятность каждому
    триплету (8.2.2), список сортируется по убыванию (8.2.3), и запоминается позиция
    настоящего триплета (8.2.4). Негативы, которые на самом деле верны (известные
    триплеты), из списка убираются (фильтрованная оценка)."""
    candidates = [c for c in candidates if kg.has(c)]
    rows = []
    for h, r, t in test_triples:
        if not (kg.has(h) and kg.has(t)):
            continue
        # «Y победил самого себя» — не кандидат: исключаем побеждённого из списка.
        negatives = [c for c in candidates if c not in (h, t) and (c, r, t) not in known]
        scores, _ = kg.score([(h, r, t)] + [(c, r, t) for c in negatives])
        probs = softmax(scores)
        # Ранжируем по оценке модели (вероятность = softmax оценок, порядок тот же).
        # При равных оценках берём середину группы равных («реалистичный» ранг).
        rank = 1 + (scores[1:] > scores[0]).sum() + (scores[1:] == scores[0]).sum() / 2
        rows.append({"winner": h, "defeated": t, "prob": float(probs[0]),
                     "rank": rank, "candidates": len(negatives) + 1})
    df = pd.DataFrame(rows)
    metrics = rank_metrics(df["rank"]) if len(df) else {}
    n = int(df["candidates"].mean()) if len(df) else 0
    random_mrr = sum(1 / k for k in range(1, n + 1)) / n if n else 0
    return df, metrics, random_mrr


def filtered_ranks(kg, triples, known):
    """Место каждого триплета при замене субъекта и объекта на все узлы (фильтрованное,
    «реалистичное» при равных оценках) — то же, что считает PyKEEN, но с рангами по отдельности."""
    import torch
    ents = list(kg.entity_to_id)
    idx = torch.arange(len(ents))
    ranks = []
    for s, p, o in triples:
        for side in ("head", "tail"):
            h = idx if side == "head" else torch.full_like(idx, kg.entity_to_id[s])
            t = idx if side == "tail" else torch.full_like(idx, kg.entity_to_id[o])
            r = torch.full_like(idx, kg.relation_to_id[p])
            with torch.no_grad():
                sc = kg.model.score_hrt(torch.stack([h, r, t], 1)).view(-1).numpy()
            true_i = kg.entity_to_id[s if side == "head" else o]
            mask = np.ones(len(ents), bool)
            for j, e in enumerate(ents):
                cand = (e, p, o) if side == "head" else (s, p, e)
                if j != true_i and cand in known:
                    mask[j] = False
            mask[true_i] = False
            others = sc[mask]
            ranks.append(1 + (others > sc[true_i]).sum() + (others == sc[true_i]).sum() / 2)
    return np.array(ranks)


def who_defeats(kg, villain, candidates, k=5):
    """Сценарий проекта: кто, по мнению модели, скорее всего победит этого злодея."""
    cands = [c for c in candidates if kg.has(c) and c != villain]
    scores, _ = kg.score([(c, "defeated", villain) for c in cands])
    probs = softmax(scores)
    order = np.argsort(-scores)[:k]
    return [(cands[i], float(probs[i])) for i in order]
