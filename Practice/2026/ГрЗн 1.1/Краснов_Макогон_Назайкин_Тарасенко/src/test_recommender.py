
from ontology.ontology_manager import OntologyManager
from queries.deck_recommender import DeckRecommender


ontology = OntologyManager()
recommender = DeckRecommender(ontology)

cards = [
    "Hog Rider",
    "Firecracker",
    "Earthquake",
    "The Log",
    "Cannon",
    "Skeletons",
    "Ice Spirit"
]

results = recommender.complete_deck(cards)

print("\nРЕКОМЕНДАЦИИ ДЛЯ ДОПОЛНЕНИЯ КОЛОДЫ")
print("-" * 75)

for index, card in enumerate(results, start=1):
    print(
        f"{index}. {card['name']} | "
        f"Синергия: {card['synergy']:.4f} | "
        f"Win Rate: {card['win_rate']:.1f}% | "
        f"Usage Rate: {card['usage_rate']:.1f}% | "
        f"Эликсир: {card['elixir']}"
    )
