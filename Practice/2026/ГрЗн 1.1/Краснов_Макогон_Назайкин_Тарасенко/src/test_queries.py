
from rdflib import RDF

from ontology.ontology_manager import OntologyManager
from queries.card_queries import CardQueries


ontology = OntologyManager()
queries = CardQueries(ontology)


def print_table(headers, rows):
    print("\n" + " | ".join(headers))
    print("-" * 75)

    for row in rows:
        print(" | ".join(str(value) for value in row))


# 1. Общая информация об онтологии
print("ИНФОРМАЦИЯ ОБ ОНТОЛОГИИ")

print("Всего триплетов:", len(ontology.graph))

print(
    "Карт:",
    len(list(ontology.graph.subjects(RDF.type, ontology.CR.Card)))
)

print(
    "Ролей:",
    len(list(ontology.graph.subjects(RDF.type, ontology.CR.CardRole)))
)

print(
    "Синергий:",
    len(list(ontology.graph.subjects(RDF.type, ontology.CR.CardSynergy)))
)


# 2. Первые 10 карт по популярности
print("\n1. ПОПУЛЯРНЫЕ КАРТЫ")

rows = [
    (row.name, row.elixir, row.winRate, row.usageRate)
    for row in queries.get_all_cards()
][:10]

print_table(
    ["Карта", "Эликсир", "Win Rate", "Usage Rate"],
    rows
)


# 3. Поиск конкретной карты
print("\n2. ПОИСК КАРТЫ: HOG RIDER")

rows = [
    (row.name, row.elixir, row.winRate, row.usageRate)
    for row in queries.get_card_by_name("Hog Rider")
]

print_table(
    ["Карта", "Эликсир", "Win Rate", "Usage Rate"],
    rows
)


# 4. Поиск карт по роли
print("\n3. КАРТЫ РОЛИ: WIN CONDITIONS")

rows = [
    (row.name,)
    for row in queries.get_cards_by_role("Win conditions")
]

print_table(["Карта"], rows)


# 5. Поиск синергий конкретной карты
print("\n4. СИНЕРГИИ HOG RIDER")

rows = [
    (row.otherCardName, round(float(row.score), 4))
    for row in queries.get_synergies_for_card("Hog Rider")
][:10]

print_table(
    ["Связанная карта", "Synergy Score"],
    rows
)


# 6. Топ-10 синергий
print("\n5. ТОП-10 СИНЕРГИЙ")

rows = [
    (
        row.card1Name,
        row.card2Name,
        round(float(row.score), 4)
    )
    for row in queries.get_top_synergies(10)
]

print_table(
    ["Карта 1", "Карта 2", "Synergy Score"],
    rows
)


# 7. Топ-10 карт по Win Rate
print("\n6. ТОП-10 КАРТ ПО WIN RATE")

rows = [
    (
        row.name,
        round(float(row.winRate), 2),
        round(float(row.usageRate), 2)
    )
    for row in queries.get_top_cards_by_win_rate(10)
]

print_table(
    ["Карта", "Win Rate", "Usage Rate"],
    rows
)

# 8. Поиск колод по карте
print("\n7. КОЛОДЫ С HOG RIDER")

rows = [
    (row.deckName,)
    for row in queries.get_decks_by_card("Hog Rider")
]

print_table(["Название колоды"], rows)

print("Найдено колод:", len(rows))