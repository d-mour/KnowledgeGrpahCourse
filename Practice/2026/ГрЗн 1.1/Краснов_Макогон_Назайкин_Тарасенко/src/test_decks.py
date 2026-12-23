
from parsers.deckbeacon_parser import DeckBeaconParser
from queries.synergy_analyzer import SynergyAnalyzer

decks = DeckBeaconParser().parse_decks()
synergies = SynergyAnalyzer().analyze(decks)

print("Проанализировано колод:", len(decks))
print("Уникальных пар:", len(synergies))

print("\nТОП-15 СИНЕРГИЙ:\n")

for item in synergies[:15]:
    card1, card2 = item["cards"]

    print(f"{card1} + {card2}")
    print("Появлений:", item["appearances"])
    print("Колода-вариантов:", item["decks"])
    print(f"Win Rate: {item['win_rate']:.2f}%")
    print(f"Synergy Score: {item['synergy_score']:.4f}")
    print()
