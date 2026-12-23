import re
import requests


class DeckBeaconParser:
    URL = "https://www.deckbeacon.app/decks"

    def parse_decks(self):
        response = requests.get(
            self.URL,
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=30
        )
        response.raise_for_status()

        html = response.text

        cards = {}

        card_pattern = re.compile(
            r'\\"id\\":(\d+),\\"name\\":\\"([^"]+)\\"'
        )

        for match in card_pattern.finditer(html):
            card_id = int(match.group(1))
            card_name = match.group(2)
            cards[card_id] = card_name

        # Получаем данные колод
        deck_pattern = re.compile(
            r'\\"displayName\\":\\"([^"]+)\\"'
            r'.*?\\"cardIds\\":\[(.*?)\]'
            r'.*?\\"appearances\\":(\d+)'
            r'.*?\\"wins\\":(\d+)'
            r'.*?\\"losses\\":(\d+)',
            re.DOTALL
        )

        decks = []

        for match in deck_pattern.finditer(html):
            card_ids = [
                int(card_id)
                for card_id in re.findall(r'\d+', match.group(2))
            ]

            deck_cards = [
                cards.get(card_id, f"Unknown ({card_id})")
                for card_id in card_ids
            ]

            deck = {
                "name": match.group(1),
                "cards": deck_cards,
                "appearances": int(match.group(3)),
                "wins": int(match.group(4)),
                "losses": int(match.group(5))
            }

            decks.append(deck)

        return decks
