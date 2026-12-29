#!/usr/bin/env python3
"""Expand the existing football ontology with reusable derived relationships.

Usage:
    python materialize_football_views.py football_ontology_hierarchy.ttl football_ontology_optimized.ttl

Keeps all original RDF triples and builds the additional links for every match.
A plain SPARQL engine can then use these links without OWL reasoning or UNION/IF.
"""

import argparse
from pathlib import Path
import re
from rdflib import Graph, Namespace, Literal
from rdflib.compare import isomorphic
from rdflib.namespace import OWL, RDF, RDFS, XSD

EX = Namespace("http://example.org/footballkg#")
ONTOLOGY = "http://example.org/footballkg"

# New properties are domain-level derived facts, not SPARQL-question-specific flags.
SCHEMA = """
@prefix ex:   <http://example.org/footballkg#> .
@prefix owl:  <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .

# These links are materialized from homeTeam/awayTeam and hasOutcome.
# A draw has neither a winning nor a losing team.
ex:winningTeam a owl:ObjectProperty, owl:FunctionalProperty ;
    rdfs:domain ex:Match ; rdfs:range ex:Team ;
    rdfs:label "winning team"@en, "команда-победитель"@ru ;
    rdfs:comment "Производная связь: homeTeam при HomeWin, awayTeam при AwayWin; не задаётся для ничьей. Заполняется при загрузке данных."@ru ;
    owl:propertyDisjointWith ex:losingTeam .

ex:losingTeam a owl:ObjectProperty, owl:FunctionalProperty ;
    rdfs:domain ex:Match ; rdfs:range ex:Team ;
    rdfs:label "losing team"@en, "проигравшая команда"@ru ;
    rdfs:comment "Производная связь: awayTeam при HomeWin, homeTeam при AwayWin; не задаётся для ничьей."@ru .

# These are projections of the existing two team contexts in a match.
# No favouriteContext is assigned if the consensus favours a draw.
ex:favouriteContext a owl:ObjectProperty, owl:FunctionalProperty ;
    rdfs:subPropertyOf ex:hasPreMatchContext ;
    rdfs:domain ex:Match ; rdfs:range ex:PreMatchContext ;
    rdfs:label "favourite team context"@en, "контекст команды-фаворита"@ru ;
    rdfs:comment "Производная связь на homeContext при consensus favouriteOutcome=HomeWin или awayContext при AwayWin. Для Draw отсутствует."@ru .

ex:opponentContext a owl:ObjectProperty, owl:FunctionalProperty,
        owl:SymmetricProperty, owl:IrreflexiveProperty ;
    rdfs:domain ex:PreMatchContext ; rdfs:range ex:PreMatchContext ;
    rdfs:label "opponent context"@en, "контекст соперника"@ru ;
    rdfs:comment "Связывает две стороны одного матча. При материализации создаются обе направленные связи."@ru .

# Only the discrepancy measured against the match's consensus, not an arbitrary quote.
ex:consensusDiscrepancy a owl:ObjectProperty, owl:FunctionalProperty ;
    rdfs:subPropertyOf ex:hasDiscrepancy ;
    rdfs:domain ex:Match ; rdfs:range ex:Discrepancy ;
    rdfs:label "consensus discrepancy"@en, "ошибка консенсусного прогноза"@ru ;
    rdfs:comment "Производное под-свойство hasDiscrepancy, если discrepancy/measuredAgainst совпадает с consensusExpectation матча."@ru .

# Match-wide outcome-relative shots complement the original home/away data.
ex:winnerShotsOnTarget a owl:DatatypeProperty, owl:FunctionalProperty ;
    rdfs:domain ex:Match ; rdfs:range xsd:nonNegativeInteger ;
    rdfs:label "winner shots on target"@en, "удары победителя в створ"@ru ;
    rdfs:comment "Производная статистика: homeShotsOnTarget при HomeWin, awayShotsOnTarget при AwayWin."@ru .

ex:loserShotsOnTarget a owl:DatatypeProperty, owl:FunctionalProperty ;
    rdfs:domain ex:Match ; rdfs:range xsd:nonNegativeInteger ;
    rdfs:label "loser shots on target"@en, "удары проигравшего в створ"@ru ;
    rdfs:comment "Производная статистика: awayShotsOnTarget при HomeWin, homeShotsOnTarget при AwayWin."@ru .
"""


def enrich_graph(graph: Graph) -> tuple[Graph, dict[str, int]]:
    graph.parse(data=SCHEMA, format="turtle")
    graph.set((graph.resource(ONTOLOGY).identifier, OWL.versionInfo, Literal("2.3")))
    graph.add((graph.resource(ONTOLOGY).identifier, RDFS.comment,
               Literal("Версия 2.3: материализованные отношения для компактных и декларативных SPARQL-запросов; базовые отношения сохранены.", lang="ru")))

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


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path, help="Original .ttl file")
    ap.add_argument("destination", type=Path, help="New enriched .ttl file")
    args = ap.parse_args()
    if args.source.resolve() == args.destination.resolve():
        ap.error("Destination must differ from source to keep the original safe")
    # Preserve the source's extensive explanatory # comments and section order.
    source_text = args.source.read_text(encoding="utf-8")
    marker = "# === MATERIALIZED FOOTBALL RELATIONSHIPS (v2.3) ==="
    if marker in source_text:
        ap.error("Source is already optimized; use the original TTL as input")
    graph = Graph()
    graph.parse(data=source_text, format="turtle")
    existing_triples = set(graph)
    before = len(graph)
    graph, counts = enrich_graph(graph)
    schema_graph = Graph().parse(data=SCHEMA, format="turtle")

    # Schema is appended as readable Turtle; separately append only new data triples.
    derived_triples = sorted(
        (t for t in graph if t not in existing_triples and t not in schema_graph
         and t[1] != OWL.versionInfo),
        key=lambda t: tuple(str(x) for x in t)
    )
    updated_text, n = re.subn(r'(owl:versionInfo\s+")[^"]+(")', r'\g<1>2.3\g<2>',
                              source_text, count=1)
    if n == 0:
        updated_text = source_text
    derived_text = "\n".join(" ".join(term.n3(graph.namespace_manager) for term in t) + " ."
                             for t in derived_triples)
    content = (updated_text.rstrip() + "\n\n" + marker + "\n"
               + "# Схема новых свойств и правила их значения.\n"
               + SCHEMA + "\n# Явно материализованные RDF-факты, доступные без OWL reasoner.\n"
               + derived_text + "\n")
    args.destination.write_text(content, encoding="utf-8")
    # Ensure output is actually valid Turtle and contains exactly the enriched graph.
    reparsed = Graph().parse(args.destination, format="turtle")
    if not isomorphic(reparsed, graph):
        raise RuntimeError("Written ontology differs from derived RDF graph")
    print(f"RDF triples: {before} -> {len(reparsed)}")
    print(f"Materialized: {counts}")
    print(f"Created: {args.destination}")

if __name__ == "__main__":
    main()
