import csv
from datetime import datetime, time
from decimal import Decimal

from football_model import Quote


OUTCOMES = {"H": "HomeWin", "D": "Draw", "A": "AwayWin"}
MATCH_STATS = {
    "FTHG": "homeGoals", "FTAG": "awayGoals", "HS": "homeShots", "AS": "awayShots",
    "HST": "homeShotsOnTarget", "AST": "awayShotsOnTarget", "HC": "homeCorners",
    "AC": "awayCorners", "HY": "homeYellowCards", "AY": "awayYellowCards",
    "HR": "homeRedCards", "AR": "awayRedCards",
}


def read_quotes(row):
    for column in row:
        if not column.endswith("H"):
            continue
        prefix = column[:-1]
        if all(row.get(prefix + side) for side in OUTCOMES):
            odds = {outcome: Decimal(row[prefix + side]) for side, outcome in OUTCOMES.items()}
            if min(odds.values()) > 1:
                yield Quote(prefix.removesuffix("C"), prefix.endswith("C"), odds)


def read_matches(path):
    matches = []
    with path.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            day = datetime.strptime(row["Date"], "%d/%m/%Y").date()
            matches.append({
                "date": day,
                "home_team": row["HomeTeam"],
                "away_team": row["AwayTeam"],
                "kickoff": datetime.combine(day, time.fromisoformat(row["Time"])),
                "outcome": OUTCOMES[row["FTR"]],
                "stats": {name: int(row[col]) for col, name in MATCH_STATS.items()},
                "quotes": list(read_quotes(row)),
            })
    return matches
