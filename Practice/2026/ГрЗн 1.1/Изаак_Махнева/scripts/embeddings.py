"""Обучение, оценка и показ RDF-гипотез для графа UFC."""

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS

from ufc_graph import DATA, ROOT, UFC, WEIGHT_CLASS

GRAPH_PATH = DATA / "ufc-knowledge-graph.ttl"
OUTPUT = ROOT / "data" / "embeddings"
EMB = Namespace("http://ufc-kg.org/embedding#")
ADVANTAGE = EMB["возможноеПреимуществоНад"]
SEED = 42
DIMENSIONS = 32
EPOCHS = 60
MIN_DECISIVE_BOUTS = 5
HYPOTHESES_PER_OPPONENT = 3
RELATIONS = (UFC["победил"], UFC["стойка"], UFC["гражданство"], RDF.type)
REGULAR_DIVISIONS = {UFC[label] for name, label in WEIGHT_CLASS.items()
                     if name not in {"OpenWeight", "CatchWeight"}}


def project(graph):
    """Тройки для модели и данные, которые используются только после обучения."""
    fighters = sorted(graph.subjects(RDF.type, UFC["Боец"]))
    fighter_index = {node: i for i, node in enumerate(fighters)}
    wins = {(fighter_index[a], fighter_index[b])
            for a, b in graph.subject_objects(RELATIONS[0])}
    if not wins:
        raise ValueError("В графе нет рёбер «победил». Выполните console/build_graph.py.")
    attributes = [(fighter_index[a], relation, b)
                  for relation, prop in enumerate(RELATIONS[1:-1], start=1)
                  for a, b in graph.subject_objects(prop) if a in fighter_index]
    objects = fighters + sorted({value for _, _, value in attributes})
    types = {UFC[cls] for cls in ("Боец", "Стойка", "Страна")}
    entities = objects + sorted(types | {OWL.NamedIndividual})
    entity_index = {node: i for i, node in enumerate(entities)}
    profile = {(a, relation, entity_index[b]) for a, relation, b in attributes}
    type_relation = RELATIONS.index(RDF.type)
    type_pairs = []
    for index, node in enumerate(objects):
        concrete = set(graph.objects(node, RDF.type)) & types
        if len(concrete) != 1 or (node, RDF.type, OWL.NamedIndividual) not in graph:
            raise ValueError(f"В проекции у {node} должны быть предметный класс и тип owl:NamedIndividual.")
        type_pairs.append(((index, type_relation, entity_index[concrete.pop()]),
                           (index, type_relation, entity_index[OWL.NamedIndividual])))

    opponents = defaultdict(set)
    division_counts = defaultdict(Counter)
    decisive_bouts = Counter()
    for bout, division in graph.subject_objects(UFC["весоваяКатегория"]):
        participants = sorted(fighter_index[node] for node in graph.objects(bout, UFC["участник"]))
        if len(participants) != 2:
            raise ValueError(f"В графе у боя {bout} должно быть два участника.")
        a, b = participants
        opponents[a].add(b)
        opponents[b].add(a)
        for fighter in participants:
            division_counts[fighter][division] += 1
            if (bout, UFC["исход"], UFC["Победа"]) in graph:
                decisive_bouts[fighter] += 1
    # Основная категория — наиболее частая. При равенстве берём первую по IRI.
    divisions = {fighter: min(counts, key=lambda division: (division not in REGULAR_DIVISIONS,
                                                           -counts[division], division))
                 for fighter, counts in division_counts.items()}
    eligible = sorted(fighter for fighter, division in divisions.items()
                      if division in REGULAR_DIVISIONS and decisive_bouts[fighter] >= MIN_DECISIVE_BOUTS)
    return entities, fighters, wins, profile, type_pairs, opponents, divisions, eligible


def preferred_label(graph, entity):
    variants = sorted(graph.objects(entity, RDFS.label), key=lambda label: (label.language != "ru", str(label)))
    return str(variants[0]) if variants else str(entity)


def write_tsv(path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(columns)
        writer.writerows(rows)


def export_hypotheses(graph, vectors, coefficients, fighters, opponents, divisions, eligible, path):
    from embedding_experiments import advantage_scores

    hypotheses = Graph()
    hypotheses.bind("emb", EMB)
    hypotheses.bind("ufc", UFC)
    hypotheses.add((ADVANTAGE, RDF.type, OWL.ObjectProperty))
    hypotheses.add((ADVANTAGE, RDFS.domain, UFC["Боец"]))
    hypotheses.add((ADVANTAGE, RDFS.range, UFC["Боец"]))
    hypotheses.add((ADVANTAGE, RDFS.label, Literal("возможное преимущество над соперником", lang="ru")))
    hypotheses.add((ADVANTAGE, RDFS.comment,
                    Literal("Гипотеза классификатора на эмбеддингах для пары без очных боёв в UFC.", lang="ru")))
    run = EMB["ComplEx_LogisticRegression_UFC"]
    hypotheses.add((run, RDFS.label, Literal("ComplEx + логистическая регрессия", lang="ru")))
    hypotheses.add((run, EMB["seed"], Literal(SEED)))
    hypotheses.add((run, EMB["размерность"], Literal(DIMENSIONS)))
    for node in fighters:
        hypotheses.add((node, RDF.type, UFC["Боец"]))
        for label in graph.objects(node, RDFS.label):
            hypotheses.add((node, RDFS.label, label))

    by_division = defaultdict(list)
    for index in eligible:
        by_division[divisions[index]].append(index)
    count = 0
    for division, indices in sorted(by_division.items()):
        hypotheses.add((division, RDFS.label, Literal(preferred_label(graph, division), lang="ru")))
        scores = advantage_scores(vectors[indices], coefficients)
        for column, opponent in enumerate(indices):
            candidates = [(float(scores[row, column]), fighter) for row, fighter in enumerate(indices)
                          if scores[row, column] > 0 and fighter != opponent and fighter not in opponents[opponent]]
            for score, fighter in sorted(candidates, key=lambda item: (-item[0], item[1]))[:HYPOTHESES_PER_OPPONENT]:
                head, tail = fighters[fighter], fighters[opponent]
                claim = EMB[f"hypothesis/{fighter}/{opponent}"]
                hypotheses.add((head, ADVANTAGE, tail))
                hypotheses.add((claim, RDF.type, RDF.Statement))
                hypotheses.add((claim, RDF.subject, head))
                hypotheses.add((claim, RDF.predicate, ADVANTAGE))
                hypotheses.add((claim, RDF.object, tail))
                hypotheses.add((claim, EMB["модель"], run))
                hypotheses.add((claim, EMB["баллПреимущества"], Literal(score)))
                hypotheses.add((claim, UFC["весоваяКатегория"], division))
                count += 1
    hypotheses.serialize(path, format="turtle")
    return count


def train(output):
    import numpy as np

    from embedding_experiments import (classify_pairs, plot_clusters, rank_summary, rank_triples,
                                       split_pairs, split_training_triples)
    from embedding_model import fit, score_matrix

    print("Читаем RDF и формируем пары бойцов…", flush=True)
    source = GRAPH_PATH.read_bytes()
    graph = Graph().parse(data=source, format="turtle")
    entities, fighters, wins, profile, type_pairs, opponents, divisions, eligible = project(graph)
    train_wins, calibration, test = split_pairs(wins, SEED)
    validation_wins = {edge for edge in wins if tuple(sorted(edge)) in calibration}
    test_wins = {edge for edge in wins if tuple(sorted(edge)) in test}
    train_pairs = {tuple(sorted(edge)) for edge in train_wins}
    train_triples, validation_triples = split_training_triples(
        train_wins, validation_wins, profile, type_pairs, SEED, win_relation=0)
    outer_training = train_triples | validation_triples
    outer_test = {(a, 0, b) for a, b in test_wins}
    splits = {"train": train_triples, "validation": validation_triples, "test": outer_test}
    coverage = {label: len({node for a, _, b in triples for node in (a, b)})
                for label, triples in splits.items()}
    if train_triples & validation_triples or outer_training & outer_test:
        raise ValueError("Разбиение троек содержит пересечения.")
    if coverage["train"] != len(entities) or coverage["validation"] != len(entities):
        raise ValueError("Обучение и внутренняя проверка должны покрывать все узлы проекции.")

    fighters_pool = set(range(len(fighters)))
    if fighters_pool - divisions.keys():
        raise ValueError("Для кластеризации каждому бойцу нужна категория из истории боёв.")

    print(f"ComplEx: {len(train_pairs)} пар на обучении, {len(test)} пар на тесте…", flush=True)
    triples = np.array(sorted(train_triples), dtype=np.int64)
    vectors, relations = fit(triples, len(entities), len(RELATIONS), DIMENSIONS, EPOCHS, SEED,
                             win_relation=0)
    if not np.isfinite(vectors).all() or not np.isfinite(relations).all():
        raise ValueError("Обучение вернуло неконечные значения.")
    scores = score_matrix(vectors[:len(fighters)], vectors[:len(fighters)], relations[0])
    classification, coefficients = classify_pairs(vectors[:len(fighters)], scores, wins,
                                                   train_wins, calibration, test)
    print("Оцениваем внутреннюю выборку и внешние тестовые победы…", flush=True)
    validation_ranks = rank_triples(vectors, relations, validation_triples, outer_training, train_triples,
                                    win_relation=0, fighters=fighters_pool)
    test_ranks = rank_triples(vectors, relations, outer_test, outer_training | outer_test, train_triples,
                              win_relation=0, fighters=fighters_pool)
    example = min((row for row in test_ranks if row[3] == "tail"), key=lambda row: row[-2])
    relation_names = ["rdf:type" if prop == RDF.type else str(prop).rsplit("#", 1)[-1] for prop in RELATIONS]
    report = {
        "seed": SEED,
        "complex_dimensions": DIMENSIONS,
        "epochs": EPOCHS,
        "source_sha256": sha256(source).hexdigest(),
        "rdf_triples": len(graph),
        "fighters": len(fighters),
        "entities": len(entities),
        "projection": dict(Counter(relation_names[r] for _, r, _ in outer_training | outer_test)),
        "split_pairs": {"train": len(train_pairs), "calibration": len(calibration), "test": len(test)},
        "split_triples": {label: len(triples) for label, triples in splits.items()},
        "split_entities": coverage,
        "validation": {
            "overall": rank_summary(validation_ranks),
            "by_relation": {
                name: rank_summary([row for row in validation_ranks if row[1] == pos])
                for pos, name in enumerate(relation_names) if any(row[1] == pos for row in validation_ranks)
            },
        },
        "ranking_candidates": len(fighters_pool),
        "link_prediction": rank_summary(test_ranks),
        "test_example": {"winner": preferred_label(graph, entities[example[0]]),
                         "hidden_loser": preferred_label(graph, entities[example[2]]),
                         "rank": example[-2], "candidate_count": example[4]},
        "classification": classification,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp)
        category_labels = {d: preferred_label(graph, d) for d in set(divisions.values())}
        report["clustering"] = plot_clusters(vectors, list(range(len(fighters))), divisions,
                                             category_labels, stage / "clusters.png", SEED)
        write_tsv(stage / "triples.tsv", ("split", "head", "relation", "tail"),
                  ((label, entities[h], RELATIONS[r], entities[t])
                   for label, triples in splits.items() for h, r, t in sorted(triples)))
        write_tsv(stage / "ranks.tsv", ("split", "head", "relation", "tail", "masked", "candidates",
                                        "sigmoid_score", "rank", "frequency_rank"),
                  ((label, entities[h], RELATIONS[r], entities[t], *values)
                   for label, rows in (("validation", validation_ranks), ("test", test_ranks))
                   for h, r, t, *values in rows))
        print("Сохраняем RDF-гипотезы классификатора на эмбеддингах…", flush=True)
        np.savez_compressed(stage / "model.npz", entity_iris=np.array(entities, dtype=str),
                            relation_iris=np.array(RELATIONS, dtype=str),
                            entities=vectors, relations=relations, classifier_coefficients=coefficients)
        count = export_hypotheses(graph, vectors, coefficients, fighters,
                                  opponents, divisions, eligible, stage / "hypotheses.ttl")
        report["hypotheses"] = {"model": "ComplEx + logistic regression", "count": count,
                                "minimum_decisive_bouts": MIN_DECISIVE_BOUTS,
                                "maximum_per_opponent": HYPOTHESES_PER_OPPONENT,
                                "eligible_fighters": len(eligible)}
        (stage / "metrics.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        output.mkdir(exist_ok=True)
        for name in ("model.npz", "clusters.png", "hypotheses.ttl", "triples.tsv", "ranks.tsv", "metrics.json"):
            (stage / name).replace(output / name)
    print(f"Готово. RDF-гипотез: {count}. Результаты в {output}")


def predict(output, fighter, limit):
    graph = Graph().parse(output / "hypotheses.ttl", format="turtle")
    name = fighter.strip().casefold()
    matches = {node for node, label in graph.subject_objects(RDFS.label)
               if str(label).strip().casefold() == name and (node, RDF.type, UFC["Боец"]) in graph}
    if len(matches) > 1:
        variants = ", ".join(sorted(str(node) for node in matches))
        raise ValueError(f"Есть тёзки. Укажите IRI бойца из списка: {variants}")
    if not matches and fighter.strip().startswith(str(UFC)):
        node = URIRef(fighter.strip())
        if (node, RDF.type, UFC["Боец"]) in graph:
            matches = {node}
    if not matches:
        raise ValueError(f"Не найден боец «{fighter}». Укажите полное имя из графа.")
    opponent = matches.pop()
    rows = graph.query(
        """
        SELECT ?fighter ?score ?division WHERE {
          ?claim rdf:predicate emb:возможноеПреимуществоНад ;
                 rdf:subject ?fighter ; rdf:object ?opponent ;
                 emb:баллПреимущества ?score ; ufc:весоваяКатегория ?division .
        }
        ORDER BY DESC(?score) ?fighter
        """,
        initNs={"emb": EMB, "ufc": UFC, "rdf": RDF},
        initBindings={"opponent": opponent},
    )
    print(f"Гипотезы классификатора на эмбеддингах. Соперник — {preferred_label(graph, opponent)}.")
    printed = 0
    for row in rows:
        printed += 1
        print(f"{printed}. {preferred_label(graph, row.fighter)} · "
              f"{preferred_label(graph, row.division)} · балл {row.score.toPython():+.3f}")
        if printed >= limit:
            break
    if not printed:
        print("Для этого бойца сохранённых гипотез нет.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT, help="Каталог модели и отчётов")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("train", help="Обучить ComplEx и пересобрать отчёты")
    commands.add_parser("metrics", help="Показать сохранённые метрики")
    prediction = commands.add_parser("predict", help="Прочитать RDF-гипотезы против выбранного бойца")
    prediction.add_argument("fighter", help="Полное имя или IRI из графа")
    prediction.add_argument("--limit", type=int, default=3)
    args = parser.parse_args()
    try:
        if args.command == "train":
            train(args.output)
        elif args.command == "metrics":
            print((args.output / "metrics.json").read_text(encoding="utf-8"), end="")
        else:
            if args.limit < 1:
                prediction.error("--limit должен быть положительным")
            predict(args.output, args.fighter, args.limit)
    except (ValueError, FileNotFoundError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
