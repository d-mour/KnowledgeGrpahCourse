from rdflib import RDF, RDFS

import io
from contextlib import redirect_stdout
from loaders.card_loader import CardLoader
from ontology.ontology_manager import OntologyManager
from parsers.deckbeacon_parser import DeckBeaconParser
from queries.deck_recommender import DeckRecommender
from queries.synergy_analyzer import SynergyAnalyzer


def find_card(ontology, name):
    for card in ontology.graph.subjects(
        RDF.type, ontology.CR.Card
    ):
        card_name = ontology.graph.value(card, ontology.CR.name)

        if card_name and str(card_name).casefold() == name.casefold():
            return card

    return None


def get_card_roles(ontology, card):
    return [
        str(ontology.graph.value(role, RDFS.label))
        for role in ontology.graph.objects(
            card, ontology.CR.hasRole
        )
    ]


def print_table(headers, rows):
    print("\n" + " | ".join(headers))
    print("-" * 90)

    for row in rows:
        print(" | ".join(str(value) for value in row))


def show_card(ontology):
    name = input("Название карты: ").strip()
    card = find_card(ontology, name)

    if card is None:
        print("Карта не найдена.")
        return

    graph = ontology.graph
    cr = ontology.CR

    elixir = graph.value(card, cr.elixirCost)
    stat = graph.value(card, cr.hasCardStatistic)

    win_rate = graph.value(stat, cr.cardWinRate) if stat else None
    usage_rate = graph.value(stat, cr.cardUsageRate) if stat else None

    roles = get_card_roles(ontology, card)

    print_table(
        ["Карта", "Эликсир", "Win Rate", "Usage Rate", "Роли"],
        [(
            name,
            elixir,
            win_rate,
            usage_rate,
            ", ".join(roles)
        )]
    )


def show_cards_by_elixir(ontology):
    minimum = int(input("Минимальный эликсир: "))
    maximum = int(input("Максимальный эликсир: "))

    results = []

    for card in ontology.graph.subjects(
        RDF.type, ontology.CR.Card
    ):
        name = ontology.graph.value(card, ontology.CR.name)
        elixir = ontology.graph.value(card, ontology.CR.elixirCost)

        if elixir is None:
            continue

        if minimum <= int(elixir) <= maximum:
            roles = get_card_roles(ontology, card)

            results.append((
                str(name),
                int(elixir),
                ", ".join(roles)
            ))

    print_table(["Карта", "Эликсир", "Роли"], results)


def show_same_roles(ontology):
    name = input("Название карты: ").strip()
    card = find_card(ontology, name)

    if card is None:
        print("Карта не найдена.")
        return

    graph = ontology.graph
    cr = ontology.CR

    roles = list(graph.objects(card, cr.hasRole))

    results = []

    for role in roles:
        role_name = graph.value(role, RDFS.label)

        for other_card in graph.subjects(cr.hasRole, role):
            if other_card == card:
                continue

            other_name = graph.value(other_card, cr.name)

            if other_name:
                results.append((str(role_name), str(other_name)))

    print_table(["Общая роль", "Другая карта"], sorted(set(results)))


def show_synergies(ontology):
    name = input("Название карты: ").strip()
    card = find_card(ontology, name)

    if card is None:
        print("Карта не найдена.")
        return

    graph = ontology.graph
    cr = ontology.CR

    results = []

    for synergy in graph.subjects(cr.involvesCard, card):
        score = graph.value(synergy, cr.synergyScore)

        for other_card in graph.objects(synergy, cr.involvesCard):
            if other_card == card:
                continue

            other_name = graph.value(other_card, cr.name)

            if other_name and score is not None:
                results.append((
                    str(other_name),
                    round(float(score), 4)
                ))

    results.sort(key=lambda item: item[1], reverse=True)

    print_table(["Вторая карта", "Synergy Score"], results)


def show_decks_by_card(ontology):
    name = input("Название карты: ").strip()
    card = find_card(ontology, name)

    if card is None:
        print("Карта не найдена.")
        return

    results = []

    for deck in ontology.graph.subjects(
        ontology.CR.contains, card
    ):
        deck_name = ontology.graph.value(deck, RDFS.label)

        if deck_name:
            results.append((str(deck_name),))

    print_table(["Найденная колода"], sorted(set(results)))
    print("Найдено колод:", len(results))



def show_completion(recommender):
    names = input(
        "Введи от 1 до 7 карт через запятую: "
    ).split(",")

    names = [name.strip() for name in names if name.strip()]

    try:
        results = recommender.complete_deck(names)

    except ValueError as error:
        print(error)
        return

    if not results:
        print("Не удалось подобрать карты.")
        return

    print("\nРЕКОМЕНДОВАННЫЕ КАРТЫ")

    print_table(
        ["Карта", "Эликсир", "Синергия", "Win Rate", "Usage Rate"],
        [
            (
                item["name"],
                item["elixir"],
                round(item["synergy"], 4),
                round(item["win_rate"], 2),
                round(item["usage_rate"], 2)
            )
            for item in results
        ]
    )

    print("\nДобавлено карт:", len(results))
    print("Итоговое количество карт:", len(names) + len(results))



def menu(ontology, recommender):
    while True:
        print("\n" + "" * 50)
        print("       Доступные действия       ")
        print(" " * 50)

        print("1. Информация о карте")
        print("2. Поиск карт по стоимости эликсира")
        print("3. Поиск карт с такими же ролями")
        print("4. Поиск синергий")
        print("5. Поиск колод по карте")
        print("6. Дополнение колоды до 8 карт")
        print("7. Топ-10 популярных колод")
        print("8. Посмотреть состав колоды")
        print("0. Выход")

        choice = input("\nВыбери действие: ").strip()

        try:
            if choice == "1":
                show_card(ontology)

            elif choice == "2":
                show_cards_by_elixir(ontology)

            elif choice == "3":
                show_same_roles(ontology)

            elif choice == "4":
                show_synergies(ontology)

            elif choice == "5":
                show_decks_by_card(ontology)

            elif choice == "6":
                show_completion(recommender)

            elif choice == "0":
                print("Завершение работы.")
                break

            elif choice == "7":
                show_top_decks(ontology)

            elif choice == "8":
                show_deck_cards(ontology)

            else:
                print("Неверный пункт меню.")

        except Exception as error:
            print("Ошибка:", error)

def main():

    with redirect_stdout(io.StringIO()):
        CardLoader().load()

        ontology = OntologyManager()

        decks = DeckBeaconParser().parse_decks()
        ontology.add_decks(decks)

        synergies = SynergyAnalyzer().analyze(decks)
        ontology.add_synergies(synergies)

        ontology.save()

    cr = ontology.CR
    graph = ontology.graph

    print("\nИНФОРМАЦИЯ ОБ ОНТОЛОГИИ")

    print("Карт:", len(list(
        graph.subjects(RDF.type, cr.Card)
    )))

    print("Колод:", len(list(
        graph.subjects(RDF.type, cr.Deck)
    )))

    print("Ролей:", len(list(
        graph.subjects(RDF.type, cr.CardRole)
    )))

    print("Синергий:", len(list(
        graph.subjects(RDF.type, cr.CardSynergy)
    )))

    print("Всего троек:", len(graph))

    recommender = DeckRecommender(ontology)

    menu(ontology, recommender)

def show_top_decks(ontology):
    graph = ontology.graph
    cr = ontology.CR

    decks = []

    for deck in graph.subjects(RDF.type, cr.Deck):
        name = graph.value(deck, RDFS.label)

        stat = graph.value(deck, cr.hasDeckStatistic)

        if stat is None:
            continue

        usage = graph.value(stat, cr.deckUsageRate)
        win_rate = graph.value(stat, cr.deckWinRate)

        if usage is None:
            continue

        cards = list(graph.objects(deck, cr.contains))

        decks.append({
            "name": str(name),
            "usage": float(usage),
            "win_rate": float(win_rate) if win_rate else 0,
            "cards": len(cards)
        })

    decks.sort(
        key=lambda item: item["usage"],
        reverse=True
    )

    print_table(
        ["Колода", "Популярность в выборке, %", "Win Rate, %", "Карт"],
        [
            (
                deck["name"],
                round(deck["usage"], 2),
                round(deck["win_rate"], 2),
                deck["cards"]
            )
            for deck in decks[:10]
        ]
    )

def show_deck_cards(ontology):
    name = input("Название колоды: ").strip()

    graph = ontology.graph
    cr = ontology.CR

    deck_uri = None

    for deck in graph.subjects(RDF.type, cr.Deck):
        deck_name = graph.value(deck, RDFS.label)

        if deck_name and str(deck_name).casefold() == name.casefold():
            deck_uri = deck
            break

    if deck_uri is None:
        print("Колода не найдена.")
        return

    results = []

    for card in graph.objects(deck_uri, cr.contains):
        card_name = graph.value(card, cr.name)
        elixir = graph.value(card, cr.elixirCost)

        roles = [
            str(graph.value(role, RDFS.label))
            for role in graph.objects(card, cr.hasRole)
        ]

        results.append((
            str(card_name),
            int(elixir) if elixir is not None else "—",
            ", ".join(roles) if roles else "Не указаны"
        ))

    results.sort(key=lambda item: item[0])

    print("\nСОСТАВ КОЛОДЫ:", name)

    print_table(
        ["Карта", "Эликсир", "Роли"],
        results
    )

    if results:
        average = sum(
            row[1] for row in results
            if isinstance(row[1], int)
        ) / len(results)

        print("Средняя стоимость эликсира:", round(average, 2))
        print("Количество карт:", len(results))


if __name__ == "__main__":
    main()
