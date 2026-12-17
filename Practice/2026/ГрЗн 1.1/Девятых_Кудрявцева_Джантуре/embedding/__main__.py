# -*- coding: utf-8 -*-
"""Этап Embedding целиком: python -m embedding (или embedding.cmd).

Делает то же, что ноутбук embedding.ipynb, но без ноутбука: печатает результаты
и сохраняет их в output/embedding/ (лог, рисунок кластеров, обученную модель).
Ключ --load берёт уже обученную модель из output/embedding/model, не обучая заново.
"""
import argparse
import sys
from pathlib import Path

from . import data, model, report, tasks

OUT = Path(__file__).resolve().parent.parent / "output" / "embedding"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--load", action="store_true", help="не обучать, а загрузить сохранённую модель")
    ap.add_argument("--villain", default="Char_Tomura_Shigaraki")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    log = open(OUT / ("run_log_load.txt" if args.load else "run_log.txt"), "w", encoding="utf-8")

    def say(*parts):
        text = " ".join(str(p) for p in parts)
        print(text)
        log.write(text + "\n")

    # 2-3. Датасет и триплеты
    g = data.load_graph()
    kg_data = data.build_triples(g, data.CUTOFF)
    triples = kg_data["triples"]
    say(f"Граф mha.ttl: {len(g)} триплетов RDF")
    say(f"Критерий разбиения: глава начала арки < {data.CUTOFF} -> обучающая часть")
    say(f"Сражений с известной главой: {len(kg_data['battles'])}, без главы (отброшены): "
        f"{len(kg_data['dropped_battles'])}")
    say(f"Обучающих сражений: {len(kg_data['train_battles'])}, тестовых: {len(kg_data['test_battles'])}")
    info = data.describe(triples)
    say(f"Триплетов для эмбеддингов: {info['triples']}, узлов: {info['entities']}, "
        f"отношений: {len(info['relations'])}")
    for rel, n in info["relations"].items():
        say(f"  {rel:24s} {n}")

    # 4-5. Обучение и оценка
    train, valid = data.split_no_unseen(triples)
    say(f"\ntrain: {len(train)}, valid: {len(valid)} (все узлы valid есть в train)")
    if args.load:
        kg = model.KGModel.load(OUT / "model")
        say("Модель TransE загружена из output/embedding/model")
    else:
        say("Оценка на valid (фильтр — вся обучающая выборка):")
        say(f"  {'модель':8s} " + " ".join(f"{k:>8s}" for k in ("MR", "MRR", "Hits@1", "Hits@3", "Hits@10")))
        for name in ("ComplEx", "TransE"):
            trained, metrics, _ = model.train_and_evaluate(train, valid, name)
            say(f"  {name:8s} " + " ".join(f"{v:8.3f}" for v in metrics.values()))
            if name == "TransE":
                kg = trained
        kg.save(OUT / "model")
        say("Дальше используется TransE (лучше на valid); модель сохранена в output/embedding/model")

    # 6. Кластеризация
    sides = data.occupation_side(g)
    df, ari = tasks.clustering(kg, sides)
    say(f"\nКластеризация: персонажей {len(df)} "
        f"(героев {sum(df.side == 'hero')}, злодеев {sum(df.side == 'villain')}), KMeans k=2")
    say(pd_crosstab(df))
    say(f"Adjusted Rand score: {ari:.3f}")
    names = {c: data.label(g, c) for c in data.FAMOUS if c in set(df.character)}
    tasks.plot_clusters(df, OUT / "clusters.png", names)
    say("Рисунок: output/embedding/clusters.png")

    # 7. Классификация
    res = tasks.classification(kg, sides, data.debut_chapter(g), data.CUTOFF, triples)
    say(f"\nКлассификация (герой / злодей), train — дебют до главы {data.CUTOFF}: "
        f"train {res['train_size']}, test {res['test_size']}, классы теста {res['test_classes']}")
    say(f"  accuracy, векторы TransE + XGBoost     : {res['accuracy_embeddings']:.3f}")
    say(f"  accuracy, самый частый класс           : {res['accuracy_majority']:.3f}")
    say(f"  accuracy, one-hot соседей + XGBoost    : {res['accuracy_onehot']:.3f} "
        f"({res['onehot_features']} признаков)")

    # 8. Предсказание связей
    test_tr, already = data.test_defeated(kg_data)
    say(f"\nИз тестовых сражений исключено {already} пар «X defeated Y», уже бывших в обучении")
    known = set(triples) | set(test_tr)
    chars = sorted(data.name(c) for c in g.subjects(data.RDF.type, data.MHA.Character))
    lp, _, _ = tasks.link_prediction(kg, test_tr, chars, known)
    say(f"\nПредсказание связей «X defeated Y» для тестовых сражений: триплетов {len(lp)} "
        f"из {len(test_tr)} (у остальных персонаж не встречается в обучении)")
    say(report.link_metrics(lp, triples).to_string())

    say(f"\nКто победит {data.label(g, args.villain)}? (топ-5 по модели)")
    for c, p in tasks.who_defeats(kg, args.villain, chars):
        say(f"  {data.label(g, c):30s} {p:.3f}")
    log.close()


def pd_crosstab(df):
    import pandas as pd
    return pd.crosstab(df["side"], df["cluster"]).to_string()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
