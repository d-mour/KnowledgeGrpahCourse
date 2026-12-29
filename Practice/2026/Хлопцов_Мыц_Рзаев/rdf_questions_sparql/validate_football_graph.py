"""Проверка наполнения графа и производных связей v2.3 без OWL-вывода."""

from collections import Counter

from rdflib import RDF

from football_graph import EX, load_graph


def validate_graph(graph):
    coverage = Counter()

    def one(subject, predicate):
        value = graph.value(subject, predicate, any=False)
        if value is None:
            raise ValueError(f"Нет {predicate} у {subject}")
        return value

    def expect(subject, predicate, values):
        actual = set(graph.objects(subject, predicate))
        if actual != set(values):
            raise ValueError(f"Неверное {predicate} у {subject}: {actual}, ожидалось {set(values)}")

    for match in graph.subjects(RDF.type, EX.Match):
        coverage['matches'] += 1
        home, away = (one(match, EX[p]) for p in ('homeTeam', 'awayTeam'))
        if home == away:
            raise ValueError(f"Одинаковые команды у {match}")
        one(match, EX.matchDate)
        season = one(match, EX.inSeason)
        coverage[str(season).split('#')[-1]] += 1
        outcome = one(match, EX.hasOutcome)
        if outcome not in (EX.HomeWin, EX.AwayWin, EX.Draw):
            raise ValueError(f"Неизвестный исход {outcome}")
        contexts = [one(match, EX.homeContext), one(match, EX.awayContext)]
        expect(match, EX.hasPreMatchContext, contexts)
        for context, opponent, club in zip(contexts, reversed(contexts), (home, away)):
            expect(context, EX.contextTeam, [club])
            expect(context, EX.opponentContext, [opponent])
            one(one(context, EX.standingBefore), EX.rank)
            for prop in ('lineupMarketValueEUR', 'restDays', 'startersChanged'):
                coverage[prop] += int(graph.value(context, EX[prop]) is not None)
            starters = [a for a in graph.objects(match, EX.hasAppearance)
                        if graph.value(a, EX.forTeam) == club
                        and bool(graph.value(a, EX.isStarter))]
            coverage['complete_starting_lineups'] += int(len(starters) == 11)
        if outcome == EX.Draw:
            for prop in ('winningTeam', 'losingTeam', 'winnerShotsOnTarget', 'loserShotsOnTarget'):
                expect(match, EX[prop], [])
        else:
            is_home = outcome == EX.HomeWin
            expect(match, EX.winningTeam, [home if is_home else away])
            expect(match, EX.losingTeam, [away if is_home else home])
            shots = [graph.value(match, EX.homeShotsOnTarget), graph.value(match, EX.awayShotsOnTarget)]
            for prop, shot in zip(('winnerShotsOnTarget', 'loserShotsOnTarget'), shots if is_home else shots[::-1]):
                expect(match, EX[prop], [shot] if all(s is not None for s in shots) else [])
            coverage['decisive_matches'] += 1
        expectation = graph.value(match, EX.consensusExpectation, any=False)
        expected_discrepancies = []
        favourite_contexts = []
        if expectation is not None:
            coverage['consensus'] += 1
            favourite = graph.value(expectation, EX.favouriteOutcome)
            if favourite in (EX.HomeWin, EX.AwayWin):
                favourite_contexts = [contexts[0 if favourite == EX.HomeWin else 1]]
            expected_discrepancies = [d for d in graph.objects(match, EX.hasDiscrepancy)
                                      if graph.value(d, EX.measuredAgainst) == expectation]
            if len(expected_discrepancies) != 1:
                raise ValueError(f"Нужна ровно одна ошибка консенсуса у {match}")
            discrepancy = expected_discrepancies[0]
            probability = one(expectation, EX[{EX.HomeWin: 'probHome', EX.Draw: 'probDraw', EX.AwayWin: 'probAway'}[outcome]])
            expect(discrepancy, EX.probOfActualOutcome, [probability])
            one(discrepancy, EX.brierScore)
            if favourite is not None and bool(one(discrepancy, EX.favouriteWon)) != (favourite == outcome):
                raise ValueError(f"Неверное favouriteWon у {match}")
        expect(match, EX.favouriteContext, favourite_contexts)
        expect(match, EX.consensusDiscrepancy, expected_discrepancies)
    if not coverage['matches']:
        raise ValueError('В графе нет матчей')
    return dict(coverage)


if __name__ == '__main__':
    for key, value in validate_graph(load_graph()).items():
        print(f'{key}: {value}')
