"""Соответствия категорий источников словарю Fashionpedia."""

import re

# Числа справа — categoryid из category_id.txt, слева — ID Fashionpedia.
POLYVORE = {
    0: [17, 272, 341, 4454],
    1: [11, 21, 104, 247, 252, 275, 286, 309, 342, 343, 4495, 4496, 4497, 4498],
    2: [19, 273],
    3: [18],
    4: [25, 236, 256, 277, 289, 4456],
    5: [26, 4457],
    6: [27, 28, 237, 238, 239, 240, 241, 253, 278, 279, 287, 310, 332, 4452, 4458, 4459],
    7: [29, 255, 280, 288],
    8: [7, 8, 9, 10, 254],
    9: [24, 4455],
    10: [3, 4, 5, 6, 4516],
    11: [243, 244],
    13: [57, 304, 4426, 4428, 4447],
    14: [55, 303],
    15: [58],
    16: [56, 4470],
    17: [53, 301],
    18: [61, 305],
    19: [52, 300],
    21: [68, 251],
    22: [69, 4460],
    23: [
        41,
        42,
        43,
        46,
        47,
        48,
        49,
        50,
        261,
        262,
        263,
        264,
        265,
        266,
        267,
        268,
        291,
        292,
        293,
        294,
        295,
        296,
        297,
        298,
        4464,
        4465,
        4522,
    ],
    24: [35, 36, 37, 38, 40, 258, 259, 260, 290, 318, 4461, 4462, 4463, 4520, 4521],
    25: [105, 302],
    26: [59, 4473],
}
POLYVORE_IDS = {str(source): target for target, codes in POLYVORE.items() for source in codes}

# Английская таблица даёт крупную группу; уточняем её только по явному слову в title.
TERMS = {
    0: r"shirts?|blouses?",
    1: r"t[ -]?shirts?|tees?|tank tops?|tops?|sweatshirts?|hoodies?|camisoles?|polos?",
    2: r"sweaters?|pullovers?|jumpers?",
    3: r"cardigans?",
    4: r"jackets?|blazers?",
    5: r"vests?|waistcoats?|gilets?",
    6: r"pants|trousers|jeans|joggers|leggings|slacks|culottes",
    7: r"shorts|bermudas",
    8: r"skirts?",
    9: r"coats?|overcoats?|trench coats?|parkas?",
    10: r"dresses|dress|sundress(?:es)?",
    11: r"jumpsuits?|rompers?|overalls",
    12: r"capes?|ponchos?",
    13: r"sunglasses|eyeglasses|glasses",
    14: r"hats?|caps?|berets?|beanies?",
    15: r"headbands?|hairbands?|hair clips?",
    16: r"ties?|bowties?",
    17: r"gloves?|mittens?",
    18: r"watches|watch",
    19: r"belts?",
    20: r"leg warmers?",
    21: r"tights|stockings",
    22: r"socks?",
    25: r"scarves|scarf",
    26: r"umbrellas?",
}
PATTERNS = {
    category: re.compile(r"\b(?:" + terms + r")\b", re.IGNORECASE)
    for category, terms in TERMS.items()
}
CANDIDATES = {
    "outerwear": (3, 4, 5, 9, 12),
    "inner_top": (0, 1, 2, 3, 5),
    "mid_layer_top": (0, 1, 2, 3, 4, 5),
    "bottom": (6, 7, 8),
    "onepiece": (10, 11),
    "accessory": (13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 25, 26),
}


def stylist_category(group, title):
    if group in ("bag", "shoes"):
        return 24 if group == "bag" else 23
    # «T-shirt» одно наименование; слово shirt внутри него не означает рубашку.
    title = re.sub(r"\bt[ -]?shirts?\b", "tee", title, flags=re.IGNORECASE)
    if re.search(r"\b(?:suit set|and tie set|two-piece set)\b", title, re.IGNORECASE):
        return None
    found = [
        category for category in CANDIDATES.get(group, ()) if PATTERNS[category].search(title)
    ]
    return found[0] if len(found) == 1 else None
