from copy import deepcopy
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal


@dataclass
class Team:
    id: int
    name: str
    csv_name: str


@dataclass
class Player:
    id: int
    name: str | None = None
    valuations: dict[date, int] = field(default_factory=dict)


@dataclass
class Appearance:
    player_id: int
    club_id: int
    is_starter: bool
    market_value_eur: int | None


@dataclass
class Discrepancy:
    probability: Decimal
    brier: Decimal
    log_loss: Decimal
    threshold: Decimal
    is_upset: bool
    favourite_won: bool | None


@dataclass
class Quote:
    bookmaker: str
    closing: bool
    odds: dict[str, Decimal]
    probabilities: dict[str, Decimal] = field(default_factory=dict)
    overround: Decimal | None = None
    favourite: str | None = None
    discrepancy: Discrepancy | None = None


@dataclass
class Context:
    club_id: int
    standing: dict[str, int]
    rank: int
    goal_difference: int
    form_window: int | None = None
    lineup_value: int | None = None
    last_match: int | None = None
    rest_days: int | None = None
    starters_changed: int | None = None
    form_points: int | None = None
    form_goal_difference: int | None = None


@dataclass
class Match:
    id: int
    day: date
    kickoff: datetime | None
    outcome: str
    stats: dict[str, int]
    appearances: list[Appearance]
    quotes: list[Quote]
    home_id: int
    away_id: int
    home_context: Context | None = None
    away_context: Context | None = None


@dataclass
class Season:
    year: int
    teams: dict[int, Team] = field(default_factory=dict)
    players: dict[int, Player] = field(default_factory=dict)
    matches: list[Match] = field(default_factory=list)


def join_matches(results, transfermarkt):
    def key(match):
        return match["date"], match["home_team"], match["away_team"]

    archive = {key(match): match for match in transfermarkt}
    if len(archive) != len(transfermarkt):
        raise ValueError("Повтор матча в Transfermarkt")

    pairs = []
    for result in sorted(results, key=lambda row: (row["kickoff"], row["home_team"])):
        pairs.append((result, archive.pop(key(result))))
    if archive:
        raise ValueError(f"Нет результата для матча {next(iter(archive))}")
    return pairs


def map_appearances(players, records):
    appearances = []
    for row in records:
        player_id = row["player_id"]
        if player_id not in players:
            players[player_id] = Player(player_id)
        player = players[player_id]
        if row["player_name"] and not player.name:
            player.name = row["player_name"]
        value = row["market_value_eur"]
        if value is not None:
            player.valuations[row["valuation_date"]] = value
        appearances.append(Appearance(player_id, row["club_id"], row["is_starter"], value))
    return appearances


def map_season(results, transfermarkt, year):
    season = Season(year)
    for result, tm in join_matches(results, transfermarkt):
        for side in ("home", "away"):
            club = tm[f"{side}_club_id"]
            if club not in season.teams:
                season.teams[club] = Team(club, tm[f"{side}_club_name"], result[f"{side}_team"])
        season.matches.append(Match(
            id=tm["game_id"], day=result["date"], kickoff=result["kickoff"], outcome=result["outcome"],
            home_id=tm["home_club_id"], away_id=tm["away_club_id"], stats=result["stats"],
            appearances=map_appearances(season.players, tm["players"]),
            quotes=deepcopy(result["quotes"]),
        ))
    return season
