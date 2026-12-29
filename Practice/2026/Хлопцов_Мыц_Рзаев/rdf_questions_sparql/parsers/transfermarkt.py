import csv
from bisect import bisect_right
from collections import defaultdict
from datetime import date


TEAM_ALIASES = {
    "Ipswich Town": "Ipswich", "Southampton FC": "Southampton", "Leicester City": "Leicester",
    "AFC Bournemouth": "Bournemouth", "Arsenal FC": "Arsenal",
    "Brentford FC": "Brentford", "Brighton & Hove Albion": "Brighton",
    "Burnley FC": "Burnley", "Chelsea FC": "Chelsea", "Everton FC": "Everton",
    "Fulham FC": "Fulham", "Leeds United": "Leeds", "Liverpool FC": "Liverpool", "Manchester City": "Man City",
    "Manchester United": "Man United", "Newcastle United": "Newcastle",
    "Nottingham Forest": "Nott'm Forest", "Sunderland AFC": "Sunderland",
    "Tottenham Hotspur": "Tottenham", "West Ham United": "West Ham",
    "Wolverhampton Wanderers": "Wolves",
}


def table_rows(directory, table):
    path = directory / f"{table}.csv"
    with path.open(encoding="utf-8-sig", newline="") as source:
        yield from csv.DictReader(source)


def read_matches(directory, season):
    matches = {
        row["game_id"]: row for row in table_rows(directory, "games")
        if row["competition_id"] == "GB1" and row["season"] == str(season)
        and row["home_club_goals"] and row["away_club_goals"]
    }

    lineups = defaultdict(dict)
    for row in table_rows(directory, "game_lineups"):
        if row["game_id"] in matches:
            lineups[row["game_id"]][(row["club_id"], row["player_id"])] = row

    substitutions = defaultdict(list)
    for row in table_rows(directory, "game_events"):
        if row["game_id"] in matches and row["type"] == "Substitutions":
            substitutions[row["game_id"]].append(row)

    player_ids = {player_id for lineup in lineups.values() for _, player_id in lineup}
    player_ids.update(row["player_in_id"] for events in substitutions.values()
                      for row in events if row["player_in_id"])
    history = defaultdict(dict)
    for row in table_rows(directory, "player_valuations"):
        if row["player_id"] in player_ids and row["market_value_in_eur"]:
            day = date.fromisoformat(row["date"])
            history[row["player_id"]][day] = int(row["market_value_in_eur"])
    dates = {player: sorted(values) for player, values in history.items()}
    return [
        match_record(match, lineups[key], substitutions[key], history, dates)
        for key, match in matches.items()
    ]


def match_record(match, lineups, substitutions, history, dates):
    match_date = date.fromisoformat(match["date"])

    starters = {key for key, row in lineups.items() if row["type"] == "starting_lineup"}
    clubs = (match["home_club_id"], match["away_club_id"])
    participants = starters | {
        (row["club_id"], row["player_in_id"]) for row in substitutions if row["player_in_id"]
    }
    players = []
    for club, player_id in sorted(participants):
        player_dates = dates.get(player_id, ())
        index = bisect_right(player_dates, match_date)
        valuation_date = player_dates[index - 1] if index else None
        players.append({
            "club_id": int(club),
            "player_id": int(player_id),
            "player_name": lineups.get((club, player_id), {}).get("player_name"),
            "is_starter": (club, player_id) in starters,
            "market_value_eur": history[player_id][valuation_date] if valuation_date else None,
            "valuation_date": valuation_date,
        })
    home, away = match["home_club_name"], match["away_club_name"]
    return {
        "date": match_date,
        "home_team": TEAM_ALIASES.get(home, home),
        "away_team": TEAM_ALIASES.get(away, away),
        "game_id": int(match["game_id"]),
        "home_club_id": int(clubs[0]),
        "away_club_id": int(clubs[1]),
        "home_club_name": home,
        "away_club_name": away,
        "players": players,
    }
