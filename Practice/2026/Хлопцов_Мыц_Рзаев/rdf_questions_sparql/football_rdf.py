"""Запись заполненной модели сезона в RDF по футбольной онтологии."""

from datetime import date, datetime, time

from rdflib import Graph, Literal, RDF, RDFS, XSD
from rdflib.term import Identifier

from football_graph import EX, ONTOLOGY
from football_market import CSV_SOURCE, add_market
from football_model import Season
from football_views import enrich_graph

TM_SOURCE = EX.Src_Transfermarkt


class FootballGraph(Graph):
    def __init__(self):
        super().__init__()
        self.bind("ex", EX)
        # RDFLib выводит обычные типы из Python. Для этих типов уточнение даёт онтология.
        ontology = Graph().parse(ONTOLOGY, format="turtle")
        self.datatypes = {prop: kind for prop, kind in ontology.subject_objects(RDFS.range)
                          if kind in (XSD.positiveInteger, XSD.nonNegativeInteger, XSD.decimal)}

    def facts(self, node, kind=None, **properties):
        if kind:
            self.add((node, RDF.type, EX[kind]))
        for name, value in properties.items():
            if value is None:
                continue
            predicate = EX[name]
            if type(value) is date:
                value = datetime.combine(value, time.min)
            if not isinstance(value, Identifier):
                value = Literal(value, datatype=self.datatypes.get(predicate))
            self.add((node, predicate, value))
        return node


def team_uri(club):
    return EX[f"Team_TM_{club}"]


def add_players(graph, players):
    for player in players:
        node = graph.facts(EX[f"Player_TM_{player.id}"], "Player", idTransfermarkt=player.id,
                           playerName=player.name, fromSource=TM_SOURCE)
        for day, value in player.valuations.items():
            valuation = graph.facts(EX[f"Value_TM_{player.id}_{day}"], "MarketValueRecord",
                                    valueDate=day, marketValueEUR=value, fromSource=TM_SOURCE)
            graph.facts(node, hasMarketValue=valuation)


def add_context(graph, match_id, day, side, context, team_season):
    club = context.club_id
    standing = graph.facts(EX[f"Standing_E0_{day}_{club}"], "Standing", standingOf=team_season,
                           asOfDate=day, rank=context.rank,
                           goalDifference=context.goal_difference, fromSource=CSV_SOURCE,
                           **context.standing)
    graph.facts(team_season, hasStanding=standing)
    node = graph.facts(EX[f"Context_{match_id}_{side}"], "PreMatchContext",
                       contextTeam=team_uri(club), standingBefore=standing, restDays=context.rest_days,
                       startersChanged=context.starters_changed, formPoints=context.form_points,
                       formGoalDifference=context.form_goal_difference, formWindow=context.form_window,
                       lineupMarketValueEUR=context.lineup_value)
    graph.add((EX[match_id], EX[f"{side}Context"], node))
    if context.last_match is not None:
        previous = EX[f"Match_TM_{context.last_match}"]
        graph.facts(node, lastMatch=previous)
        graph.add((EX[match_id], EX[f"previousMatch{side.title()}"], previous))


def add_match(graph, game, season_node, team_seasons):
    match_id = f"Match_TM_{game.id}"
    node = graph.facts(EX[match_id], "Match", inLeague=EX.League_E0, inSeason=season_node,
                       homeTeam=team_uri(game.home_id), awayTeam=team_uri(game.away_id),
                       matchDate=game.kickoff or game.day, kickoffTime=game.kickoff,
                       hasOutcome=EX[game.outcome], fromSource=CSV_SOURCE)
    graph.facts(node, fromSource=TM_SOURCE, **game.stats)
    for a in game.appearances:
        appearance = graph.facts(EX[f"Appearance_{match_id}_{a.player_id}"], "Appearance",
                                 byPlayer=EX[f"Player_TM_{a.player_id}"], forTeam=team_uri(a.club_id),
                                 isStarter=a.is_starter, fromSource=TM_SOURCE)
        graph.facts(node, hasAppearance=appearance)
    for side, context in (("home", game.home_context), ("away", game.away_context)):
        add_context(graph, match_id, game.day, side, context, team_seasons[context.club_id])
    add_market(graph, match_id, game.quotes)


def season_to_graph(season: Season):
    graph = FootballGraph()
    graph.facts(EX.League_E0, "League", leagueName="Premier League",
                leagueCode="E0", competitionCode="PL", country="England")
    suffix = f"{season.year}_{(season.year + 1) % 100:02d}"
    season_node = graph.facts(EX[f"Season_{suffix}"], "Season", seasonLabel=suffix.replace("_", "/"))
    team_seasons = {}
    for club, team in season.teams.items():
        graph.facts(team_uri(club), "Team", teamName=team.name, nameInFootballDataCoUk=team.csv_name,
                    idTransfermarkt=club)
        team_seasons[club] = graph.facts(EX[f"TeamSeason_E0_{suffix}_{club}"], "TeamSeason",
                                         teamSeasonTeam=team_uri(club), teamSeasonLeague=EX.League_E0,
                                         teamSeasonSeason=season_node)
    add_players(graph, season.players.values())

    for game in season.matches:
        add_match(graph, game, season_node, team_seasons)
    enrich_graph(graph)
    return graph
