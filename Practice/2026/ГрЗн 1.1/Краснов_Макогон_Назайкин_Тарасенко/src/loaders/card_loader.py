
from src.parsers.royale_track_parser import RoyaleTrackParser
from src.parsers.deckshop_parser import DeckShopParser
from src.ontology.ontology_manager import OntologyManager


class CardLoader:

    def __init__(self):
        self.card_parser = RoyaleTrackParser()
        self.role_parser = DeckShopParser()
        self.ontology = OntologyManager()

    def load(self):
        cards = self.card_parser.parse_cards()

        for card, statistics in cards:
            self.ontology.add_card(card, statistics)

        print("Загружено карт:", len(cards))

        roles = self.role_parser.parse_roles()

        loaded, not_found = self.ontology.add_card_roles(roles)

        print("Карт с назначенными ролями:", loaded)

        if not_found:
            print("Карты, не найденные в онтологии:")
            for name in not_found:
                print("-", name)

        self.ontology.save()

        print("Всего троек в онтологии:", len(self.ontology.graph))
        print("Онтология сохранена.")
