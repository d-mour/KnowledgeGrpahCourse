"""CPU implementation of the ComplEx score and its training loop."""

import numpy as np
from scipy.special import expit


def score_query(side, fixed_entity, relation):
    """Convert a ComplEx query to coefficients for the variable entity vector."""
    real, imag = np.split(fixed_entity, 2, axis=-1)
    rr, ri = np.split(relation, 2, axis=-1)
    if side == "head":
        return np.concatenate((rr * real + ri * imag, rr * imag - ri * real), axis=-1)
    if side == "tail":
        return np.concatenate((real * rr - imag * ri, imag * rr + real * ri), axis=-1)
    raise ValueError(f"Unknown replacement side: {side}")


class ComplEx:
    def __init__(self, entity_count, relation_count, dimension, seed):
        self.rng = np.random.default_rng(seed)
        self.entity_count = entity_count
        self.relation_count = relation_count
        self.entities = self.rng.normal(0, 0.08, (entity_count, 2 * dimension))
        self.relations = self.rng.normal(0, 0.08, (relation_count, 2 * dimension))

    def _components(self, triples):
        heads, relations, tails = triples.T
        head_real, head_imag = np.hsplit(self.entities[heads], 2)
        rel_real, rel_imag = np.hsplit(self.relations[relations], 2)
        tail_real, tail_imag = np.hsplit(self.entities[tails], 2)
        return head_real, head_imag, rel_real, rel_imag, tail_real, tail_imag

    def predict(self, triples):
        hr, hi, rr, ri, tr, ti = self._components(triples)
        return np.sum((hr * rr - hi * ri) * tr + (hi * rr + hr * ri) * ti, axis=1)

    def candidate_scores(self, triples, side):
        """One row per triple, one column per candidate entity."""
        hr, hi, rr, ri, tr, ti = self._components(triples)
        if side == "head":
            query = np.hstack((rr * tr + ri * ti, rr * ti - ri * tr))
        elif side == "tail":
            query = np.hstack((hr * rr - hi * ri, hi * rr + hr * ri))
        else:
            raise ValueError(f"Unknown replacement side: {side}")
        return query @ self.entities.T

    def _keys(self, triples):
        heads, relations, tails = triples.T
        return (heads * self.relation_count + relations) * self.entity_count + tails

    def _sample_negatives(self, positive, count, known_keys, pools, directions):
        negative = np.repeat(positive, count, axis=0)
        sides = directions[negative[:, 1]]
        pending = np.arange(len(negative))
        while pending.size:
            negative[pending, sides[pending]] = self.rng.integers(self.entity_count, size=pending.size)
            # Include challenging replacements of the same observed endpoint type.
            typed = self.rng.random(pending.size) < 0.5
            for side in (0, 2):
                selected = pending[typed & (sides[pending] == side)]
                for relation in np.unique(negative[selected, 1]):
                    rows = selected[negative[selected, 1] == relation]
                    negative[rows, side] = self.rng.choice(pools[side, relation], len(rows))
            keys = self._keys(negative[pending])
            positions = np.searchsorted(known_keys, keys).clip(max=len(known_keys) - 1)
            pending = pending[known_keys[positions] == keys]
        return negative

    def _gradients(self, triples, positive_count, regularization):
        hr, hi, rr, ri, tr, ti = self._components(triples)
        scores = np.sum((hr * rr - hi * ri) * tr + (hi * rr + hr * ri) * ti, axis=1)
        targets = np.arange(len(triples)) < positive_count
        weights = (expit(scores) - targets)[:, None] / len(triples)
        entity_grad = regularization * self.entities
        relation_grad = regularization * self.relations
        heads, relations, tails = triples.T
        np.add.at(entity_grad, heads, weights * np.hstack((rr * tr + ri * ti, rr * ti - ri * tr)))
        np.add.at(relation_grad, relations, weights * np.hstack((hr * tr + hi * ti, hr * ti - hi * tr)))
        np.add.at(entity_grad, tails, weights * np.hstack((hr * rr - hi * ri, hi * rr + hr * ri)))
        return entity_grad, relation_grad

    def fit(self, train, *, epochs, negatives, batch_size, learning_rate, regularization, inverse_functional=()):
        known_keys = np.sort(self._keys(train))
        directions = np.full(self.relation_count, 2)
        directions[list(inverse_functional)] = 0
        for relation in np.unique(train[:, 1]):
            rows = train[train[:, 1] == relation]
            anchor = 2 - directions[relation]
            if len(np.unique(rows[:, anchor])) != len(rows):
                raise ValueError(f"Relation {relation} violates its declared functional direction")
        pools = {
            (side, relation): np.unique(train[train[:, 1] == relation, side])
            for side in (0, 2)
            for relation in np.unique(train[:, 1])
        }
        parameters = (self.entities, self.relations)
        first = [np.zeros_like(p) for p in parameters]
        second = [np.zeros_like(p) for p in parameters]
        step = 0
        for _ in range(epochs):
            ordered = self.rng.permutation(train)
            for start in range(0, len(train), batch_size):
                positive = ordered[start : start + batch_size]
                corrupted = self._sample_negatives(positive, negatives, known_keys, pools, directions)
                examples = np.vstack((positive, corrupted))
                gradients = self._gradients(examples, len(positive), regularization)
                step += 1
                for parameter, gradient, mean, square in zip(parameters, gradients, first, second):
                    mean *= 0.9
                    mean += 0.1 * gradient
                    square *= 0.999
                    square += 0.001 * gradient**2
                    corrected_mean = mean / (1 - 0.9**step)
                    corrected_square = square / (1 - 0.999**step)
                    parameter -= learning_rate * corrected_mean / (np.sqrt(corrected_square) + 1e-8)
