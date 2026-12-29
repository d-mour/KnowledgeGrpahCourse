from football_graph import EX

CSV_SOURCE = EX.Src_FootballDataCoUk


def add_market(graph, match_id, quotes):
    for record in quotes:
        code, closing, odds = record.bookmaker, record.closing, record.odds
        mode = "Closing" if closing else "PreClosing"
        quote_id = f"{match_id}_{code}_{mode}"
        bookmaker = graph.facts(EX[f"Bookmaker_{code}"], "Bookmaker", bookmakerName=code,
                                bookmakerCode=code, isAggregate=code in {"Avg", "Max"}, fromSource=CSV_SOURCE)
        quote = graph.facts(EX[f"Quote_{quote_id}"], "OddsQuote", offeredBy=bookmaker, isClosing=closing,
                            oddsHome=odds["HomeWin"], oddsDraw=odds["Draw"], oddsAway=odds["AwayWin"],
                            fromSource=CSV_SOURCE)
        graph.facts(EX[match_id], hasOdds=quote)

        probabilities = record.probabilities
        error = record.discrepancy
        expectation = graph.facts(
            EX[f"Expectation_{quote_id}"], "ConsensusExpectation" if error else "MarketExpectation",
            probHome=probabilities["HomeWin"], probDraw=probabilities["Draw"], probAway=probabilities["AwayWin"],
            overround=record.overround, normalizationMethod="proportional", favouriteOutcome=EX[record.favourite] if record.favourite else None)
        graph.facts(quote, impliesExpectation=expectation)

        if error:
            discrepancy = graph.facts(
                EX[f"Discrepancy_{match_id}"], "Discrepancy", measuredAgainst=expectation,
                probOfActualOutcome=error.probability, brierScore=error.brier, logLoss=error.log_loss,
                upsetThreshold=error.threshold, isUpset=error.is_upset,
                favouriteWon=error.favourite_won)
            graph.facts(expectation, derivedFromQuote=quote)
            graph.facts(EX[match_id], consensusExpectation=expectation, hasDiscrepancy=discrepancy)
