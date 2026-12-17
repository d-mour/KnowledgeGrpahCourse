#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from pathlib import Path
import json

from rdflib import Graph, Namespace, Literal, RDFS, RDF


# ============================================================
# 1. Загрузка онтологии
# ============================================================

g = Graph()

path = Path(__file__).with_name("mha.ttl")
g.parse(path, format="turtle")

MHA = Namespace("http://example.org/mha#")

PREFIX = """
PREFIX mha:  <http://example.org/mha#>
PREFIX rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX owl:  <http://www.w3.org/2002/07/owl#>
"""


# ============================================================
# 2. Вспомогательные функции
# ============================================================

def literal(value):
    """Безопасная вставка строки в SPARQL."""
    return json.dumps(value, ensure_ascii=False)

def get_label(uri):
    """Получение английского названия объекта."""
    for label in g.objects(uri, RDFS.label):
        if getattr(label, "language", None) == "en":
            return str(label)

    for label in g.objects(uri, RDFS.label):
        return str(label)

    return str(uri).split("#")[-1]


def find_character(name):
    """Поиск персонажа по английскому имени."""
    target = name.strip().lower()

    for subject, label in g.subject_objects(RDFS.label):
        if (
            str(label).strip().lower() == target
            and getattr(label, "language", None) == "en"
            and (subject, RDF.type, MHA.Character) in g
        ):
            return subject

    return None


def show_result(question, query):
    """Выполнение SPARQL-запроса и вывод результатов."""

    print("\nВОПРОС:", question, flush=True)

    try:
        query = query.strip()

        if not query.upper().startswith(
            ("SELECT", "ASK", "CONSTRUCT", "DESCRIBE")
        ):
            query = f"""
            SELECT *
            WHERE {{
                {query}
            }}
            """

        results = g.query(PREFIX + query)

        count = 0

        for row in results:
            count += 1
            values = [
                str(value) if value is not None else "не указано"
                for value in row
            ]
            print(f"{count}. " + " | ".join(values))

        if count == 0:
            print("Результатов не найдено.")

    except Exception as e:
        print("Ошибка выполнения запроса:", e)

    print("Запрос завершён.", flush=True)




# ============================================================
# 3. Ввод персонажей
# ============================================================

villain_name = input(
    "Введите имя злодея (например, Tomura Shigaraki): "
).strip()

hero_name = input(
    "Введите имя героя для подбора команды: "
).strip()

villain_uri = find_character(villain_name)
hero_uri = find_character(hero_name)


if villain_uri is None:
    print(f"Злодей '{villain_name}' не найден в онтологии.")
    raise SystemExit

if hero_uri is None:
    print(f"Герой '{hero_name}' не найден в онтологии.")
    raise SystemExit


villain = villain_uri.n3()
hero = hero_uri.n3()

V = f"?v rdfs:label ?vName . FILTER(?v = {villain}) FILTER(lang(?vName) = \"en\")"
# ============================================================
# 4. Вопрос 1
# ============================================================

show_result(
    "1. Какими причудами обладает злодей и какого они типа?",
    f"""
    {V}

    ?v mha:possessesQuirk ?q .
    ?q rdfs:label ?quirk .

    OPTIONAL {{
        ?q mha:hasQuirkType ?t .
        ?t rdfs:label ?type .
        FILTER(lang(?type) = "en")
    }}

    FILTER(lang(?quirk) = "en")
    """
)


# ============================================================
# 5. Вопрос 2
# ============================================================

show_result(
    "2. Какие слабости у причуд злодея?",
    f"""
    {V}

    ?v mha:possessesQuirk ?q .
    ?q rdfs:label ?quirk ;
       mha:weaknessText ?weakness .

    FILTER(lang(?quirk) = "en")
    """
)


# ============================================================
# 6. Вопрос 3
# ============================================================

show_result(
    "3. Кто уже сражался против этого злодея?",
    f"""
    SELECT DISTINCT ?enemyName ?battleName
    WHERE {{

        {{
            {villain} mha:participatesOnSide1 ?battle .
            ?enemy mha:participatesOnSide2 ?battle .
        }}
        UNION
        {{
            {villain} mha:participatesOnSide2 ?battle .
            ?enemy mha:participatesOnSide1 ?battle .
        }}

        ?enemy rdfs:label ?enemyName .
        ?battle rdfs:label ?battleName .

        FILTER(lang(?enemyName) = "en")
        FILTER(lang(?battleName) = "en")
        FILTER(?enemy != {villain})
    }}
    """
)

# ============================================================
# 7. Вопрос 4
# ============================================================

show_result(
    "4. Кто этого злодея побеждал?",
    f"""
    SELECT DISTINCT ?winnerName ?battleName
    WHERE {{

        {{
            {villain} mha:participatesOnSide1 ?battle .
            ?winner mha:participatesOnSide2 ?battle .
        }}
        UNION
        {{
            {villain} mha:participatesOnSide2 ?battle .
            ?winner mha:participatesOnSide1 ?battle .
        }}

        ?winner mha:wonBattle ?battle ;
                rdfs:label ?winnerName .

        ?battle rdfs:label ?battleName .

        FILTER(lang(?winnerName) = "en")
        FILTER(lang(?battleName) = "en")
        FILTER(?winner != {villain})
    }}
    """
)


# ============================================================
# 8. Вопрос 5
# ============================================================

show_result(
    "5. В каких сражениях и арках участвовал злодей и чем они закончились?",
    f"""
        {V}

        ?v (mha:participatesOnSide1|mha:participatesOnSide2) ?battle .

        ?battle rdfs:label ?battleName .

        OPTIONAL {{
            ?battle mha:occursInArc ?arc .
            ?arc rdfs:label ?arcName .
            FILTER(lang(?arcName) = "en")
        }}

        OPTIONAL {{
            ?battle mha:battleOutcome ?outcome .
        }}

        FILTER(lang(?battleName) = "en")
        """
)


# ============================================================
# 9. Вопрос 6
# Python вместо тяжёлого SPARQL-запроса
# ============================================================

def question_6():
    print(
        "\nВОПРОС: 6. Кто из героев побеждал злодеев "
        "с таким же типом причуды?",
        flush=True
    )

    villain_types = {
        quirk_type
        for quirk in g.objects(villain_uri, MHA.possessesQuirk)
        for quirk_type in g.objects(quirk, MHA.hasQuirkType)
    }

    if not villain_types:
        print("У выбранного злодея не найдены типы причуд.")
        print("Запрос завершён.", flush=True)
        return

    found = set()

    for other in g.subjects(MHA.hasOccupation, MHA.Occ_Villain):
        if other == villain_uri:
            continue

        matching_types = {
            quirk_type
            for quirk in g.objects(other, MHA.possessesQuirk)
            for quirk_type in g.objects(quirk, MHA.hasQuirkType)
            if quirk_type in villain_types
        }

        if not matching_types:
            continue

        # Связь character -> battle. Ищем противников через subjects().
        for own_side, opposite_side in (
            (MHA.participatesOnSide1, MHA.participatesOnSide2),
            (MHA.participatesOnSide2, MHA.participatesOnSide1),
        ):
            for battle in g.objects(other, own_side):
                for opponent in g.subjects(opposite_side, battle):
                    occupations = set(g.objects(opponent, MHA.hasOccupation))
                    if not occupations.intersection({
                        MHA.Occ_Hero, MHA.Occ_ProHero
                    }):
                        continue

                    if (opponent, MHA.wonBattle, battle) not in g:
                        continue

                    for quirk_type in matching_types:
                        found.add((
                            get_label(opponent),
                            get_label(other),
                            get_label(quirk_type),
                            get_label(battle)
                        ))

    if not found:
        print("Результатов не найдено.")
    else:
        for i, result in enumerate(sorted(found), 1):
            hero_label, villain_label, type_label, battle_label = result
            print(
                f"{i}. Герой: {hero_label} | "
                f"Злодей: {villain_label} | "
                f"Тип причуды: {type_label} | "
                f"Сражение: {battle_label}"
            )

    print("Запрос завершён.", flush=True)


question_6()


# ============================================================
# 10. Вопрос 7
# ============================================================

def question_7():
    print(
        "\nВОПРОС: 7. С кем герой сражался на одной стороне? "
        "(подбор команды)",
        flush=True
    )

    found = set()

    for predicate in (
        MHA.participatesOnSide1,
        MHA.participatesOnSide2
    ):
        for battle in g.objects(hero_uri, predicate):
            for teammate in g.subjects(predicate, battle):
                if teammate == hero_uri:
                    continue
                found.add((get_label(teammate), get_label(battle)))

    if not found:
        print("Герой не найден среди участников сражений или союзники не найдены.")
    else:
        for i, (mate_name, battle_name) in enumerate(
            sorted(found, key=lambda item: (item[1], item[0])), 1
        ):
            print(f"{i}. Союзник: {mate_name} | Сражение: {battle_name}")

    print("Запрос завершён.", flush=True)


question_7()

# ============================================================
# 11. Вопрос 8
# ============================================================

def question_8():
    print("\nВОПРОС: 8. Кто состоит в организации злодея?", flush=True)

    found = set()

    # Сначала находим организации, в которых состоит или состоял злодей.
    villain_relations = (
        (MHA.memberOf, "Текущий участник"),
        (MHA.wasMemberOf, "Бывший участник"),
    )

    organizations = set()
    for predicate, _ in villain_relations:
        organizations.update(g.objects(villain_uri, predicate))

    # Затем ищем всех персонажей, связанных с каждой такой организацией.
    member_relations = (
        (MHA.memberOf, "Текущий участник"),
        (MHA.wasMemberOf, "Бывший участник"),
    )

    for organization in organizations:
        organization_name = get_label(organization)

        for predicate, relation_name in member_relations:
            for member in g.subjects(predicate, organization):
                if (member, RDF.type, MHA.Character) not in g:
                    continue
                found.add((organization_name, get_label(member), relation_name))

    if not found:
        print("Для выбранного злодея организации или их участники не найдены.")
    else:
        for i, (org_name, member_name, relation) in enumerate(
            sorted(found), 1
        ):
            print(
                f"{i}. Организация: {org_name} | "
                f"Участник: {member_name} | Статус: {relation}"
            )

    print("Запрос завершён.", flush=True)


question_8()



# ============================================================
# 12. Вопрос 9
# ============================================================

show_result(
    "9. Какие злодеи обладают несколькими причудами?",
    """
    SELECT ?name (COUNT(DISTINCT ?q) AS ?quirkCount)
    WHERE {
        ?c mha:hasOccupation mha:Occ_Villain ;
           mha:possessesQuirk ?q ;
           rdfs:label ?name .

        FILTER(lang(?name) = "en")
    }
    GROUP BY ?c ?name
    HAVING(COUNT(DISTINCT ?q) >= 2)
    ORDER BY DESC(?quirkCount)
    """
)


# ============================================================
# 13. Вопрос 10
# ============================================================

show_result(
    "10. У кого из персонажей есть родственник-злодей?",
    """
    SELECT DISTINCT ?relativeName ?villainName
    WHERE {
        ?relative mha:hasRelative ?villain .

        ?villain mha:hasOccupation mha:Occ_Villain .

        ?relative rdfs:label ?relativeName .
        ?villain rdfs:label ?villainName .

        FILTER(lang(?relativeName) = "en")
        FILTER(lang(?villainName) = "en")
        FILTER(?relative != ?villain)
    }
    ORDER BY ?villainName
    """
)


# ============================================================
# 14. Вопрос 11
# ============================================================

show_result(
    "11. Какие организации враждебны друг другу?",
    """
    SELECT DISTINCT ?org1Name ?org2Name
    WHERE {
        ?char1 mha:participatesOnSide1 ?battle .
        ?char2 mha:participatesOnSide2 ?battle .

        ?char1 mha:memberOf ?org1 .
        ?char2 mha:memberOf ?org2 .

        ?org1 rdfs:label ?org1Name .
        ?org2 rdfs:label ?org2Name .

        FILTER(?org1 != ?org2)
        FILTER(STR(?org1) < STR(?org2))
        FILTER(lang(?org1Name) = "en")
        FILTER(lang(?org2Name) = "en")
    }
    ORDER BY ?org1Name
    """
)


# ============================================================
# 15. Завершение
# ============================================================

print("\n" + "=" * 75)
print("Выполнение всех запросов завершено.")