"""Операции с подграфом FashionStylist. Порядок эксперимента задан в Практикум.ipynb."""

from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import dataclass

import numpy as np
from rdflib import URIRef
from sklearn.model_selection import train_test_split

from wardrobe import DATA, FP, WG

SEED = 42
FS = str(DATA) + "fashionstylist/"
RELATIONS = (WG.containsItem, WG.hasCategory, WG.hasAttribute)
CASE = URIRef(FS + "Female/outfit/b157")
COAT = URIRef(FS + "Female/item/p855")


def short(node):
    """Сокращённая подпись для вывода. В тройках остаются полные IRI."""
    return (str(node).removeprefix(FS).replace(str(WG), "wg:")
            .replace(str(FP), "fp:").replace("https://example.org/wardrobe/vocab/local/", "local:")
            .removeprefix(str(DATA)))


@dataclass
class Catalog:
    looks: dict           # комплект -> список карточек
    category: dict        # карточка -> категория Fashionpedia
    color: dict           # карточка -> атрибут цвета, если он указан
    group: dict           # исходная группа FashionStylist для проверки кластеризации
    roles: dict           # (комплект, вещь) -> множество ролей в этой позиции
    excluded: tuple

    def vertices_for(self, relation):
        """Допустимые субъекты и объекты каждого свойства."""
        clothes = sorted(self.category)
        if relation == WG.containsItem:
            return sorted(self.looks), clothes
        if relation == WG.hasCategory:
            return clothes, sorted(set(self.category.values()))
        if relation == WG.hasAttribute:
            return clothes, sorted(set(self.color.values()))
        raise ValueError(relation)


def catalog(rows):
    """Одна вещь может занимать две роли. Состав и свойства считаются без повторов."""
    category, color, group = {}, {}, {}
    looks, roles = defaultdict(set), defaultdict(set)
    for outfit, item, cat, attr, raw_group, role in rows:
        assert all(isinstance(v, URIRef) for v in (outfit, item, cat, raw_group, role))
        looks[outfit].add(item)
        roles[outfit, item].add(role)
        if category.setdefault(item, cat) != cat or group.setdefault(item, raw_group) != raw_group:
            raise ValueError(f"Неоднозначная категория у {item}")
        if attr is not None:
            if not isinstance(attr, URIRef) or color.setdefault(item, attr) != attr:
                raise ValueError(f"Ожидался один цвет у {item}")

    # У категории с единственным ребром невозможно оставить ребро в обеих частях п. 4.1.
    count = Counter(category.values())
    excluded = tuple(sorted(i for i, c in category.items() if count[c] == 1))
    for i in excluded:
        category.pop(i)
        group.pop(i)
        color.pop(i, None)
    looks = {o: sorted(s.difference(excluded)) for o, s in sorted(looks.items())}
    roles = {key: value for key, value in roles.items() if key[1] in category}
    assert min(map(len, looks.values())) >= 2
    return Catalog(looks, category, color, group, roles, excluded)


def questions(data):
    """Одна цель на комплект. У кандидата без связи с комплектом остаются цвет и категория."""
    used = Counter(i for items in data.looks.values() for i in items)
    rng = np.random.default_rng(SEED)
    target = {}
    for o, items in data.looks.items():
        possible = [i for i in items if used[i] == 1 and i in data.color
                    and len(data.roles[o, i]) == 1]
        if len(items) >= 3 and possible:
            target[o] = possible[int(rng.integers(len(possible)))]

    # Пример из прежнего запроса № 1 оставляем для показа независимо от его будущего ранга.
    assert COAT in data.looks[CASE] and COAT in data.color and used[COAT] == 1
    assert len(data.roles[CASE, COAT]) == 1
    target[CASE] = COAT
    return target


def split_questions(target):
    """80/20 со стратификацией по разделам Female, Male и Child."""
    def section(o):
        return short(o).split("/")[0]

    ids = sorted(target)
    train, test = train_test_split(ids, test_size=0.2, random_state=SEED,
                                   stratify=[section(o) for o in ids])
    if CASE not in test:
        other = min(o for o in test if section(o) == section(CASE))
        test[test.index(other)] = CASE
        train[train.index(CASE)] = other
    assert not set(train) & set(test) and set(train) | set(test) == set(target)
    return sorted(train), sorted(test)


def vertices(triples):
    return {v for h, r, t in triples for v in (h, t)}


def split_edges(train):
    """Внутри обучения каждую вершину надо увидеть с обеих сторон разбиения."""
    by_outfit, attributes = defaultdict(list), defaultdict(list)
    for edge in sorted(train):
        h, r, t = edge
        if r == WG.containsItem:
            by_outfit[h].append(edge)
        else:
            attributes[h].append(edge)
    nodes = vertices(train)
    rng = np.random.default_rng(SEED)

    def pick(options):
        return options[int(rng.integers(len(options)))]

    for _ in range(200):
        # По одной связи каждого комплекта. Для остальных вещей отложим по одному свойству.
        valid = {pick(edges) for edges in by_outfit.values()}
        covered = {t for h, r, t in valid}
        valid.update(pick(edges) for i, edges in attributes.items() if i not in covered)
        fit = train - valid
        if vertices(fit) == nodes == vertices(valid):
            return fit, valid
    raise ValueError("Не удалось покрыть все узлы. Проверьте степени и состав подграфа.")


def context_features(data, target, outfits):
    """Сумма единичных векторов категорий и известных цветов оставшихся вещей."""
    vocab = sorted(set(data.category.values()) | set(data.color.values()))
    pos = {v: j for j, v in enumerate(vocab)}
    x = np.zeros((len(outfits), len(vocab)))
    labels = []
    for row, o in enumerate(outfits):
        hidden = target[o]
        for i in data.looks[o]:
            if i != hidden:
                x[row, pos[data.category[i]]] += 1
                if i in data.color:
                    x[row, pos[data.color[i]]] += 1
        role, = data.roles[o, hidden]
        labels.append(short(role))
    return x, vocab, np.array(labels)


@dataclass
class ComplEx:
    index: dict
    entities: np.ndarray
    relations: np.ndarray
    loss: list

    def vectors(self, nodes):
        z = self.entities[[self.index[n] for n in nodes]]
        return np.column_stack((z.real, z.imag)).astype(np.float64)

    def scores(self, heads, relation, tails):
        """Строки — субъекты, столбцы — объекты. Возвращаем Re Σ h r conj(t)."""
        # При ранжировании близкие оценки могут слиться после округления float32.
        h = self.entities[[self.index[n] for n in heads]].astype(np.complex128)
        t = self.entities[[self.index[n] for n in tails]].astype(np.complex128)
        r = self.relations[RELATIONS.index(relation)].astype(np.complex128)
        return np.einsum("ik,jk->ij", h * r, t.conj()).real

    def save(self, path):
        from wardrobe import atomic_output
        with atomic_output(path) as f, f.open("wb") as out:
            np.savez_compressed(out, nodes=np.array(list(map(str, self.index))),
                                properties=np.array(list(map(str, RELATIONS))),
                                entities=self.entities, relations=self.relations,
                                loss=np.asarray(self.loss))


def negative_sampler(positive, n_nodes, k, rng):
    """Типизированная замена ровно одного конца тройки. Видит только текущую обучающую часть."""
    pools = []
    for r in range(len(RELATIONS)):
        rows = positive[positive[:, 1] == r]
        pools.append((np.unique(rows[:, 0]), np.unique(rows[:, 2])))

    def key(rows):
        return (rows[:, 0] * len(RELATIONS) + rows[:, 1]) * n_nodes + rows[:, 2]

    # Целочисленные ключи позволяют быстро исключить известные положительные тройки.
    known = np.sort(key(positive))

    def sample():
        original = positive.repeat(k, axis=0)
        corrupt = original.copy()
        retry = np.arange(len(corrupt))
        for _ in range(100):
            # Повторная попытка всегда начинается с исходной тройки.
            corrupt[retry] = original[retry]
            side = 2 * rng.integers(2, size=len(retry))
            for r, (heads, tails) in enumerate(pools):
                for col, pool in [(0, heads), (2, tails)]:
                    rows = retry[(original[retry, 1] == r) & (side == col)]
                    corrupt[rows, col] = rng.choice(pool, size=len(rows))
            q = key(corrupt[retry])
            idx = np.minimum(np.searchsorted(known, q), len(known) - 1)
            retry = retry[known[idx] == q]
            if not len(retry):
                return corrupt.reshape(len(positive), k, 3)
        raise ValueError("Для части фактов не удалось выбрать неизвестную замену.")

    return sample


def train_complex(triples, dim=16, epochs=50, k=6, seed=SEED):
    """Один вектор на IRI сущности и один на каждый из трёх предикатов."""
    import torch
    from torch.nn.functional import softplus

    torch.manual_seed(seed)
    torch.set_num_threads(2)
    index = {v: i for i, v in enumerate(sorted(vertices(triples)))}
    rows = np.array(sorted((index[h], RELATIONS.index(r), index[t])
                           for h, r, t in triples), dtype=np.int64)
    sample = negative_sampler(rows, len(index), k, np.random.default_rng(seed))

    def parameters(n):
        x = torch.randn(n, dim, dtype=torch.complex64, device="cpu")
        return torch.nn.Parameter(0.1 * x)

    E, R = parameters(len(index)), parameters(len(RELATIONS))
    optimizer = torch.optim.Adam([E, R], lr=0.03)
    history = []
    for _ in range(epochs):
        batch = torch.from_numpy(np.concatenate([rows[:, None, :], sample()], axis=1))
        losses = []
        for idx in torch.randperm(len(rows)).split(1024):
            ih, ir, it = batch[idx].unbind(-1)
            h, r, t = E[ih], R[ir], E[it]
            score = (h * r * t.conj()).sum(-1).real
            # Первое место в строке занимает факт, остальные — его случайные замены.
            loss = softplus(-score[:, 0]).mean() + softplus(score[:, 1:]).mean()
            penalty = sum(x.abs().pow(3).mean() for x in (h, r, t))
            optimizer.zero_grad()
            (loss + 0.001 * penalty).backward()
            optimizer.step()
            losses.append(loss.item() * len(idx))
        history.append(sum(losses) / len(rows))
    assert np.isfinite(history).all()
    return ComplEx(index, E.detach().numpy(), R.detach().numpy(), history)


def ranks_against(scores, truth):
    """Одна строка на вопрос. Конкуренты без исходного ответа, пропуски отмечены -inf."""
    better = (scores > truth[:, None]).sum(axis=1)
    tied = (scores == truth[:, None]).sum(axis=1)
    return 1 + better + tied / 2


def filtered_ranks(model, data, valid, train):
    """Проверяем обе стороны факта. Все другие ответы из train = fit ∪ valid исключены."""
    result = {}
    for r in RELATIONS:
        heads, tails = data.vertices_for(r)
        h_id = {v: j for j, v in enumerate(heads)}
        t_id = {v: j for j, v in enumerate(tails)}

        def indices(edges):
            return np.array([(h_id[h], t_id[t]) for h, rel, t in sorted(edges) if rel == r]).T

        scores = model.scores(heads, r, tails)
        i, j = indices(valid)
        truth = scores[i, j].copy()
        h, t = indices(train)
        scores[h, t] = -np.inf
        assert np.isneginf(scores[i, j]).all()
        for side, alternatives in (("объект", scores[i]), ("субъект", scores.T[j])):
            ranks = ranks_against(alternatives, truth)
            sizes = 1 + np.isfinite(alternatives).sum(axis=1)
            assert ((ranks >= 1) & (ranks <= sizes)).all()
            result[short(r), side] = (ranks, sizes)
    return result


def metrics(ranks):
    return np.array([np.mean(ranks), np.mean(1 / ranks),
                     *[np.mean(ranks <= k) for k in (1, 3, 10)]])


def print_ranks(results):
    """Среднее по всем вопросам, без усреднения средних по разным предикатам."""
    print(f"{'Свойство':17} {'Ищем':8} {'N':>5} {'Канд.':>6} {'MR':>8} {'MRR':>7}"
          f" {'H@1':>7} {'H@3':>7} {'H@10':>7}")

    def row(name, side, ranks, sizes):
        mr, mrr, h1, h3, h10 = metrics(ranks)
        size = str(int(np.median(sizes))) if sizes is not None else "—"
        print(f"{name:17} {side:8} {len(ranks):5} {size:>6} {mr:8.1f} {mrr:7.4f}"
              f" {h1:7.1%} {h3:7.1%} {h10:7.1%}")

    for (name, side), (ranks, sizes) in results.items():
        row(name, side, ranks, sizes)
    row("Все вопросы", "", np.concatenate([r for r, s in results.values()]), None)


def role_gaps(data, target, outfits, required):
    """Описательный разбор после прогноза. Роли не входят в признаки классификатора."""
    gaps = []
    for o in outfits:
        visible = set().union(*(data.roles[o, i] for i in data.looks[o] if i != target[o]))
        gaps.append(set(required) - visible)
    return gaps


@contextmanager
def numeric_context():
    """Один поток BLAS. Accelerate на macOS иногда поднимает флаги IEEE при matmul.
    Отдельно проверяем конечность проекций и коэффициентов моделей в ноутбуке.
    """
    from threadpoolctl import threadpool_limits

    flags = np.errstate(over="ignore", invalid="ignore", divide="ignore")
    with threadpool_limits(1, user_api="blas"), flags:
        yield


def plot_clusters(xy, groups, clusters):
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from scipy.optimize import linear_sum_assignment

    titles = {
        "shoes": "Обувь", "bottom": "Низ", "bag": "Сумки", "outerwear": "Верхняя одежда",
        "inner_top": "Базовый верх", "mid_layer_top": "Средний слой",
        "accessory": "Аксессуары", "onepiece": "Цельная одежда",
    }
    palette = ["#1f68a8", "#c76920", "#219475", "#975a9c",
               "#c04550", "#4e9db8", "#6962bc", "#96801c"]
    # Совпадения используются только для назначения цветов после кластеризации.
    matrix = np.array([np.bincount(clusters[groups == g], minlength=len(titles)) for g in titles])
    _, assigned = linear_sum_assignment(-matrix)
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 5.6), sharex=True, sharey=True, dpi=132)
    fig.subplots_adjust(left=.065, right=.985, top=.89, bottom=.27, wspace=.08)
    for side, ax in enumerate(axes):
        ax.set_title(["Группы FashionStylist", "Кластеры KMeans"][side], fontsize=13, pad=11)
        legend = []
        for (key, name), color, k in zip(titles.items(), palette, assigned):
            mask = (groups == key) if not side else (clusters == k)
            ax.scatter(*xy[mask].T, s=8, c=color, linewidths=0, alpha=.56)
            title = name if not side else f"Кластер {k + 1}"
            legend.append(Line2D([], [], ls="", marker="o", ms=6, color=color, label=title))
        ax.legend(handles=legend, ncol=2, loc="upper center", bbox_to_anchor=(.5, -.15),
                  frameon=False, fontsize=9, handletextpad=.25, columnspacing=1.6)
        ax.spines[["top", "right"]].set_visible(False)
        ax.spines[["left", "bottom"]].set_color("#b4bcc4")
        ax.tick_params(labelsize=8, colors="#46515f", length=2)
        ax.set_xlabel("Первая главная компонента", fontsize=9)
    axes[0].set_ylabel("Вторая главная компонента", fontsize=9)
    plt.show()
    plt.close(fig)
