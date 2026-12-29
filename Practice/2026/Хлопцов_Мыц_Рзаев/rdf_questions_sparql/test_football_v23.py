import unittest
from datetime import date
from decimal import Decimal

from rdflib import Graph, Literal, RDF

from football_derived import enrich_season
from football_graph import EX, ONTOLOGY
from football_model import Appearance, Match, Player, Quote, Season, Team
from football_rdf import season_to_graph
from football_sparql import run_question
from football_views import enrich_graph
from validate_football_graph import validate_graph


def season_fixture(outcome='HomeWin', odds=('2', '4', '4')):
    day = date(2025, 8, 1)
    season = Season(2025, teams={1: Team(1, 'A', 'A'), 2: Team(2, 'B', 'B')})
    appearances = []
    for club in (1, 2):
        for number in range(11):
            player = club * 100 + number
            season.players[player] = Player(player, str(player), {day: 1000000})
            appearances.append(Appearance(player, club, True, 1000000))
    season.matches = [Match(1, day, None, outcome,
                            dict(homeGoals=int(outcome == 'HomeWin'), awayGoals=int(outcome == 'AwayWin'),
                                 homeShotsOnTarget=2, awayShotsOnTarget=5),
                            appearances, [Quote('Avg', True, dict(zip(('HomeWin', 'Draw', 'AwayWin'), map(Decimal, odds))))],
                            1, 2)]
    enrich_season(season)
    return season


class OntologyMigrationTests(unittest.TestCase):
    def test_schema_has_no_demo_matches(self):
        graph = Graph().parse(ONTOLOGY)
        self.assertFalse(list(graph.subjects(RDF.type, EX.Match)))

    def test_full_pipeline_for_both_winners_and_draw(self):
        for outcome, odds in [('HomeWin', ('2', '4', '4')), ('AwayWin', ('4', '4', '2')),
                              ('Draw', ('4', '2', '4'))]:
            with self.subTest(outcome=outcome):
                graph = season_to_graph(season_fixture(outcome, odds))
                self.assertEqual(validate_graph(graph)['complete_starting_lineups'], 2)
                match = EX.Match_TM_1
                expected = {'HomeWin': EX.Team_TM_1, 'AwayWin': EX.Team_TM_2, 'Draw': None}[outcome]
                self.assertEqual(graph.value(match, EX.winningTeam), expected)
                self.assertEqual(graph.value(match, EX.matchDate).value.date(), date(2025, 8, 1))
                for number in range(1, 9):
                    list(run_question(graph, number))

    def test_materialization_is_repeatable_and_clears_stale_facts(self):
        graph = season_to_graph(season_fixture())
        before = set(graph)
        enrich_graph(graph)
        self.assertEqual(before, set(graph))
        graph.set((EX.Match_TM_1, EX.hasOutcome, EX.Draw))
        expectation = graph.value(EX.Match_TM_1, EX.consensusExpectation)
        graph.set((expectation, EX.favouriteOutcome, EX.Draw))
        enrich_graph(graph)
        for prop in ('winningTeam', 'losingTeam', 'winnerShotsOnTarget', 'loserShotsOnTarget', 'favouriteContext'):
            self.assertIsNone(graph.value(EX.Match_TM_1, EX[prop]))

    def test_only_consensus_discrepancy_is_linked(self):
        graph = season_to_graph(season_fixture())
        graph.add((EX.Match_TM_1, EX.hasDiscrepancy, EX.OtherDiscrepancy))
        graph.add((EX.OtherDiscrepancy, EX.measuredAgainst, EX.OtherExpectation))
        enrich_graph(graph)
        self.assertEqual(list(graph.objects(EX.Match_TM_1, EX.consensusDiscrepancy)), [EX.Discrepancy_Match_TM_1])

    def test_bookmaker_disagreement_excludes_aggregates_and_small_rank_gaps(self):
        graph = season_to_graph(season_fixture())
        home = graph.value(EX.Match_TM_1, EX.homeContext)
        away = graph.value(EX.Match_TM_1, EX.awayContext)
        graph.set((graph.value(home, EX.standingBefore), EX.rank, Literal(2)))
        standing = graph.value(away, EX.standingBefore)
        graph.set((standing, EX.rank, Literal(10)))
        for number, favourite in ((1, EX.HomeWin), (2, EX.AwayWin)):
            quote, bookmaker, expectation = EX[f'TestQuote{number}'], EX[f'TestBook{number}'], EX[f'TestExp{number}']
            graph.add((EX.Match_TM_1, EX.hasOdds, quote))
            graph.add((quote, EX.isClosing, Literal(True)))
            graph.add((quote, EX.offeredBy, bookmaker))
            graph.add((quote, EX.impliesExpectation, expectation))
            graph.add((expectation, EX.favouriteOutcome, favourite))
            graph.add((bookmaker, EX.isAggregate, Literal(False)))
        self.assertEqual(len(list(run_question(graph, 5))), 1)
        graph.set((EX.TestBook2, EX.isAggregate, Literal(True)))
        self.assertEqual(len(list(run_question(graph, 5))), 0)
        graph.set((EX.TestBook2, EX.isAggregate, Literal(False)))
        graph.set((standing, EX.rank, Literal(3)))
        self.assertEqual(len(list(run_question(graph, 5))), 0)

    def test_upset_queries_use_consensus_probability(self):
        graph = season_to_graph(season_fixture('HomeWin', ('5', '4', '2')))
        self.assertEqual(len(list(run_question(graph, 3))), 1)
        self.assertEqual(len(list(run_question(graph, 6))), 11)
        discrepancy = graph.value(EX.Match_TM_1, EX.consensusDiscrepancy)
        graph.set((discrepancy, EX.probOfActualOutcome, Literal(Decimal('0.30'))))
        self.assertEqual(len(list(run_question(graph, 3))), 0)
        self.assertEqual(len(list(run_question(graph, 6))), 0)


if __name__ == '__main__':
    unittest.main()
