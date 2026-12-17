# -*- coding: utf-8 -*-
"""Графики для ноутбука: граф вокруг персонажа, состав данных, обучение, метрики, результаты задач."""
from collections import Counter

import matplotlib.pyplot as plt
import numpy as np

BLUE, ORANGE, GREY, GREEN = "#2E75B6", "#ED7D31", "#A5A5A5", "#70AD47"


def neighbourhood(triples, label, center, per_relation=2, max_nodes=16, ax=None):
    """Кусочек графа вокруг одного узла: не больше per_relation связей каждого типа,
    чтобы на картинке были разные отношения."""
    import networkx as nx
    taken, edges = Counter(), []
    for s, p, o in triples:
        if center in (s, o) and taken[p] < per_relation and len(edges) < max_nodes:
            edges.append((s, p, o))
            taken[p] += 1
    G = nx.MultiDiGraph()
    for s, p, o in edges:
        G.add_edge(s, o, label=p)
    if ax is None:
        _, ax = plt.subplots(figsize=(13, 9))
    pos = nx.spring_layout(nx.Graph(G), seed=3, k=1.4)
    colors = [ORANGE if n == center else BLUE for n in G.nodes]
    nx.draw_networkx_nodes(G, pos, node_color=colors, node_size=[1500 if n == center else 700 for n in G.nodes],
                           alpha=0.85, ax=ax)
    nx.draw_networkx_edges(G, pos, arrows=True, arrowsize=14, edge_color=GREY, ax=ax,
                           connectionstyle="arc3,rad=0.06", min_target_margin=14)
    nx.draw_networkx_labels(G, pos, {n: _short(label(n)) for n in G.nodes}, font_size=12, ax=ax)
    edge_labels = {(s, o): p for s, o, p in G.edges(data="label")}
    nx.draw_networkx_edge_labels(G, pos, edge_labels, font_size=10, font_color="#C00000", ax=ax)
    ax.margins(0.12)
    ax.set_title(f"Триплеты вокруг узла «{label(center)}» (стрелка: субъект -> объект)")
    ax.axis("off")
    return ax.figure


def _short(text, n=22):
    return text if len(text) <= n else text[:n - 1] + "…"


def relation_counts(triples):
    counts = Counter(p for _, p, _ in triples).most_common()
    fig, ax = plt.subplots(figsize=(10, 6))
    names, values = zip(*counts)
    ax.barh(names[::-1], values[::-1], color=BLUE)
    for i, v in enumerate(values[::-1]):
        ax.text(v + 5, i, str(v), va="center", fontsize=8)
    ax.set_xlabel("число триплетов")
    ax.set_title(f"Из чего состоит граф для обучения: {len(triples)} триплетов, {len(counts)} отношений")
    fig.tight_layout()
    return fig


def loss_curves(losses):
    """losses: {"TransE": [...], "ComplEx": [...]} — loss по эпохам. Шкалы у функций потерь разные,
    поэтому у каждой модели своя ось."""
    fig, axes = plt.subplots(1, len(losses), figsize=(13, 4.5))
    for ax, (name, values) in zip(np.atleast_1d(axes), losses.items()):
        ax.plot(range(1, len(values) + 1), values, color=BLUE if name == "TransE" else ORANGE)
        ax.set_title(f"{name}: loss по эпохам")
        ax.set_xlabel("эпоха")
        ax.set_ylabel("loss")
        ax.grid(alpha=0.3)
    fig.tight_layout()
    return fig


def train_vs_valid(rows):
    """rows: [(модель, mrr_train, mrr_valid)] — разрыв между ними показывает переобучение."""
    fig, ax = plt.subplots(figsize=(8, 4.5))
    x = np.arange(len(rows))
    tr = [r[1] for r in rows]
    va = [r[2] for r in rows]
    ax.bar(x - 0.18, tr, 0.36, label="MRR на train (видела при обучении)", color=GREY)
    ax.bar(x + 0.18, va, 0.36, label="MRR на valid (не видела)", color=BLUE)
    for i in range(len(rows)):
        ax.text(i - 0.18, tr[i] + 0.01, f"{tr[i]:.2f}", ha="center", fontsize=9)
        ax.text(i + 0.18, va[i] + 0.01, f"{va[i]:.2f}", ha="center", fontsize=9)
    ax.set_xticks(x, [r[0] for r in rows])
    ax.set_ylabel("MRR")
    ax.set_ylim(0, 1)
    ax.set_title("Запоминание (train) и обобщение (valid)")
    ax.legend(loc="upper left")
    fig.tight_layout()
    return fig


def metrics_bars(metrics):
    """metrics: {"TransE": {...}, "ComplEx": {...}} — MRR и Hits@N рядом."""
    keys = ["MRR", "Hits@1", "Hits@3", "Hits@10"]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    x = np.arange(len(keys))
    for j, (name, m) in enumerate(metrics.items()):
        vals = [m[k] for k in keys]
        bars = ax.bar(x + (j - 0.5) * 0.36, vals, 0.36, label=name, color=[ORANGE, BLUE][j % 2])
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.01, f"{v:.2f}", ha="center", fontsize=9)
    ax.set_xticks(x, keys)
    ax.set_ylim(0, 0.55)
    ax.set_title("Метрики на valid (больше — лучше)")
    ax.legend()
    fig.tight_layout()
    return fig


def rank_histogram(ranks_by_model):
    """Куда в списке из ~1 150 кандидатов попадает верный ответ."""
    bins = [(1, 1, "1"), (2, 3, "2–3"), (4, 10, "4–10"), (11, 50, "11–50"), (51, 200, "51–200"),
            (201, 10 ** 9, ">200")]
    fig, ax = plt.subplots(figsize=(9, 4.5))
    x = np.arange(len(bins))
    for j, (name, ranks) in enumerate(ranks_by_model.items()):
        ranks = np.asarray(ranks)
        share = [((ranks >= lo) & (ranks <= hi)).mean() for lo, hi, _ in bins]
        bars = ax.bar(x + (j - 0.5) * 0.36, share, 0.36, label=name, color=[ORANGE, BLUE][j % 2])
        for b, v in zip(bars, share):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.005, f"{v:.0%}", ha="center", fontsize=8)
    ax.set_xticks(x, [b[2] for b in bins])
    ax.set_xlabel("место верного ответа в списке")
    ax.set_ylabel("доля триплетов valid")
    ax.set_title("Где оказывается верный ответ")
    ax.legend()
    fig.tight_layout()
    return fig


def neighbours_table(kg, label, center, candidates, k=5):
    """Ближайшие по косинусу векторы среди candidates (например, среди персонажей)."""
    cands = [c for c in candidates if kg.has(c) and c != center]
    X = kg.embeddings(cands)
    v = kg.embeddings([center])[0]
    cos = X @ v / (np.linalg.norm(X, axis=1) * np.linalg.norm(v) + 1e-12)
    order = np.argsort(-cos)[:k]
    return [f"{label(cands[i])} ({cos[i]:.2f})" for i in order]


def accuracy_bars(res):
    names = ["самый частый класс", "векторы TransE", "one-hot соседей"]
    vals = [res["accuracy_majority"], res["accuracy_embeddings"], res["accuracy_onehot"]]
    fig, ax = plt.subplots(figsize=(7, 4))
    bars = ax.bar(names, vals, color=[GREY, BLUE, GREEN])
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.01, f"{v:.0%}", ha="center")
    ax.set_ylim(0, 1)
    ax.set_ylabel("accuracy на тесте")
    ax.set_title(f"Герой или злодей: {res['test_size']} персонажей после главы 150")
    fig.tight_layout()
    return fig


def confusion(pred_df):
    labels = ["hero", "villain"]
    m = np.array([[((pred_df.true == t) & (pred_df.pred == p)).sum() for p in labels] for t in labels])
    fig, ax = plt.subplots(figsize=(4.5, 4))
    ax.imshow(m, cmap="Blues")
    for i in range(2):
        for j in range(2):
            ax.text(j, i, m[i, j], ha="center", va="center", fontsize=14,
                    color="white" if m[i, j] > m.max() / 2 else "black")
    ax.set_xticks([0, 1], ["герой", "злодей"])
    ax.set_yticks([0, 1], ["герой", "злодей"])
    ax.set_xlabel("предсказано")
    ax.set_ylabel("на самом деле")
    ax.set_title("Матрица ошибок (векторы TransE)")
    fig.tight_layout()
    return fig


def who_defeats_bars(rows, known):
    """rows: [(имя, вероятность)], known: имена, о победе которых граф знает явно."""
    fig, ax = plt.subplots(figsize=(9, 5))
    names = [r[0] for r in rows][::-1]
    vals = [r[1] for r in rows][::-1]
    colors = [GREY if n in known else ORANGE for n in names]
    ax.barh(names, vals, color=colors)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=GREY, label="граф знает явно (запомнила)"),
                       Patch(color=ORANGE, label="прямого факта нет (предложила сама)")], loc="lower right")
    ax.set_xlabel("вероятность среди всех кандидатов (softmax)")
    ax.set_title("Кто победит Tomura Shigaraki: топ-10 по модели")
    fig.tight_layout()
    return fig
