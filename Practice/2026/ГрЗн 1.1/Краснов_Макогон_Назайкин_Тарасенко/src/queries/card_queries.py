from rdflib import Literal

from src.ontology.ontology_manager import OntologyManager


class CardQueries:

    PREFIX = """
    PREFIX cr: <http://www.semanticweb.org/алексей/ontologies/2026/9/ClashRoyaleKnowledgeGraph#>
    PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
    """

    def __init__(self, ontology: OntologyManager):
        self.graph = ontology.graph

    def get_all_cards(self):
        query = self.PREFIX + """
        SELECT ?name ?elixir ?winRate ?usageRate
        WHERE {
            ?card a cr:Card ;
                  cr:name ?name ;
                  cr:elixirCost ?elixir ;
                  cr:hasCardStatistic ?stat .
            ?stat cr:cardWinRate ?winRate ;
                  cr:cardUsageRate ?usageRate .
        }
        ORDER BY DESC(?usageRate)
        """
        return self.graph.query(query)

    def get_card_by_name(self, card_name):
        query = self.PREFIX + """
        SELECT ?name ?elixir ?winRate ?usageRate
        WHERE {
            ?card a cr:Card ;
                  cr:name ?name ;
                  cr:elixirCost ?elixir ;
                  cr:hasCardStatistic ?stat .
            ?stat cr:cardWinRate ?winRate ;
                  cr:cardUsageRate ?usageRate .
            FILTER(LCASE(STR(?name)) = LCASE(STR(?searchName)))
        }
        """
        return self.graph.query(
            query,
            initBindings={"searchName": Literal(card_name)}
        )

    def get_cards_by_elixir(self, min_elixir, max_elixir):
        query = self.PREFIX + """
        SELECT ?name ?elixir
        WHERE {
            ?card a cr:Card ;
                  cr:name ?name ;
                  cr:elixirCost ?elixir .
            FILTER(?elixir >= ?minimum && ?elixir <= ?maximum)
        }
        ORDER BY ?elixir ?name
        """
        return self.graph.query(
            query,
            initBindings={
                "minimum": Literal(min_elixir),
                "maximum": Literal(max_elixir)
            }
        )

    def get_card_roles(self, card_name):
        query = self.PREFIX + """
        SELECT ?role
        WHERE {
            ?card cr:name ?name ;
                  cr:hasRole ?roleURI .
            ?roleURI rdfs:label ?role .
            FILTER(LCASE(STR(?name)) = LCASE(STR(?searchName)))
        }
        """
        return self.graph.query(
            query,
            initBindings={"searchName": Literal(card_name)}
        )

    def get_cards_by_role(self, role_name):
        query = self.PREFIX + """
        SELECT ?name
        WHERE {
            ?card a cr:Card ;
                  cr:name ?name ;
                  cr:hasRole ?roleURI .
            ?roleURI rdfs:label ?role .
            FILTER(LCASE(STR(?role)) = LCASE(STR(?searchRole)))
        }
        ORDER BY ?name
        """
        return self.graph.query(
            query,
            initBindings={"searchRole": Literal(role_name)}
        )

    def get_synergies_for_card(self, card_name):
        query = self.PREFIX + """
        SELECT ?otherCardName ?score
        WHERE {
            ?synergy a cr:CardSynergy ;
                     cr:involvesCard ?card ;
                     cr:involvesCard ?otherCard ;
                     cr:synergyScore ?score .
            ?card cr:name ?name .
            ?otherCard cr:name ?otherCardName .
            FILTER(?card != ?otherCard)
            FILTER(LCASE(STR(?name)) = LCASE(STR(?searchName)))
        }
        ORDER BY DESC(?score)
        """
        return self.graph.query(
            query,
            initBindings={"searchName": Literal(card_name)}
        )

    def get_top_synergies(self, limit=10):
        limit = max(1, int(limit))

        query = self.PREFIX + f"""
        SELECT ?card1Name ?card2Name ?score
        WHERE {{
            ?synergy a cr:CardSynergy ;
                     cr:involvesCard ?card1 ;
                     cr:involvesCard ?card2 ;
                     cr:synergyScore ?score .
            ?card1 cr:name ?card1Name .
            ?card2 cr:name ?card2Name .
            FILTER(STR(?card1) < STR(?card2))
        }}
        ORDER BY DESC(?score)
        LIMIT {limit}
        """
        return self.graph.query(query)

    def get_top_cards_by_win_rate(self, limit=10):
        limit = max(1, int(limit))

        query = self.PREFIX + f"""
        SELECT ?name ?winRate ?usageRate
        WHERE {{
            ?card a cr:Card ;
                  cr:name ?name ;
                  cr:hasCardStatistic ?stat .
            ?stat cr:cardWinRate ?winRate ;
                  cr:cardUsageRate ?usageRate .
        }}
        ORDER BY DESC(?winRate)
        LIMIT {limit}
        """
        return self.graph.query(query)

    def compare_cards(self, card1, card2):
        query = self.PREFIX + """
        SELECT ?name ?elixir ?winRate ?usageRate
        WHERE {
            ?card cr:name ?name ;
                  cr:elixirCost ?elixir ;
                  cr:hasCardStatistic ?stat .
            ?stat cr:cardWinRate ?winRate ;
                  cr:cardUsageRate ?usageRate .
            FILTER(
                LCASE(STR(?name)) = LCASE(STR(?first))
                ||
                LCASE(STR(?name)) = LCASE(STR(?second))
            )
        }
        """
        return self.graph.query(
            query,
            initBindings={
                "first": Literal(card1),
                "second": Literal(card2)
            }
        )

    def get_cards_with_same_roles(self, card_name):
        query = self.PREFIX + """
        SELECT DISTINCT ?otherName ?role
        WHERE {
            ?selected cr:name ?selectedName ;
                      cr:hasRole ?roleURI .
            ?roleURI rdfs:label ?role .

            ?other cr:name ?otherName ;
                   cr:hasRole ?roleURI .

            FILTER(
                LCASE(STR(?selectedName)) =
                LCASE(STR(?searchName))
            )
            FILTER(?selected != ?other)
        }
        ORDER BY ?role ?otherName
        """
        return self.graph.query(
            query,
            initBindings={"searchName": Literal(card_name)}
        )
