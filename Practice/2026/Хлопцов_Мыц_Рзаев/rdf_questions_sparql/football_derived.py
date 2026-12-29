from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from itertools import groupby

from football_model import Context, Discrepancy, Season

FORM_WINDOW = 5
UPSET_THRESHOLD = Decimal("0.20")


def enrich_quote(quote, actual):
    odds = quote.odds
    implied = {outcome: 1 / value for outcome, value in odds.items()}
    total = sum(implied.values())
    probabilities = {outcome: value / total for outcome, value in implied.items()}
    lowest = min(odds.values())
    favourites = [outcome for outcome, value in odds.items() if value == lowest]
    favourite = favourites[0] if len(favourites) == 1 else None
    discrepancy = None
    if quote.closing and quote.bookmaker == "Avg":
        probability = probabilities[actual]
        brier = sum((p - int(outcome == actual)) ** 2 for outcome, p in probabilities.items())
        discrepancy = Discrepancy(probability, brier, -probability.ln(), UPSET_THRESHOLD, probability < UPSET_THRESHOLD,
                                  None if favourite is None else favourite == actual)
    quote.probabilities = probabilities
    quote.overround = total - 1
    quote.favourite = favourite
    quote.discrepancy = discrepancy


@dataclass
class TeamResult:
    day: date
    match: int
    lineup: dict[int, int | None]
    scored: int
    conceded: int

    @property
    def points(self):
        if self.scored == self.conceded:
            return 1
        return 3 if self.scored > self.conceded else 0


def season_stats(games):
    points = [game.points for game in games]
    return dict(playedGames=len(games), won=points.count(3), drawn=points.count(1), lost=points.count(0),
                points=sum(points), goalsFor=sum(game.scored for game in games),
                goalsAgainst=sum(game.conceded for game in games))


def standings(history):
    table = {club: season_stats(games) for club, games in history.items()}

    scores = {club: (stats["points"], stats["goalsFor"] - stats["goalsAgainst"], stats["goalsFor"])
              for club, stats in table.items()}
    ranks = {club: 1 + sum(other > score for other in scores.values())
             for club, score in scores.items()}
    return table, ranks


def map_context(club, result, stats, rank, history):
    context = Context(club, stats, rank, stats["goalsFor"] - stats["goalsAgainst"])
    lineup = result.lineup
    if len(lineup) == 11 and None not in lineup.values():
        context.lineup_value = sum(lineup.values())
    if history:
        previous = history[-1]
        context.last_match = previous.match
        context.rest_days = (result.day - previous.day).days
        if len(lineup) == len(previous.lineup) == 11:
            context.starters_changed = len(lineup.keys() - previous.lineup.keys())
    if len(history) >= FORM_WINDOW:
        context.form_window = FORM_WINDOW
        recent = history[-FORM_WINDOW:]
        context.form_points = sum(game.points for game in recent)
        context.form_goal_difference = sum(game.scored - game.conceded for game in recent)
    return context


def enrich_season(season: Season):
    history = {club: [] for club in season.teams}
    for day, matches in groupby(season.matches, key=lambda match: match.day):
        table, ranks = standings(history)
        daily_results = []
        for match in matches:
            for quote in match.quotes:
                enrich_quote(quote, match.outcome)
            home, away = match.stats["homeGoals"], match.stats["awayGoals"]
            contexts = []
            for club, scored, conceded in ((match.home_id, home, away), (match.away_id, away, home)):
                lineup = {a.player_id: a.market_value_eur for a in match.appearances if a.club_id == club and a.is_starter}
                result = TeamResult(day, match.id, lineup, scored, conceded)
                contexts.append(map_context(club, result, table[club], ranks[club], history[club]))
                daily_results.append((club, result))
            match.home_context, match.away_context = contexts
        # Результаты сегодняшних матчей попадут только в таблицу следующей даты.
        for club, result in daily_results:
            history[club].append(result)
