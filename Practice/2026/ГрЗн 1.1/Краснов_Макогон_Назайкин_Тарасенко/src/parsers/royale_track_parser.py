import re
import requests
from bs4 import BeautifulSoup

from src.models.card import Card
from src.models.card_statistic import CardStatistic


class RoyaleTrackParser:

    URL = "https://royaletrack.com/en/cards"

    def parse_cards(self):
        response = requests.get(
            self.URL,
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=30
        )
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")

        cards = []

        for item in soup.select('a[href^="/en/cards/"]'):
            name_element = item.select_one("p.font-extrabold")
            info_element = item.select_one("p.text-xs.text-dim")
            stats_element = item.select_one("p.mt-1")

            if not name_element or not info_element or not stats_element:
                continue

            name = name_element.get_text(strip=True)
            info = info_element.get_text(" ", strip=True)

            elixir_match = re.search(r"(\d+)\s+Elixir", info)

            if not elixir_match:
                continue

            elixir_cost = int(elixir_match.group(1))

            percentages = stats_element.select("span")

            if len(percentages) < 2:
                continue

            win_rate = float(
                percentages[0].get_text(strip=True).replace("%", "").strip()
            )

            usage_rate = float(
                percentages[1].get_text(strip=True)
                .replace("%", "")
                .replace("·", "")
                .strip()
            )

            card = Card(
                name=name,
                elixir_cost=elixir_cost
            )

            statistics = CardStatistic(
                win_rate=win_rate,
                usage_rate=usage_rate
            )

            cards.append((card, statistics))

        return cards
