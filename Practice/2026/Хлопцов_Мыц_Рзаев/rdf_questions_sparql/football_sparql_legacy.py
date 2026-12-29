"""Выполнение компетентностных вопросов на SPARQL."""

import sys
from decimal import Decimal
from shutil import get_terminal_size

from rdflib import Literal, URIRef

from football_graph import EX, ROOT, load_graph

PREFIX = f"PREFIX ex: <{EX}>\n"

WINNER = """
    ?match ex:hasOutcome ?outcome ;
           ex:homeTeam ?home ; ex:awayTeam ?away .
    FILTER(?outcome IN (ex:HomeWin, ex:AwayWin))
    BIND(IF(?outcome = ex:HomeWin, ?home, ?away) AS ?winner)
    ?winner ex:teamName ?team .
"""
WIN_PROBABILITY = """
    ?match ex:consensusExpectation ?expectation .
    ?expectation ex:probHome ?probHome ; ex:probAway ?probAway .
    BIND(IF(?outcome = ex:HomeWin, ?probHome, ?probAway) AS ?probability)
    FILTER(?probability < 0.30)
"""
RANKS = """
    ?match ex:homeContext/ex:standingBefore/ex:rank ?homeRank ;
           ex:awayContext/ex:standingBefore/ex:rank ?awayRank .
"""
BRIER = """
    ?match ex:consensusExpectation ?expectation ; ex:hasDiscrepancy ?discrepancy .
    ?discrepancy ex:measuredAgainst ?expectation ; ex:brierScore ?error .
"""

QUERIES = {
    1: """
SELECT DISTINCT ?match ?team ?homeRank ?awayRank ?homeValue ?awayValue WHERE {
    ?match ex:hasOutcome ex:AwayWin ; ex:awayTeam/ex:teamName ?team ;
           ex:homeContext/ex:lineupMarketValueEUR ?homeValue ;
           ex:awayContext/ex:lineupMarketValueEUR ?awayValue .
""" + RANKS + """
    FILTER(?awayRank > ?homeRank && ?awayValue < ?homeValue)
}
ORDER BY ?match
""",
    2: """
SELECT DISTINCT ?match ?team
    ?changes ?otherChanges ?rest ?otherRest
WHERE {
    ?match ex:hasOutcome ?outcome ;
           ex:consensusExpectation/ex:favouriteOutcome ?favourite .
    FILTER(?outcome != ?favourite)
    {
        ?match ex:homeContext ?favContext ;
               ex:awayContext ?otherContext .
        FILTER(?favourite = ex:HomeWin)
    }
    UNION
    {
        ?match ex:awayContext ?favContext ;
               ex:homeContext ?otherContext .

        FILTER(?favourite = ex:AwayWin)
    }
    ?favContext ex:startersChanged ?changes ;
                ex:restDays ?rest ;
                ex:contextTeam/ex:teamName ?team .

    ?otherContext ex:startersChanged ?otherChanges ;
                  ex:restDays ?otherRest .
    FILTER(?changes > ?otherChanges && ?rest < ?otherRest)
}
ORDER BY ?match
""",
    3: """
SELECT DISTINCT ?match ?team ?probability ?winnerShots ?opponentShots WHERE {
    {
        ?match ex:hasOutcome ex:HomeWin ;
               ex:homeTeam ?winner ;
               ex:consensusExpectation/ex:probHome ?probability ;
               ex:homeShotsOnTarget ?winnerShots ;
               ex:awayShotsOnTarget ?opponentShots .
    }
    UNION
    {
        ?match ex:hasOutcome ex:AwayWin ;
               ex:awayTeam ?winner ;
               ex:consensusExpectation/ex:probAway ?probability ;
               ex:awayShotsOnTarget ?winnerShots ;
               ex:homeShotsOnTarget ?opponentShots .
    }
    ?winner ex:teamName ?team .
    FILTER(?probability < 0.30 && ?winnerShots < ?opponentShots)
}
ORDER BY ?match
""",
    4: """
SELECT ?season ?label (AVG(?error) AS ?meanBrier) (COUNT(?match) AS ?matches) WHERE {
    { SELECT DISTINCT ?match ?season ?error WHERE {
        ?match ex:inSeason ?season .
""" + RANKS + BRIER + """
        FILTER(?homeRank <= 5 || ?awayRank <= 5)
    } }
    OPTIONAL { ?season ex:seasonLabel ?label }
}
GROUP BY ?season ?label
ORDER BY DESC(?meanBrier) ?season
""",
    5: """
SELECT DISTINCT ?match ?homeRank ?awayRank ?bookmaker1 ?favourite1 ?bookmaker2 ?favourite2 WHERE {
""" + RANKS + """
    FILTER(ABS(?homeRank - ?awayRank) >= 5)
    ?match ex:hasOdds ?quote1, ?quote2 .
    ?quote1 ex:offeredBy ?bookmaker1 ;
            ex:impliesExpectation/ex:favouriteOutcome ?favourite1 .
    ?quote2 ex:offeredBy ?bookmaker2 ;
            ex:impliesExpectation/ex:favouriteOutcome ?favourite2 .
    FILTER EXISTS { ?quote1 ex:isClosing true }
    FILTER NOT EXISTS { ?bookmaker1 ex:isAggregate true }
    FILTER EXISTS { ?quote2 ex:isClosing true }
    FILTER NOT EXISTS { ?bookmaker2 ex:isAggregate true }
    FILTER(STR(?bookmaker1) < STR(?bookmaker2) && ?favourite1 != ?favourite2)
}
ORDER BY ?match ?bookmaker1 ?bookmaker2
""",
    6: """
SELECT DISTINCT ?match ?team ?player ?name ?value ?probability WHERE {
""" + WINNER + WIN_PROBABILITY + """
    ?match ex:matchDate ?date ; ex:hasAppearance ?appearance .
    ?appearance ex:forTeam ?winner ; ex:byPlayer ?player .
    ?player ex:playerName ?name ; ex:hasMarketValue ?record .
    ?record ex:valueDate ?valuedOn ; ex:marketValueEUR ?value .
    FILTER(?valuedOn <= ?date && ?value < 15000000)
    FILTER NOT EXISTS {
        ?player ex:hasMarketValue/ex:valueDate ?newer .
        FILTER(?valuedOn < ?newer && ?newer <= ?date)
    }
}
ORDER BY ?match ?player
""",
    7: """
SELECT DISTINCT ?team ?firstMatch ?returnMatch WHERE {
    ?firstMatch ex:inLeague ?league ; ex:inSeason ?season ; ex:matchDate ?firstDate ;
                ex:homeTeam ?home ; ex:awayTeam ?away ; ex:hasOutcome ?firstOutcome .
    ?returnMatch ex:inLeague ?league ; ex:inSeason ?season ; ex:matchDate ?returnDate ;
                 ex:homeTeam ?away ; ex:awayTeam ?home ; ex:hasOutcome ?returnOutcome ;
                 ex:consensusExpectation/ex:favouriteOutcome ?favourite .
    FILTER(?firstDate < ?returnDate)
    FILTER(?firstOutcome = ?returnOutcome && ?firstOutcome IN (ex:HomeWin, ex:AwayWin))
    FILTER((?firstOutcome = ex:HomeWin && ?favourite = ex:AwayWin) ||
           (?firstOutcome = ex:AwayWin && ?favourite = ex:HomeWin))
    BIND(IF(?firstOutcome = ex:HomeWin, ?home, ?away) AS ?loser)
    ?loser ex:teamName ?team .
}
ORDER BY ?returnMatch
""",
    8: """
SELECT ?club ?team (?highSum / ?highMatches AS ?meanHighBrier)
       (?otherSum / ?otherMatches AS ?meanOtherBrier) ?highMatches ?otherMatches
WHERE {
    {
        SELECT ?club
               (SUM(IF(?high, ?error, 0)) AS ?highSum)
               (SUM(IF(?high, 0, ?error)) AS ?otherSum)
               (SUM(IF(?high, 1, 0)) AS ?highMatches)
               (SUM(IF(?high, 0, 1)) AS ?otherMatches)
        WHERE {
            {
                SELECT DISTINCT ?match ?club ?high ?error WHERE {
                    ?match (ex:homeContext|ex:awayContext) ?context .
                    ?context ex:contextTeam ?club ; ex:startersChanged ?changes ; ex:restDays ?rest .
""" + BRIER + """
                    BIND((?changes >= 4 && ?rest <= 3) AS ?high)
                }
            }
        }
        GROUP BY ?club
    }
    ?club ex:teamName ?team .
    FILTER(?highMatches > 0 && ?otherMatches > 0 &&
           ?highSum * ?otherMatches > ?otherSum * ?highMatches)
}
ORDER BY DESC(?meanHighBrier - ?meanOtherBrier) ?club
""",
}


def print_table(graph, result):
    headers = [str(name) for name in result.vars]
    rows = []
    for row in result:
        cells = []
        for value in row:
            if isinstance(value, URIRef):
                cells.append(graph.qname(value))
            elif isinstance(value, Literal) and isinstance(value.value, Decimal):
                cells.append(format(value.value, ".4f").rstrip("0").rstrip("."))
            else:
                cells.append(str(value))
        rows.append(cells)

    if not rows:
        print("Совпадений нет.")
        return

    widths = [max(map(len, column)) for column in zip(headers, *rows)]
    if sys.stdout.isatty() and sum(widths) + 3 * (len(widths) - 1) > get_terminal_size().columns:
        label_width = max(map(len, headers))
        for cells in rows:
            print()
            for header, cell in zip(headers, cells):
                print(f"{header:<{label_width}}  {cell}")
        return

    for index, cells in enumerate([headers, *rows]):
        print(" | ".join(cell.ljust(width) for cell, width in zip(cells, widths)).rstrip())
        if index == 0:
            print("-+-".join("-" * width for width in widths))


if __name__ == "__main__":
    graph = load_graph()
    print(f"Загружено RDF-троек: {len(graph)}")
    questions = (ROOT / "questions.txt").read_text(encoding="utf-8").splitlines()
    for question in filter(None, questions):
        number = int(question.split(".", 1)[0])
        print(f"\n{question}")
        print_table(graph, graph.query(PREFIX + QUERIES[number]))
