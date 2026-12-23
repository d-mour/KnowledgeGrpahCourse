
from pathlib import Path

from rdflib import (
    Graph, Namespace, Literal, RDF, OWL, XSD, RDFS
)

from src.models.card import Card
from src.models.card_statistic import CardStatistic


class OntologyManager:

    CR = Namespace(
        "http://www.semanticweb.org/алексей/ontologies/2026/9/ClashRoyaleKnowledgeGraph#"
    )

    def __init__(self):
        self.graph = Graph()

        self.input_path = Path("data/Graph.rdf")
        self.output_path = Path("data/updated_graph.ttl")

        if self.output_path.exists():
            self.graph.parse(self.output_path, format="turtle")
        else:
            self.graph.parse(self.input_path, format="xml")

        self.graph.bind("cr", self.CR)

    @staticmethod
    def _make_id(name):
        return "".join(
            char if char.isalnum() else "_"
            for char in name
        )

    def add_card(self, card: Card, statistics: CardStatistic):
        card_id = self.CR[self._make_id(card.name)]

        self.graph.add((card_id, RDF.type, OWL.NamedIndividual))
        self.graph.add((card_id, RDF.type, self.CR.Card))

        self.graph.remove((card_id, self.CR.name, None))
        self.graph.add((
            card_id,
            self.CR.name,
            Literal(card.name, datatype=XSD.string)
        ))

        self.graph.remove((card_id, self.CR.elixirCost, None))
        self.graph.add((
            card_id,
            self.CR.elixirCost,
            Literal(card.elixir_cost, datatype=XSD.integer)
        ))

        old_statistics = list(
            self.graph.objects(card_id, self.CR.hasCardStatistic)
        )

        self.graph.remove((card_id, self.CR.hasCardStatistic, None))

        for old_stat in old_statistics:
            self.graph.remove((old_stat, None, None))
            self.graph.remove((None, None, old_stat))

        stat_id = self.CR[
            "CardStat_" + self._make_id(card.name)
        ]

        self.graph.add((stat_id, RDF.type, OWL.NamedIndividual))
        self.graph.add((stat_id, RDF.type, self.CR.CardStatistic))

        self.graph.add((
            stat_id,
            self.CR.cardWinRate,
            Literal(statistics.win_rate, datatype=XSD.decimal)
        ))

        self.graph.add((
            stat_id,
            self.CR.cardUsageRate,
            Literal(statistics.usage_rate, datatype=XSD.decimal)
        ))

        self.graph.add((
            card_id,
            self.CR.hasCardStatistic,
            stat_id
        ))

    def add_card_roles(self, roles):
        source = self.CR.DeckShop

        self.graph.add((source, RDF.type, OWL.NamedIndividual))
        self.graph.add((source, RDF.type, self.CR.DataSource))

        self.graph.remove((source, self.CR.url, None))
        self.graph.add((
            source,
            self.CR.url,
            Literal(
                "https://www.deckshop.pro/deck-builder/clan-wars/cards",
                datatype=XSD.anyURI
            )
        ))

        loaded = 0
        not_found = []

        for card_name, role_names in roles.items():

            card = None

            for candidate in self.graph.subjects(
                RDF.type, self.CR.Card
            ):
                name = self.graph.value(candidate, self.CR.name)

                if name and str(name).casefold() == card_name.casefold():
                    card = candidate
                    break

            if card is None:
                not_found.append(card_name)
                continue

            self.graph.remove((card, self.CR.hasRole, None))

            for role_name in role_names:
                role_id = self.CR[
                    "CardRole_" + self._make_id(role_name)
                ]

                self.graph.add((
                    role_id, RDF.type, OWL.NamedIndividual
                ))

                self.graph.add((
                    role_id, RDF.type, self.CR.CardRole
                ))

                self.graph.add((
                    role_id,
                    RDFS.label,
                    Literal(role_name, lang="en")
                ))

                self.graph.add((
                    card,
                    self.CR.hasRole,
                    role_id
                ))

                self.graph.add((
                    role_id,
                    self.CR.describedBy,
                    source
                ))

            loaded += 1

        return loaded, not_found

    def add_synergies(self, synergies):
        old_synergies = list(
            self.graph.subjects(
                RDF.type, self.CR.CardSynergy
            )
        )

        for synergy in old_synergies:
            self.graph.remove((synergy, None, None))
            self.graph.remove((None, None, synergy))

        card_uris = {}

        for card_uri, name in self.graph.subject_objects(self.CR.name):
            card_uris[str(name).casefold()] = card_uri

        added = 0
        not_found = set()

        for item in synergies:

            if item["decks"] < 2:
                continue

            card1, card2 = item["cards"]

            uri1 = card_uris.get(card1.casefold())
            uri2 = card_uris.get(card2.casefold())

            if uri1 is None or uri2 is None:
                if uri1 is None:
                    not_found.add(card1)
                if uri2 is None:
                    not_found.add(card2)
                continue

            synergy_id = self._make_id(
                f"Synergy_{card1}_{card2}"
            )

            synergy_uri = self.CR[synergy_id]

            self.graph.add((
                synergy_uri,
                RDF.type,
                self.CR.CardSynergy
            ))

            self.graph.add((
                synergy_uri,
                RDFS.label,
                Literal(f"{card1} + {card2}")
            ))

            self.graph.add((
                synergy_uri,
                self.CR.involvesCard,
                uri1
            ))

            self.graph.add((
                synergy_uri,
                self.CR.involvesCard,
                uri2
            ))

            self.graph.add((
                synergy_uri,
                self.CR.synergyScore,
                Literal(
                    item["synergy_score"],
                    datatype=XSD.decimal
                )
            ))

            added += 1

        print("Добавлено синергий:", added)

        if not_found:
            print("Не найдены карты:")
            for name in sorted(not_found):
                print("-", name)

        return added

    def add_decks(self, decks):

        card_uris = {
            str(name).casefold(): uri
            for uri, name in self.graph.subject_objects(self.CR.name)
        }

        old_decks = [
            deck_uri
            for deck_uri in self.graph.subjects(
                RDF.type, self.CR.Deck
            )
            if "DeckBeacon_" in str(deck_uri)
        ]

        for deck_uri in old_decks:
            old_stats = list(
                self.graph.objects(
                    deck_uri, self.CR.hasDeckStatistic
                )
            )

            self.graph.remove((deck_uri, None, None))
            self.graph.remove((None, None, deck_uri))

            for stat in old_stats:
                self.graph.remove((stat, None, None))
                self.graph.remove((None, None, stat))

        total_appearances = sum(
            int(deck.get("appearances", 0))
            for deck in decks
        )

        added = 0
        skipped = 0
        not_found = set()

        for index, deck in enumerate(decks, start=1):
            deck_cards = []

            for card_name in deck["cards"]:
                card_uri = card_uris.get(card_name.casefold())

                if card_uri is None:
                    not_found.add(card_name)
                else:
                    deck_cards.append(card_uri)

            if len(set(deck_cards)) != 8:
                skipped += 1
                continue

            deck_uri = self.CR[f"DeckBeacon_{index:03d}"]

            self.graph.add((
                deck_uri,
                RDF.type,
                OWL.NamedIndividual
            ))

            self.graph.add((
                deck_uri,
                RDF.type,
                self.CR.Deck
            ))

            self.graph.add((
                deck_uri,
                RDFS.label,
                Literal(deck.get("name", f"Deck {index}"))
            ))

            for card_uri in deck_cards:
                self.graph.add((
                    deck_uri,
                    self.CR.contains,
                    card_uri
                ))

            appearances = int(deck.get("appearances", 0))
            wins = int(deck.get("wins", 0))
            losses = int(deck.get("losses", 0))

            total_games = wins + losses

            win_rate = (
                wins / total_games * 100
                if total_games else 0
            )

            usage_rate = (
                appearances / total_appearances * 100
                if total_appearances else 0
            )

            stat_uri = self.CR[f"DeckStat_{index:03d}"]

            self.graph.add((
                stat_uri,
                RDF.type,
                OWL.NamedIndividual
            ))

            self.graph.add((
                stat_uri,
                RDF.type,
                self.CR.DeckStatistic
            ))

            self.graph.add((
                stat_uri,
                self.CR.deckWinRate,
                Literal(win_rate, datatype=XSD.decimal)
            ))

            self.graph.add((
                stat_uri,
                self.CR.deckUsageRate,
                Literal(usage_rate, datatype=XSD.decimal)
            ))

            self.graph.add((
                deck_uri,
                self.CR.hasDeckStatistic,
                stat_uri
            ))

            added += 1

        print("Загружено колод в онтологию:", added)
        print("Пропущено колод:", skipped)

        if not_found:
            print("Не найдены карты:")
            for name in sorted(not_found):
                print("-", name)

        return added

    def save(self):
        self.output_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        self.graph.serialize(
            destination=str(self.output_path),
            format="turtle"
        )

        print("Онтология сохранена.")
