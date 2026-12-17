# -*- coding: utf-8 -*-
"""Таблицы для ноутбука: параметры, метрики и результаты задач с пояснениями."""
import logging
import random
import sys
import warnings
from importlib.metadata import version

import numpy as np
import pandas as pd
from sklearn.metrics import adjusted_rand_score

from . import data, model, plots, tasks

PARAMS_HELP = {
    "embedding_dim": "длина вектора узла (у ComplEx числа комплексные: 50 комплексных = 100 обычных)",
    "training_loop": "с чем сравниваем верный триплет: slcwa — со случайными испорченными, lcwa — сразу со всеми узлами",
    "loss": "функция потерь: как измеряем ошибку модели",
    "num_negs_per_pos": "сколько испорченных триплетов на один верный",
    "num_epochs": "сколько раз модель прошла по всем обучающим триплетам",
    "batch_size": "сколько триплетов обрабатывается за один шаг",
    "lr": "скорость обучения: насколько сильно сдвигаются векторы за шаг",
    "regularizer": "штраф за слишком большие векторы, мешает запоминать",
    "seed": "фиксированная случайность, чтобы результат повторялся",
}
METRICS_HELP = {
    "MR": "среднее место верного ответа (меньше — лучше)",
    "MRR": "среднее от 1/место (больше — лучше, максимум 1)",
    "Hits@1": "доля случаев, когда верный ответ на первом месте",
    "Hits@3": "доля случаев, когда верный ответ в первой тройке",
    "Hits@10": "доля случаев, когда верный ответ в первой десятке",
}


def setup():
    """Настройка вывода и версии библиотек."""
    warnings.filterwarnings("ignore")
    logging.disable(logging.WARNING)
    pd.set_option("display.max_colwidth", None)
    print("Python", sys.version.split()[0], "| считаем на CPU")
    print(" | ".join(f"{lib} {version(lib)}" for lib in ("pykeen", "torch", "rdflib", "scikit-learn", "xgboost")))


def random_metrics(n):
    """Чего ждать от случайного угадывания среди n кандидатов."""
    return {"MR": (n + 1) / 2, "MRR": sum(1 / k for k in range(1, n + 1)) / n,
            "Hits@1": 1 / n, "Hits@3": 3 / n, "Hits@10": 10 / n}


def battles_table(battles, g, k=5):
    """Первые k сражений: глава, участники сторон (не больше трёх имён) и победившая сторона."""
    def people(side):
        names = [data.label(g, c) for c in side]
        return ", ".join(names[:3]) + (f" и ещё {len(names) - 3}" if len(names) > 3 else "")
    return pd.DataFrame([{"сражение": data.label(g, b["battle"]), "глава": b["chapter"],
                          "сторона 1": people(b["side1"]), "сторона 2": people(b["side2"]),
                          "победила сторона": b["winner_side"] or "неизвестно"} for b in battles[:k]])


def triples_of(triples, node, g):
    """Все триплеты, в которых участвует узел."""
    return pd.DataFrame([(data.label(g, s), p, data.label(g, o)) for s, p, o in triples if node in (s, o)],
                        columns=["субъект", "связь", "объект"])


def status_table(clusters, triples):
    """Группы KMeans против статуса «жив» (hasStatus Alive)."""
    alive = {s for s, p, o in triples if p == "hasStatus" and o == "Status_Alive"}
    status = clusters.character.isin(alive).map({True: "жив", False: "нет статуса «жив»"})
    print(f"ARI со стороной (герой / злодей): {adjusted_rand_score(clusters.side, clusters.cluster):.3f}")
    print(f"ARI со статусом «жив»:            {adjusted_rand_score(status, clusters.cluster):.3f}")
    return pd.crosstab(status.rename("статус"), clusters.cluster)


def params_table():
    df = pd.DataFrame(model.PARAMS).astype(object)
    df["что значит"] = df.index.map(PARAMS_HELP)
    return df.fillna("—")


def metrics_table(models, n_entities):
    df = pd.DataFrame({name: m[1] for name, m in models.items()})[["TransE", "ComplEx"]]
    df["случайно"] = pd.Series(random_metrics(n_entities))
    df = df.round(3).astype(object)
    df["что значит"] = df.index.map(METRICS_HELP)
    return df


def memorization(models, train, valid, triples):
    """MRR на 500 случайных обучающих триплетах и на valid + места верных ответов на valid."""
    sample, known = random.Random(0).sample(train, 500), set(triples)
    ranks = {name: tasks.filtered_ranks(m[0], valid, known) for name, m in models.items()}
    rows = [(name, (1 / tasks.filtered_ranks(m[0], sample, known)).mean(), (1 / ranks[name]).mean())
            for name, m in models.items()]
    return rows, ranks


def self_candidate(kg, valid, ranks):
    """Как часто выше верного ответа стоит сам узел из вопроса («Деку — родственник — Деку»)
    и каким был бы Hits@1 без такого кандидата."""
    true = kg.score(valid)[0]
    head = kg.score([(o, p, o) for _, p, o in valid])[0] > true
    tail = kg.score([(s, p, s) for s, p, _ in valid])[0] > true
    above = np.stack([head, tail], 1).ravel()
    return above.mean(), (ranks - above <= 1).mean()


def neighbours(kg, g, names):
    chars = data.characters(g)
    return pd.DataFrame({f"похожи на {data.label(g, n)}":
                         plots.neighbours_table(kg, lambda c: data.label(g, c), n, chars) for n in names})


def accuracy_table(cls):
    return pd.DataFrame({"accuracy": {
        "самый частый класс": cls["accuracy_majority"],
        "векторы TransE": cls["accuracy_embeddings"],
        "one-hot": cls["accuracy_onehot"],
    }}).round(3)


def classification_errors(cls, g):
    df = cls["predictions"]
    df = df[df.true != df.pred].copy()
    df["character"] = df["character"].map(lambda c: data.label(g, c))
    return df.set_axis(["персонаж", "глава дебюта", "на самом деле", "предсказано"], axis=1).reset_index(drop=True)


def best_predictions(lp, g, k=10):
    df = lp.sort_values("rank").head(k).copy()
    for col in ("winner", "defeated"):
        df[col] = df[col].map(lambda c: data.label(g, c))
    df["prob"] = df["prob"].round(3)
    df["rank"] = df["rank"].astype(int)
    return df.set_axis(["победитель", "побеждённый", "вероятность", "место", "кандидатов"], axis=1).reset_index(drop=True)


def link_metrics(lp, triples):
    """Метрики п. 8: по всем парам, отдельно без пар родственников и для случайного угадывания."""
    relatives = {frozenset((s, o)) for s, p, o in triples if p == "hasRelative"}
    family = lp.apply(lambda r: frozenset((r.winner, r.defeated)) in relatives, axis=1)
    rest = lp[~family]
    return pd.DataFrame({f"все пары ({len(lp)})": tasks.rank_metrics(lp["rank"]),
                         f"без родственников ({len(rest)})": tasks.rank_metrics(rest["rank"]),
                         "случайно": random_metrics(int(lp.candidates.mean()))}).round(3)


def who_defeats(kg, g, villain, triples, k=10):
    """Топ кандидатов против злодея и те, чья победа записана в обучающей части графа."""
    top = [(data.label(g, c), p) for c, p in tasks.who_defeats(kg, villain, data.characters(g), k)]
    explicit = {data.label(g, s) for s, p, o in triples if p == "defeated" and o == villain}
    return top, explicit
