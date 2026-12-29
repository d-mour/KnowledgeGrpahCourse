"""Материализация связей v2.3; правила из пакета оптимизированной онтологии."""

from rdflib import Graph, RDF
from football_graph import EX

DERIVED_PROPERTIES = tuple(EX[name] for name in (
    "winningTeam", "losingTeam", "favouriteContext", "opponentContext",
    "consensusDiscrepancy", "winnerShotsOnTarget", "loserShotsOnTarget",
    "hasPreMatchContext",
))


def enrich_graph(graph: Graph):
    # These predicates are computed exclusively from the base facts.
    # Clear previous values so rebuilding after a changed outcome is safe.
    for predicate in DERIVED_PROPERTIES:
        graph.remove((None, predicate, None))
    counts = {"matches": 0, "winner": 0, "favourite": 0, "consensus_discrepancy": 0,
              "two_contexts": 0, "shot_pairs": 0}
    matches = set(graph.subjects(RDF.type, EX.Match))
    for match in matches:
        counts["matches"] += 1
        home = graph.value(match, EX.homeTeam)
        away = graph.value(match, EX.awayTeam)
        home_ctx = graph.value(match, EX.homeContext)
        away_ctx = graph.value(match, EX.awayContext)
        outcome = graph.value(match, EX.hasOutcome)
        expectation = graph.value(match, EX.consensusExpectation)

        if home_ctx is not None:
            # SPARQL engines that do not infer rdfs:subPropertyOf still see contexts.
            graph.add((match, EX.hasPreMatchContext, home_ctx))
        if away_ctx is not None:
            graph.add((match, EX.hasPreMatchContext, away_ctx))
        if home_ctx is not None and away_ctx is not None and home_ctx != away_ctx:
            graph.add((home_ctx, EX.opponentContext, away_ctx))
            graph.add((away_ctx, EX.opponentContext, home_ctx))
            counts["two_contexts"] += 1

        if outcome == EX.HomeWin:
            winner, loser = home, away
            winner_shots = graph.value(match, EX.homeShotsOnTarget)
            loser_shots = graph.value(match, EX.awayShotsOnTarget)
        elif outcome == EX.AwayWin:
            winner, loser = away, home
            winner_shots = graph.value(match, EX.awayShotsOnTarget)
            loser_shots = graph.value(match, EX.homeShotsOnTarget)
        else:
            winner = loser = winner_shots = loser_shots = None

        if winner is not None and loser is not None and winner != loser:
            graph.add((match, EX.winningTeam, winner))
            graph.add((match, EX.losingTeam, loser))
            counts["winner"] += 1
            if winner_shots is not None and loser_shots is not None:
                graph.add((match, EX.winnerShotsOnTarget, winner_shots))
                graph.add((match, EX.loserShotsOnTarget, loser_shots))
                counts["shot_pairs"] += 1

        if expectation is not None:
            favourite = graph.value(expectation, EX.favouriteOutcome)
            fav_ctx = home_ctx if favourite == EX.HomeWin else away_ctx if favourite == EX.AwayWin else None
            if fav_ctx is not None:
                graph.add((match, EX.favouriteContext, fav_ctx))
                counts["favourite"] += 1
            for discrepancy in graph.objects(match, EX.hasDiscrepancy):
                if (discrepancy, EX.measuredAgainst, expectation) in graph:
                    graph.add((match, EX.consensusDiscrepancy, discrepancy))
                    counts["consensus_discrepancy"] += 1
    return graph, counts
