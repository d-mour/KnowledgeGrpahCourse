import re
import requests
from bs4 import BeautifulSoup


class DeckShopParser:

    URL = "https://www.deckshop.pro/deck-builder/clan-wars/cards"

    def parse_roles(self):
        response = requests.get(
            self.URL,
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=30
        )
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")

        roles = {}

        sections = soup.select("section.cards-group")

        for section in sections:
            heading = section.select_one("h2 span")

            if not heading:
                continue

            role_name = heading.get_text(strip=True)

            cards = section.select("span.card-tile[title]")

            for card in cards:
                card_name = card["title"]

                roles.setdefault(card_name, []).append(role_name)

        return roles
