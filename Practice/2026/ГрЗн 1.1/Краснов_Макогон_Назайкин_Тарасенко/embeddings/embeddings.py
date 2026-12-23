from collections import Counter
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from pykeen.models import DistMult
from pykeen.training import SLCWATrainingLoop
from pykeen.triples import TriplesFactory
from rdflib import Graph, Namespace
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import adjusted_rand_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import MultiLabelBinarizer


SEED = 42
FOLDER = Path(__file__).resolve().parent
GRAPH = FOLDER.parent / "data" / "updated_graph.ttl"
SAMPLE = FOLDER / "battles.csv.gz"
PLOT = FOLDER / "clusters_standalone.png"
LOSS_PLOT = FOLDER / "loss.png"


def load_decks():
    graph = Graph().parse(GRAPH, format="turtle")
    cr = Namespace(dict(graph.namespaces())["cr"])
    costs = {str(graph.value(card, cr["name"])): int(cost)
             for card, cost in graph.subject_objects(cr.elixirCost)}

    battles = pd.read_csv(SAMPLE)
    rows = []
    for side in ("player", "opponent"):
        columns = [f"{side}_card_{i}" for i in range(1, 9)]
        for deck in battles[columns].itertuples(index=False, name=None):
            if len(set(deck)) != 8 or not all(card in costs for card in deck):
                raise ValueError(f"Проверьте состав и стоимость карт в {SAMPLE}")
            rows.append((tuple(sorted(deck)), sum(costs[card] for card in deck) / 8))

    df = pd.DataFrame(rows, columns=["cards", "elixir"])
    df["heavy"] = (df.elixir > 3.5).astype(int)
    return df


def count_pairs(decks):
    return Counter((a, "playsWith", b) for deck in decks for a, b in combinations(deck, 2))


def split_triples(triples, all_cards):
    def entities(pairs):
        return {card for a, _, b in pairs for card in (a, b)}

    if entities(triples) != all_cards:
        raise ValueError("В тестовых колодах есть карты, которых нет в обучении")

    rng = np.random.RandomState(SEED)
    ordered = sorted(triples)
    for _ in range(1000):
        fit, valid = train_test_split(ordered, test_size=0.2, random_state=rng)
        if entities(fit) == entities(valid) == all_cards:
            return fit, valid
    raise ValueError("Не удалось сохранить все карты в обеих частях графа")


def plot_loss(losses):
    fig = Figure(figsize=(8, 4), layout="constrained")
    ax = fig.subplots()
    epochs = range(1, len(losses) + 1)
    ax.plot(epochs, losses, color="#1767AD", linewidth=2, marker="o", markersize=3)
    ax.set(title="Обучение DistMult", xlabel="Эпоха", ylabel="Функция потерь (Softplus)")
    ax.set_xticks([1, *range(5, len(losses) + 1, 5)])
    ax.grid(alpha=0.2)
    ax.margins(y=0.15)
    for epoch, offset in [(1, 10), (len(losses), -18)]:
        loss = losses[epoch - 1]
        ax.annotate(f"{loss:.4f}", (epoch, loss), xytext=(0, offset),
                    textcoords="offset points", ha="center", color="#17466F")
    fig.savefig(LOSS_PLOT, dpi=150, bbox_inches="tight")
    print(f"График потерь сохранён в {LOSS_PLOT}")


def train_distmult(fit):
    both_directions = fit + [(b, r, a) for a, r, b in fit]
    factory = TriplesFactory.from_labeled_triples(np.array(both_directions))
    model = DistMult(
        triples_factory=factory, embedding_dim=16, loss="softplus",
        regularizer=None, random_seed=SEED,
    ).to("cpu")
    loop = SLCWATrainingLoop(
        model=model, triples_factory=factory, automatic_memory_optimization=False,
        optimizer="Adam", optimizer_kwargs={"lr": 0.01},
        negative_sampler_kwargs={"filtered": True},
    )
    losses = loop.train(
        triples_factory=factory, num_epochs=50, batch_size=128,
        use_tqdm=False, pin_memory=False,
    )
    print(f"Функция потерь на первой и последней эпохах — {losses[0]:.4f} и {losses[-1]:.4f}")
    plot_loss(losses)

    model.eval()
    vectors = model.entity_representations[0]().detach().numpy()
    relation = model.relation_representations[0]().detach().numpy()[0]
    names = sorted(factory.entity_to_id, key=factory.entity_to_id.get)

    scores = (vectors * relation) @ vectors.T
    prob = pd.DataFrame(1 / (1 + np.exp(-scores)), index=names, columns=names)
    return vectors, prob


def neighbors(triples, names):
    known = {card: {card} for card in names}
    for a, _, b in triples:
        known[a].add(b)
        known[b].add(a)
    return known


def rank_links(triples, known, prob):
    rows = []
    for a, _, b in sorted(triples):
        for head, target in [(a, b), (b, a)]:
            p = prob.at[head, target]
            negatives = prob.loc[head].drop(list(known[head]))
            rank = 1 + (negatives > p).sum() + 0.5 * (negatives == p).sum()
            rows.append((head, target, p, rank, 1 + len(negatives)))
    return pd.DataFrame(rows, columns=["card", "target", "probability", "rank", "candidates"])


def print_metrics(links):
    ranks = links["rank"]
    print(f"Ожидаемый Hits@5 при случайном порядке {np.minimum(5 / links.candidates, 1).mean():.2%}")
    print(f"MR         {ranks.mean():.4f}")
    print(f"MRR        {(1 / ranks).mean():.4f}")
    for n in (1, 5, 10):
        print(f"{'Hits@' + str(n):<11}{(ranks <= n).mean():.4f}")


def cluster_decks(X, y):
    clusters = KMeans(n_clusters=2, n_init=10, random_state=SEED).fit_predict(X)
    print(f"Adjusted Rand Index = {adjusted_rand_score(y, clusters):.3f}")

    points = PCA(n_components=2).fit_transform(X)
    fig = Figure(figsize=(11, 4.5), layout="constrained")
    axes = fig.subplots(1, 2, sharex=True, sharey=True)
    colors = ["#1767AD", "#D25B21"]
    cluster_colors = colors if (clusters == y).mean() >= 0.5 else colors[::-1]
    panels = [
        (y, "Средняя стоимость колоды", ["До 3,5 включительно", "Выше 3,5"], colors),
        (clusters, "Кластеры KMeans", ["Кластер 0", "Кластер 1"], cluster_colors),
    ]
    for ax, (labels, title, legend, palette) in zip(axes, panels):
        for i, color in enumerate(palette):
            x1, x2 = points[labels == i].T
            ax.scatter(x1, x2, s=7, color=color, label=legend[i], alpha=0.32,
                       linewidths=0)
        ax.set_title(title, pad=12)
        ax.set_xlabel("Первая главная компонента")
        ax.grid(alpha=0.2)
        ax.set_axisbelow(True)
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=2, frameon=False, markerscale=3)
    axes[0].set_ylabel("Вторая главная компонента")
    fig.savefig(PLOT, dpi=150, bbox_inches="tight")
    print(f"График сохранён в {PLOT}")


def classify_decks(one_hot, X, y, is_train):
    is_test = ~is_train

    def accuracy(features):
        classifier = LogisticRegression(max_iter=1000)
        classifier.fit(features[is_train], y[is_train])
        return classifier.score(features[is_test], y[is_test])

    results = {
        "Частый класс": np.bincount(y[is_test]).max() / is_test.sum(),
        "One-hot": accuracy(one_hot),
        "DistMult": accuracy(X),
    }
    print("\nТочность классификации")
    for name, score in results.items():
        print(f"{name:<14} {score:.2%}")
    for name in ["Частый класс", "One-hot"]:
        diff = 100 * (results["DistMult"] - results[name])
        print(f"Разница DistMult с моделью «{name}» {diff:+.2f} п. п.")


def main():
    df = load_decks()
    groups = sorted(set(df.cards))
    train_groups, _ = train_test_split(groups, test_size=0.2, random_state=SEED)
    is_train = df.cards.isin(train_groups).to_numpy()
    is_test = ~is_train
    print(f"Рейтинговых боёв {len(df) // 2}")
    print(f"Колод {len(df)}, уникальных составов {len(groups)}")
    print(f"Лёгких {(df.heavy == 0).sum()}, тяжёлых {df.heavy.sum()}")
    print(f"Обучение — {is_train.sum()} колод, тест — {is_test.sum()}")

    frequencies = count_pairs(df.cards[is_train])
    train_triples = set(frequencies)
    test_triples = set(count_pairs(df.cards[is_test]))
    new_triples = test_triples - train_triples
    print("Три самые частые пары в обучающих колодах", frequencies.most_common(3))
    print(f"Связей в обучающих колодах {len(train_triples)}, новых в тесте {len(new_triples)}")

    all_cards = {card for deck in df.cards for card in deck}
    possible = len(all_cards) * (len(all_cards) - 1) // 2
    print(f"Плотность графа обучающих колод {len(train_triples) / possible:.2%}")
    fit, valid = split_triples(train_triples, all_cards)
    print(f"Обучение — {len(fit)} пар, проверка — {len(valid)} пар")
    print(f"Карт в каждой части — {len(all_cards)}")
    vectors, prob = train_distmult(fit)
    print("Размер матрицы векторов карт", vectors.shape)

    train_neighbors = neighbors(train_triples, prob.index)
    validation = rank_links(valid, train_neighbors, prob)
    print("\nВнутренняя проверка")
    print_metrics(validation)

    one_hot = MultiLabelBinarizer(classes=prob.index).fit_transform(df.cards)
    X = one_hot @ vectors / 8
    y = df.heavy.to_numpy()
    cluster_decks(X, y)

    classify_decks(one_hot, X, y, is_train)

    all_neighbors = neighbors(train_triples | new_triples, prob.index)
    test_links = rank_links(new_triples, all_neighbors, prob)
    print(f"\nНовых пар {len(new_triples)}, проверенных направлений {len(test_links)}")
    print_metrics(test_links)

    card = "Archer Queen"
    top = prob.loc[card].drop(list(train_neighbors[card])).nlargest(5)
    example = top.rename("Оценка").to_frame()
    example["Есть в тесте"] = top.index.isin(test_links.loc[test_links.card == card, "target"])
    print(f"\nПять кандидатов для {card}")
    print(example.round(4).to_string())


if __name__ == "__main__":
    main()
