# -*- coding: utf-8 -*-
"""Пункты 4-5 практикума: обучение моделей TransE и ComplEx (PyKEEN), оценка MR, MRR, Hits@N.

В ноутбуке-образце использован AmpliGraph; он требует TensorFlow 2.9 и Python <= 3.10,
поэтому здесь библиотека PyKEEN (PyTorch, работает на CPU) с теми же моделями.
"""
import json
from pathlib import Path

import numpy as np
import torch
from pykeen.pipeline import pipeline
from pykeen.triples import TriplesFactory

# Две модели. ComplEx — как в ноутбуке-образце; на нашем разреженном графе (~3 900 триплетов
# на ~1 150 узлов) она запоминает обучающие триплеты, но плохо обобщает. TransE обобщает
# заметно лучше, поэтому дальше (кластеризация, классификация, связи) используется она.
# Параметры ComplEx подобраны перебором (таблица вариантов — в ноутбуке, п. 4).
PARAMS = {
    "TransE": {"embedding_dim": 100, "training_loop": "slcwa", "loss": "marginranking",
               "num_negs_per_pos": 20, "num_epochs": 300, "batch_size": 256, "lr": 1e-2,
               "regularizer": None, "seed": 0},
    "ComplEx": {"embedding_dim": 50, "training_loop": "lcwa", "loss": "crossentropy",
                "num_negs_per_pos": None, "num_epochs": 60, "batch_size": 256, "lr": 1e-2,
                "regularizer": 0.05, "seed": 0},
}


def factories(train, valid):
    """Перевод строковых триплетов в TriplesFactory с общей нумерацией узлов и отношений."""
    every = np.array(train + valid, dtype=str)
    full = TriplesFactory.from_labeled_triples(every)
    tf_train = TriplesFactory.from_labeled_triples(
        np.array(train, dtype=str), entity_to_id=full.entity_to_id, relation_to_id=full.relation_to_id)
    tf_valid = TriplesFactory.from_labeled_triples(
        np.array(valid, dtype=str), entity_to_id=full.entity_to_id, relation_to_id=full.relation_to_id)
    return tf_train, tf_valid


def train_and_evaluate(train, valid, model_name="TransE", params=None, verbose=False):
    """4.2-4.3: инициализация и обучение модели на train; 5.1-5.2: оценка на valid.

    При оценке каждый триплет из valid «портится» с обеих сторон (заменяется субъект или
    объект на все остальные узлы), и считается позиция настоящего триплета. Негативы,
    которые на самом деле есть в обучающей выборке (train + valid), отфильтровываются.
    """
    p = dict(PARAMS[model_name], **(params or {}))
    tf_train, tf_valid = factories(train, valid)
    model_kwargs = {"embedding_dim": p["embedding_dim"]}
    if p["regularizer"]:
        model_kwargs.update(regularizer="lp", regularizer_kwargs={"weight": p["regularizer"], "p": 3.0})
    extra = {}
    if p["training_loop"] == "slcwa":       # eta: сколько негативов генерировать на один триплет
        extra = {"negative_sampler": "basic",
                 "negative_sampler_kwargs": {"num_negs_per_pos": p["num_negs_per_pos"]}}
    result = pipeline(
        training=tf_train,
        testing=tf_valid,
        model=model_name,
        model_kwargs=model_kwargs,
        training_loop=p["training_loop"],
        loss=p["loss"],
        optimizer="Adam",
        optimizer_kwargs={"lr": p["lr"]},
        training_kwargs={"num_epochs": p["num_epochs"], "batch_size": p["batch_size"],
                         "use_tqdm": verbose},
        evaluation_kwargs={"additional_filter_triples": [tf_train.mapped_triples],
                           "use_tqdm": verbose},
        random_seed=p["seed"],
        device="cpu",
        **extra,
    )
    mr = result.metric_results
    metrics = {
        "MR": mr.get_metric("both.realistic.arithmetic_mean_rank"),
        "MRR": mr.get_metric("both.realistic.inverse_harmonic_mean_rank"),
        "Hits@1": mr.get_metric("both.realistic.hits_at_1"),
        "Hits@3": mr.get_metric("both.realistic.hits_at_3"),
        "Hits@10": mr.get_metric("both.realistic.hits_at_10"),
    }
    return KGModel(result.model, tf_train.entity_to_id, tf_train.relation_to_id), metrics, result


class KGModel:
    """Обёртка над обученной моделью: векторы узлов и оценка триплетов."""

    def __init__(self, model, entity_to_id, relation_to_id):
        self.model = model.eval()
        self.entity_to_id = dict(entity_to_id)
        self.relation_to_id = dict(relation_to_id)

    def has(self, entity):
        return entity in self.entity_to_id

    def embeddings(self, entities):
        """Векторы узлов. У TransE — k вещественных чисел. У ComplEx они комплексные:
        k комплексных чисел -> 2k вещественных признаков (действительные и мнимые части)."""
        idx = torch.tensor([self.entity_to_id[e] for e in entities], dtype=torch.long)
        with torch.no_grad():
            emb = self.model.entity_representations[0](indices=idx)
        if torch.is_complex(emb):
            emb = torch.view_as_real(emb).reshape(len(entities), -1)
        return emb.cpu().numpy()

    def score(self, triples):
        """Оценка триплетов моделью и «вероятность» = сигмоида оценки (8.2.2)."""
        hrt = torch.tensor([[self.entity_to_id[s], self.relation_to_id[p], self.entity_to_id[o]]
                            for s, p, o in triples], dtype=torch.long)
        with torch.no_grad():
            scores = self.model.score_hrt(hrt).view(-1)
        return scores.cpu().numpy(), torch.sigmoid(scores).cpu().numpy()

    def save(self, directory):
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        torch.save(self.model, directory / "model.pt")
        (directory / "ids.json").write_text(json.dumps(
            {"entity_to_id": self.entity_to_id, "relation_to_id": self.relation_to_id},
            ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, directory):
        directory = Path(directory)
        model = torch.load(directory / "model.pt", weights_only=False, map_location="cpu")
        ids = json.loads((directory / "ids.json").read_text(encoding="utf-8"))
        return cls(model, ids["entity_to_id"], ids["relation_to_id"])
