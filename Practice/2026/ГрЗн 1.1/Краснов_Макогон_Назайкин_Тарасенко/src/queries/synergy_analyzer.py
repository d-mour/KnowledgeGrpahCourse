
from itertools import combinations
from collections import defaultdict


class SynergyAnalyzer:

    def analyze(self, decks):
        pairs = defaultdict(lambda: {
            "appearances": 0,
            "wins": 0,
            "losses": 0,
            "decks": 0
        })

        card_appearances = defaultdict(int)

        for deck in decks:
            appearances = deck["appearances"]

            unique_cards = sorted(set(deck["cards"]))

            for card in unique_cards:
                card_appearances[card] += appearances

            for card1, card2 in combinations(unique_cards, 2):
                stats = pairs[(card1, card2)]

                stats["appearances"] += appearances
                stats["wins"] += deck["wins"]
                stats["losses"] += deck["losses"]
                stats["decks"] += 1

        result = []

        for (card1, card2), stats in pairs.items():

            card1_count = card_appearances[card1]
            card2_count = card_appearances[card2]

            union = (
                card1_count
                + card2_count
                - stats["appearances"]
            )

            synergy_score = (
                stats["appearances"] / union
                if union else 0
            )

            total_games = stats["wins"] + stats["losses"]

            win_rate = (
                stats["wins"] / total_games * 100
                if total_games else 0
            )

            result.append({
                "cards": (card1, card2),
                "appearances": stats["appearances"],
                "decks": stats["decks"],
                "win_rate": win_rate,
                "synergy_score": synergy_score
            })

        return sorted(
            result,
            key=lambda item: item["synergy_score"],
            reverse=True
        )
