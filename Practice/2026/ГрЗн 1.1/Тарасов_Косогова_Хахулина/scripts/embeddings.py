"""DistMult для симметричной связи «голосовали одинаково»."""
from collections import Counter
from math import tanh
from random import Random

from rdf_demo import QUERIES, read_graph, run_query

DIMENSIONS = 6


def pair_votes(graph):
    """Сгруппировать примеры по партиям, чтобы целиком откладывать одну из них."""
    games = {}
    for row in run_query(graph, QUERIES / "pair_agreement.rq"):
        game = str(row.game).rsplit("/", 1)[-1]
        games.setdefault(game, []).append((str(row.a), str(row.b), int(row.same)))
    return games


def fit(observations):
    """Обучить по одному вектору на игрока и один вектор на отношение."""
    rng = Random(16)
    players = sorted({player for a, b, _ in observations for player in (a, b)})
    vectors = {player: [rng.gauss(0, .3) for _ in range(DIMENSIONS)] for player in players}
    relation = [rng.gauss(0, .3) for _ in range(DIMENSIONS)]
    evidence = Counter((a, b) for a, b, _ in observations)
    batch = list(observations)
    for _ in range(160):
        rng.shuffle(batch)
        for a, b, same in batch:
            left, right = vectors[a], vectors[b]
            score = sum(x * weight * y for x, weight, y in zip(left, relation, right))
            error = (.5 + .5 * tanh(score / 2)) - same
            for i, (x, weight, y) in enumerate(zip(left[:], relation[:], right[:])):
                left[i] -= .035 * (error * weight * y + .002 * x)
                right[i] -= .035 * (error * weight * x + .002 * y)
                relation[i] -= .035 * (error * x * y + .002 * weight)

    def estimate(a, b):
        if a == b or a not in vectors or b not in vectors:
            return None
        score = sum(x * weight * y for x, weight, y in zip(vectors[a], relation, vectors[b]))
        count = evidence[tuple(sorted((a, b)))]
        return (.5 + .5 * tanh(score / 2), count)

    return estimate


def estimator_for(games, excluded_game):
    observations = [row for game, rows in games.items() if game != excluded_game for row in rows]
    return fit(observations)


def main():
    games = pair_votes(read_graph())
    for game, rows in games.items():
        estimate = estimator_for(games, game)
        correct, total = 0, 0
        classes = Counter()
        for a, b, same in rows:
            prediction = estimate(a, b)
            if prediction is None:
                continue
            score, _ = prediction
            correct += (score >= .5) == bool(same)
            total += 1
            classes[same] += 1
        baseline = classes[0]
        print(f"Партия {game}: DistMult {correct}/{total}, всегда разные голоса {baseline}/{total}; "
              f"пар с фактическим голосом {len(rows)}. Партия исключена из обучения.")


if __name__ == "__main__":
    main()
