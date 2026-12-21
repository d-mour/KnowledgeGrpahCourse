"""Read the Data Dragon snapshot and construct the two experimental splits."""

import csv
import json
from bisect import bisect_right
from collections import defaultdict
from math import isfinite
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SEED = 42
SLOTS = ("Q", "W", "E", "R")
SLOT_RELATION = "hasActiveSlot"
STAT_BOUNDS = {
    "armor": (25, 30, 35, 40),
    "attackdamage": (55, 60, 65),
    "attackspeed": (0.65, 0.7),
    "hp": (560, 600, 640, 670),
    "hpregen": (4, 6, 8),
    "movespeed": (335, 345),
}
GROWTH_BOUNDS = {
    "hpperlevel": (95, 105, 115),
    "armorperlevel": (4, 4.6, 5.2),
    "attackdamageperlevel": (2.5, 3.3, 4),
}


def read_rows(filename):
    with (DATA / filename).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def load_dataset(*, include_growth=False):
    fields = STAT_BOUNDS | GROWTH_BOUNDS if include_growth else STAT_BOUNDS
    heroes = {}
    for row in sorted(read_rows("champions.csv"), key=lambda row: row["champion_id"]):
        champion = row["champion_id"]
        if not champion or champion in heroes:
            raise ValueError(f"Missing or duplicate champion ID: {champion!r}")
        classes = json.loads(row["classes"])
        stats = {field: float(row[field]) for field in fields}
        attack_range = float(row["attackrange"])
        if not (row["name"] and classes and classes[0] and all(map(isfinite, (*stats.values(), attack_range)))):
            raise ValueError(f"Missing feature or label for champion: {champion}")
        heroes[champion] = {
            "name": row["name"],
            # Data Dragon can give several classes. Use its first tag as the reference.
            "class": classes[0],
            "range_class": int(attack_range >= 300),
            "stats": stats,
        }

    abilities = {}
    all_rows = sorted(read_rows("abilities.csv"), key=lambda row: row["ability_id"])
    # Internal ability IDs do not contain the owner, name or the target slot.
    ids = np.random.default_rng(SEED).permutation(len(all_rows))
    seen_slots = defaultdict(set)
    for number, row in zip(ids, all_rows):
        champion = row["champion_id"]
        slot = row["slot"]
        expected_kind = "passive" if slot == "P" else "active"
        if champion not in heroes or slot in seen_slots[champion] or row["kind"] != expected_kind:
            raise ValueError(f"Unexpected ability record: {row['ability_id']}")
        seen_slots[champion].add(slot)
        abilities[f"ability:{number:04d}"] = {
            "champion": champion,
            "source_id": row["ability_id"],
            "kind": row["kind"],
            "slot": slot,
            "cooldown": first_numeric_band(row["cooldown"], (0, 8, 15, 30, 75)),
            "range": first_numeric_band(row["range"], (0, 400, 700, 1000, 25000)),
        }
    if any(seen_slots[hero] != set(("P", *SLOTS)) for hero in heroes):
        raise ValueError("Expected one P, Q, W, E and R ability for each champion")
    return heroes, abilities


def first_numeric_band(raw, bounds):
    if not raw:
        return "not_provided"
    values = json.loads(raw)
    if not values:
        return "not_provided"
    value = float(values[0])
    if not isfinite(value) or value < 0:
        raise ValueError(f"Invalid numeric ability feature: {raw}")
    return "zero" if value == 0 else str(bisect_right(bounds, value))


def split_champions(heroes):
    """Hold out a computable 25% of each range class, grouped by champion."""
    rng = np.random.default_rng(SEED)
    test = set()
    for label in (0, 1):
        group = sorted(hero for hero, row in heroes.items() if row["range_class"] == label)
        count = max(1, round(0.25 * len(group)))
        test.update(rng.permutation(group)[:count].tolist())
    return set(heroes) - test, test


def build_graph(heroes, abilities, test_heroes, stat_bounds=STAT_BOUNDS):
    common, train_slots, test_slots = set(), set(), set()
    for hero, row in heroes.items():
        for field, bounds in stat_bounds.items():
            band = bisect_right(bounds, row["stats"][field])
            common.add((f"champion:{hero}", f"stat:{field}", f"band:{field}:{band}"))
    for ability, row in abilities.items():
        hero = row["champion"]
        common.update(
            (
                (f"champion:{hero}", "hasAbility", ability),
                (ability, "hasAbilityKind", f"kind:{row['kind']}"),
                (ability, "hasCooldownBand", f"band:cooldown:{row['cooldown']}"),
                (ability, "hasCastRangeBand", f"band:cast_range:{row['range']}"),
            )
        )
        if row["slot"] in SLOTS:
            slots = test_slots if hero in test_heroes else train_slots
            slots.add((ability, SLOT_RELATION, f"slot:{row['slot']}"))
    return common, train_slots, test_slots


def split_with_coverage(triples, fraction=0.28):
    """Create disjoint subsets with every entity and relation in both sets."""
    edges = sorted(triples)
    covers = [(head, f"relation/{rel}", tail) for head, rel, tail in edges]
    incidence = defaultdict(list)
    for index, keys in enumerate(covers):
        for key in keys:
            incidence[key].append(index)
    remaining = {key: len(indices) for key, indices in incidence.items()}
    if min(remaining.values()) < 2:
        rare = [key for key, count in remaining.items() if count < 2]
        raise ValueError(f"Cannot cover entities or relations with only one edge: {rare}")

    validation = set()
    covered = set()
    rng = np.random.default_rng(SEED + 1)
    priority = rng.permutation(len(edges))

    def can_move(index):
        return index not in validation and all(remaining[key] > 1 for key in covers[index])

    def move(index):
        validation.add(index)
        covered.update(covers[index])
        for key in covers[index]:
            remaining[key] -= 1

    for key in sorted(incidence, key=lambda key: (len(incidence[key]), key)):
        if key not in covered:
            candidates = [index for index in incidence[key] if can_move(index)]
            if not candidates:
                raise ValueError(f"Could not preserve coverage for {key}")
            move(max(candidates, key=lambda i: (len(set(covers[i]) - covered), priority[i])))

    count = max(len(validation), round(fraction * len(edges)))
    for index in priority:
        if len(validation) >= count:
            break
        if can_move(index):
            move(index)

    train = [edge for index, edge in enumerate(edges) if index not in validation]
    valid = [edges[index] for index in sorted(validation)]
    if len(train) + len(valid) != len(edges) or set(train).intersection(valid):
        raise AssertionError("The internal training and validation sets must form a disjoint partition")
    train_nodes = {node for head, _, tail in train for node in (head, tail)}
    valid_nodes = {node for head, _, tail in valid for node in (head, tail)}
    if train_nodes != valid_nodes or {t[1] for t in train} != {t[1] for t in valid}:
        raise AssertionError("Both subsets must cover the same entities and relations")
    return train, valid
