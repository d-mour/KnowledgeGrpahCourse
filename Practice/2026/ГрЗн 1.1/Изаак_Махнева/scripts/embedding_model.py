"""ComplEx: оценки направленных RDF-троек и обучение на CPU."""

import numpy as np
import torch
from torch import nn


class ComplEx(nn.Module):
    def __init__(self, entity_count, relation_count, dimensions):
        super().__init__()
        self.entities = nn.Embedding(entity_count, 2 * dimensions)
        self.relations = nn.Embedding(relation_count, 2 * dimensions)
        nn.init.normal_(self.entities.weight, std=0.1)
        nn.init.normal_(self.relations.weight, std=0.1)

    def forward(self, triples):
        head, relation, tail = triples.unbind(dim=1)
        h_real, h_imag = self.entities(head).chunk(2, dim=1)
        r_real, r_imag = self.relations(relation).chunk(2, dim=1)
        t_real, t_imag = self.entities(tail).chunk(2, dim=1)
        # Re(<head, relation, conjugate(tail)>)
        return ((h_real * r_real - h_imag * r_imag) * t_real +
                (h_real * r_imag + h_imag * r_real) * t_imag).sum(dim=1)


def fit(triples, entity_count, relation_count, dimensions, epochs, seed, win_relation):
    torch.manual_seed(seed)
    torch.set_num_threads(1)
    rng = np.random.default_rng(seed)
    model = ComplEx(entity_count, relation_count, dimensions)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.01, weight_decay=0.01)
    loss = nn.BCEWithLogitsLoss()
    # Кандидаты для замены узла берутся из той же позиции того же отношения.
    groups = []
    reversed_losses = np.empty((0, 3), dtype=np.int64)
    for relation in np.unique(triples[:, 1]):
        group = triples[triples[:, 1] == relation]
        domains = {side: np.unique(group[:, side]) for side in (0, 2)}
        known = group[:, 0] * entity_count + group[:, 2]
        groups.append((group, domains, known))
        if relation == win_relation:
            reversed_wins = group[:, [2, 1, 0]]
            reversed_keys = reversed_wins[:, 0] * entity_count + reversed_wins[:, 2]
            reversed_losses = reversed_wins[~np.isin(reversed_keys, known)]

    for _ in range(epochs):
        negatives = [reversed_losses]
        for group, domains, known in groups:
            for side, domain in domains.items():
                sample = np.repeat(group, 4, axis=0)
                sample[:, side] = rng.choice(domain, size=len(sample))
                has_self_loop = sample[:, 0] == sample[:, 2]
                is_known = np.isin(sample[:, 0] * entity_count + sample[:, 2], known)
                negatives.append(sample[~(has_self_loop | is_known)])

        negative_triples = np.concatenate(negatives)
        examples = torch.from_numpy(np.concatenate([triples, negative_triples]))
        targets = torch.zeros(len(examples))
        targets[:len(triples)] = 1
        for batch in np.array_split(rng.permutation(len(examples)), (len(examples) + 511) // 512):
            optimizer.zero_grad()
            batch_loss = loss(model(examples[batch]), targets[batch])
            batch_loss.backward()
            optimizer.step()

    return model.entities.weight.detach().numpy(), model.relations.weight.detach().numpy()


def score_matrix(heads, tails, relation):
    """Строки — головы, столбцы — хвосты, отношение одно."""
    h_real, h_imag = np.split(heads, 2, axis=1)
    t_real, t_imag = np.split(tails, 2, axis=1)
    r_real, r_imag = np.split(relation, 2)
    return ((h_real * r_real - h_imag * r_imag) @ t_real.T +
            (h_real * r_imag + h_imag * r_real) @ t_imag.T)
