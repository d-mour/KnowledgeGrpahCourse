#!/usr/bin/env python3

import argparse
import json
import os
import re
import sys
import time

import requests
from rdflib import Graph, Literal, Namespace, OWL, RDF, RDFS, XSD


ST = Namespace("http://example.org/startrek#")

STAPI_BASE           = "https://stapi.co/api"
STAPI_ASTRO_VERSION  = "v2"
STAPI_ASTRO_ENDPOINT = "astronomicalObject"
STAPI_DELAY          = 0.1
ASTRO_CACHE          = {}
LOCATION_KIND        = {}


# STAPI astronomicalObjectType → класс онтологии
# Специфичные типы идут в конкретные подклассы, астрономические (не планеты)
# — в AstronomicalObject, географические — в Location (generic).
STAPI_TYPE_TO_CLASS = {
    "PLANET":            "Planet",
    "GALAXY":            "Galaxy",
    "NEBULA":            "Nebula",
    "STAR":              "Star",
    "STAR_SYSTEM":       "StarSystem",
    "QUADRANT":          "Quadrant",
    # астрономические, но без отдельного подкласса в онтологии
    "ASTEROID":          "AstronomicalObject",
    "COMET":             "AstronomicalObject",
    "SATELLITE":         "AstronomicalObject",
    "NATURAL_SATELLITE": "AstronomicalObject",
    "DWARF_PLANET":      "AstronomicalObject",
    "PLANETOID":         "AstronomicalObject",
    "BLACK_HOLE":        "AstronomicalObject",
    "CONSTELLATION":     "AstronomicalObject",
    "SUPERNOVA":         "AstronomicalObject",
    "CLUSTER":           "AstronomicalObject",
    "NEBULA_CLUSTER":    "AstronomicalObject",
    "SECTOR":            "AstronomicalObject",
    "REGION":            "AstronomicalObject",
    "OTHER":             "AstronomicalObject",
}

# Классы, которые считаются «специфичными» для проверки в finalize_locations
SPECIFIC_LOCATION_CLASSES = {"Planet", "Galaxy", "Nebula", "Star", "StarSystem", "Quadrant"}


INVERSES = {
    ST.appearsIn:      ST.hasAppearance,
    ST.hasSpecies:     ST.speciesOf,
    ST.homeworld:      ST.isHomeworldOf,
    ST.memberOf:       ST.hasMember,
    ST.partOf:         ST.hasPart,
    ST.hasClass:       ST.isClassOf,
    ST.operatedBy:     ST.operates,
    ST.ownedBy:        ST.owns,
    ST.commands:       ST.commandedBy,
    ST.hasTechnology:  ST.technologyOf,
    ST.hasArmament:    ST.armamentOf,
    ST.hasOccupation:  ST.occupationOf,
    ST.hasQuadrant:    ST.quadrantOf,
    ST.affiliatedWith: ST.affiliationOf,
}

RANK_KEYWORDS = (
    "captain", "commander", "lieutenant", "ensign", "admiral",
    "sergeant", "major", "general", "fleet captain", "chief petty officer",
)


# ============================================================
# Глобальное состояние
# ============================================================

ALIASES      = {}
USED_NAMES   = {}
URI_CACHE    = {}
UID_URI      = {}
TITLE_KIND   = {}
DISAMBIG     = []
STATS        = {"Faction": 0, "Organization": 0, "MilitaryRank": 0, "Occupation": 0}
SUB_CLASSES = {
    "Character": {"MainCharacter", "RecurringCharacter", "GuestCharacter"},
    "Location": {"AstronomicalObject", "Planet", "Galaxy", "Nebula", "Star", "StarSystem", "Quadrant"},
    "Technology": {"Weapon", "Starship", "StarshipClass"},
    "Organization": {"Faction"},
    "Event": {"Conflict", "War", "Battle", "Incident", "Discovery", "FirstContact", "PoliticalEvent"},
    "Occupation": {"MilitaryRank"}
}


def _type_matches(g, uri, kind_name):
    """Проверяет, есть ли у URI тип kind_name или любой из его известных подклассов."""
    if g is None:
        return False
    target_cls = getattr(ST, kind_name, None)
    if target_cls is None:
        return False
    if (uri, RDF.type, target_cls) in g:
        return True
    # Проверяем подклассы
    for sub in SUB_CLASSES.get(kind_name, []):
        if (uri, RDF.type, getattr(ST, sub)) in g:
            return True
    return False


def safe(s):
    if s is None:
        return None
    s = re.sub(r"[^A-Za-z0-9_]", "_", str(s))
    s = re.sub(r"_+", "_", s).strip("_")
    if s and s[0].isdigit():
        s = "_" + s
    return s


def _make_uri(name, kind_name, uid, g):
    name = (name or "").strip()
    if name and name in ALIASES:
        local = safe(ALIASES[name]) or safe(name)
    else:
        local = safe(name) if name else None
    if not local:
        local = f"Unknown_{safe(uid) or kind_name}"

    cand = ST[local]
    if _type_matches(g, cand, kind_name):
        USED_NAMES.setdefault(local, set()).add(kind_name)
        return cand

    cand2 = ST[f"{local}_{kind_name}"]
    if _type_matches(g, cand2, kind_name):
        USED_NAMES.setdefault(f"{local}_{kind_name}", set()).add(kind_name)
        return cand2

    if local in USED_NAMES:
        kinds = USED_NAMES[local]
        if kind_name in kinds:
            i = 2
            while f"{local}_{i}" in USED_NAMES:
                i += 1
            new = f"{local}_{i}"
        else:
            i = 0
            while True:
                new = f"{local}_{kind_name}" if i == 0 else f"{local}_{kind_name}_{i}"
                if new not in USED_NAMES:
                    break
                i += 1
        USED_NAMES.setdefault(new, set()).add(kind_name)
        DISAMBIG.append((kind_name, name, new))
        return ST[new]

    if g is not None and (cand, RDF.type, OWL.NamedIndividual) in g:
        i = 0
        while True:
            new = f"{local}_{kind_name}" if i == 0 else f"{local}_{kind_name}_{i}"
            if new not in USED_NAMES:
                break
            i += 1
        USED_NAMES.setdefault(new, set()).add(kind_name)
        DISAMBIG.append((kind_name, name, new))
        return ST[new]

    USED_NAMES.setdefault(local, set()).add(kind_name)
    return cand


def get_uri(kind_name, name, uid=None, g=None):
    if uid and uid in UID_URI:
        return UID_URI[uid]
    key = (kind_name, uid) if uid else (kind_name, name or "")
    if key in URI_CACHE:
        return URI_CACHE[key]
    uri = _make_uri(name, kind_name, uid, g)
    URI_CACHE[key] = uri
    if uid:
        UID_URI[uid] = uri
    return uri


# ============================================================
# Утилиты
# ============================================================

def load_json(data_dir, name):
    path = os.path.join(data_dir, name)
    if not os.path.exists(path):
        print(f"  ! {path} не найден — пропускаю")
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        print(f"  ! {name}: ошибка JSON — {e}")
        return []


def mark(g, uri, cls):
    g.add((uri, RDF.type, OWL.NamedIndividual))
    g.add((uri, RDF.type, cls))


def lab(g, uri, text, lang="en"):
    if text:
        g.add((uri, RDFS.label, Literal(text, lang=lang)))


def put(g, s, p, o):
    if s is None or p is None or o is None:
        return
    g.add((s, p, o))

    """ inv = INVERSES.get(p)
    if inv is not None:
        g.add((o, inv, s)) """


def mark_org(g, ou, org):
    if org.get("government") is True:
        mark(g, ou, ST.Faction)
        STATS["Faction"] += 1
    else:
        mark(g, ou, ST.Organization)
        STATS["Organization"] += 1


def classify_title(name):
    name = (name or "").lower()
    return "MilitaryRank" if any(k in name for k in RANK_KEYWORDS) else "Occupation"


def build_title_map(titles, occs):
    for t in titles:
        if t.get("uid"):
            TITLE_KIND[t["uid"]] = classify_title(t.get("name"))
    for o in occs:
        if o.get("uid"):
            TITLE_KIND[o["uid"]] = "Occupation"


def org_uris(g, orgs):
    result = []
    for o in orgs or []:
        if not isinstance(o, dict) or not o.get("uid"):
            continue
        ou = get_uri("Organization", o.get("name"), o["uid"], g)
        mark_org(g, ou, o)
        lab(g, ou, o.get("name"))
        result.append((ou, o.get("government") is True))
    return result


# ============================================================
# STAPI astronomicalObject
# ============================================================

def fetch_astronomical_object(uid):
    if not uid:
        return None
    if uid in ASTRO_CACHE:
        return ASTRO_CACHE[uid]

    url = f"{STAPI_BASE}/{STAPI_ASTRO_VERSION}/rest/{STAPI_ASTRO_ENDPOINT}"
    try:
        r = requests.get(url, params={"uid": uid}, timeout=20)
        r.raise_for_status()
        obj = r.json().get(STAPI_ASTRO_ENDPOINT)
        ASTRO_CACHE[uid] = obj
        time.sleep(STAPI_DELAY)
        return obj
    except Exception as e:
        print(f"    ! STAPI {STAPI_ASTRO_ENDPOINT} {uid}: {e}")
        ASTRO_CACHE[uid] = None
        return None


# ============================================================
# Классификация локаций
# ============================================================

def _specificity(kind_name):
    if kind_name in SPECIFIC_LOCATION_CLASSES:
        return 2
    if kind_name == "AstronomicalObject":
        return 1
    return 0


def _update_location_kind(uid, kind_name):
    current = LOCATION_KIND.get(uid)
    if current is None or _specificity(kind_name) > _specificity(current):
        LOCATION_KIND[uid] = kind_name


def _determine_kind(remote, hint, fallback):
    """
    Приоритет:
      1. astronomicalObjectType из STAPI — если маппится в специфичный
         подкласс ИЛИ в AstronomicalObject.
      2. hint от вызывающего кода (например, "Planet" для homeworld).
      3. fallback (по умолчанию "Location", для species — "AstronomicalObject").
    Если STAPI отдаёт generic "Location" (SECTOR, REGION, …) — это
    НЕ считается достаточно специфичным, и применяется hint/fallback.
    """
    if isinstance(remote, dict):
        stapi_type = (remote.get("astronomicalObjectType")
                      or remote.get("objectType")
                      or remote.get("type"))
        if stapi_type:
            mapped = STAPI_TYPE_TO_CLASS.get(str(stapi_type).upper())
            if mapped and mapped != "Location":
                return mapped
    return hint if hint else fallback


def _extract_parent(d, fields=("location", "parent", "within", "astronomicalObjectParent")):
    if not isinstance(d, dict):
        return None
    for field in fields:
        cand = d.get(field)
        if isinstance(cand, dict) and cand.get("uid"):
            return cand
    return None


def location(g, loc, hint=None, fallback="Location"):
    """
    Создаёт индивида локации и рекурсивно строит locatedAt.
    hint — подсказка типа (Planet для homeworld, Quadrant для quadrant).
    fallback — что использовать, если STAPI + hint не дают специфичный тип.
    Для species-производных локаций fallback="AstronomicalObject".
    """
    if not isinstance(loc, dict) or not loc.get("uid"):
        return None

    uid = loc["uid"]
    remote = fetch_astronomical_object(uid)
    determined = _determine_kind(remote, hint, fallback)
    _update_location_kind(uid, determined)

    u = get_uri(determined, loc.get("name"), uid, g)
    lab(g, u, loc.get("name"))

    nested = _extract_parent(remote) or _extract_parent(loc)
    if nested:
        # Родительская цепочка наследует fallback, но уже без конкретного hint
        parent_u = location(g, nested, hint=None, fallback=fallback)
        if parent_u:
            g.add((u, ST.locatedAt, parent_u))

    return u


def finalize_locations(g):
    print("[finalize locations]")
    by_kind = {}
    for uid, kind_name in LOCATION_KIND.items():
        u = UID_URI.get(uid)
        if u is None:
            continue
        existing_types = set(g.objects(u, RDF.type))
        has_specific = any(getattr(ST, k) in existing_types for k in SPECIFIC_LOCATION_CLASSES)
        # Не добавляем generic класс, если уже есть специфичный подкласс
        if kind_name in ("Location", "AstronomicalObject") and has_specific:
            kind_name = next(k for k in SPECIFIC_LOCATION_CLASSES
                             if getattr(ST, k) in existing_types)
        mark(g, u, getattr(ST, kind_name))
        by_kind[kind_name] = by_kind.get(kind_name, 0) + 1

    for k, v in sorted(by_kind.items(), key=lambda x: -x[1]):
        print(f"  {k:<20} {v}")


# ============================================================
# 1. Эпизоды
# ============================================================

def process_episodes(g, data):
    print("[episodes]")
    if isinstance(data, dict) and "episodes" in data:
        data = data["episodes"]
    n = 0
    for ep in data:
        uid = ep.get("uid")
        if not uid:
            continue
        title = ep.get("title") or ep.get("name")
        u = get_uri("Episode", title, uid, g)
        mark(g, u, ST.Episode)
        lab(g, u, title)

        for key, pred, dtype in (
            ("episodeNumber", ST.episodeNumber, XSD.integer),
            ("seasonNumber",  ST.seasonNumber,  XSD.integer),
            ("airDate",       ST.airDate,       XSD.date),
            ("stardate",      ST.stardate,      XSD.string),
        ):
            val = ep.get(key)
            if val in (None, ""):
                continue
            try:
                g.add((u, pred, Literal(val, datatype=dtype)))
            except Exception:
                pass

        if ep.get("mirror"):
            g.add((u, ST.isMirror, Literal(True)))
        if ep.get("alternateReality"):
            g.add((u, ST.isAlternateReality, Literal(True)))

        for ch in ep.get("characters", []) or []:
            if not isinstance(ch, dict):
                continue
            ch_u = get_uri("Character", ch.get("name"), ch.get("uid"), g)
            put(g, ch_u, ST.appearsIn, u)
        n += 1
    print(f"  эпизодов: {n}")


# ============================================================
# 2. Звания / должности
# ============================================================

def process_occupations(g, titles, occs):
    print("[titles / occupations]")
    for t in titles:
        uid = t.get("uid")
        if not uid:
            continue
        kind_name = TITLE_KIND.get(uid) or classify_title(t.get("name"))
        u = get_uri(kind_name, t.get("name"), uid, g)
        mark(g, u, getattr(ST, kind_name))
        lab(g, u, t.get("name"))
        STATS[kind_name] += 1

    for o in occs:
        uid = o.get("uid")
        if not uid:
            continue
        u = get_uri("Occupation", o.get("name"), uid, g)
        mark(g, u, ST.Occupation)
        lab(g, u, o.get("name"))
        STATS["Occupation"] += 1

    print(f"  titles: {len(titles)}, occupations: {len(occs)}")


# ============================================================
# 3. Персонажи
# ============================================================

def process_characters(g, data):
    print("[characters]")
    n = 0
    for ch in data:
        uid = ch.get("uid")
        if not uid:
            continue
        u = get_uri("Character", ch.get("name"), uid, g)

        count = ch.get("appearanceCount") or 0
        cls = ST.MainCharacter if count >= 10 else \
              ST.RecurringCharacter if count >= 2 else ST.GuestCharacter
        mark(g, u, cls)
        lab(g, u, ch.get("name"))

        if ch.get("gender"):
            g.add((u, ST.gender,
                   Literal({"M": "м", "F": "ж"}.get(ch["gender"], ch["gender"]))))

        yob = ch.get("yearOfBirth")
        if yob not in (None, ""):
            try:
                g.add((u, ST.yearOfBirth, Literal(str(yob), datatype=XSD.gYear)))
            except Exception:
                pass

        if ch.get("rank"):
            g.add((u, ST.rank, Literal(ch["rank"])))
        if ch.get("position"):
            g.add((u, ST.position, Literal(ch["position"])))

        for sp in ch.get("characterSpecies") or ch.get("species") or []:
            if not isinstance(sp, dict):
                continue
            sp_u = get_uri("Species", sp.get("name"), sp.get("uid"), g)
            if (sp_u, RDF.type, ST.Species) not in g:
                mark(g, sp_u, ST.Species)
                lab(g, sp_u, sp.get("name"))
            put(g, u, ST.hasSpecies, sp_u)

        for org in ch.get("organizations") or []:
            if not isinstance(org, dict) or not org.get("uid"):
                continue
            o_u = get_uri("Organization", org.get("name"), org.get("uid"), g)
            mark_org(g, o_u, org)
            lab(g, o_u, org.get("name"))
            put(g, u, ST.memberOf, o_u)

        for perf in ch.get("performances") or []:
            if not isinstance(perf, dict):
                continue
            ep = perf.get("episode") or {}
            if not ep.get("uid"):
                continue
            ep_u = get_uri("Episode", ep.get("title") or ep.get("name"), ep.get("uid"), g)
            put(g, u, ST.appearsIn, ep_u)

        for field in ("titles", "occupations"):
            for item in ch.get(field) or []:
                if not isinstance(item, dict) or not item.get("uid"):
                    continue
                item_uid = item["uid"]
                kind_name = TITLE_KIND.get(item_uid) or classify_title(item.get("name"))
                item_u = get_uri(kind_name, item.get("name"), item_uid, g)
                mark(g, item_u, getattr(ST, kind_name))
                put(g, u, ST.hasOccupation, item_u)

        n += 1
    print(f"  персонажей: {n}")


# ============================================================
# 4. Расы и локации
# ============================================================

def process_species(g, data):
    print("[species]")
    n = 0
    with_quadrant = 0
    for sp in data:
        uid = sp.get("uid")
        if not uid:
            continue
        u = get_uri("Species", sp.get("name"), uid, g)
        mark(g, u, ST.Species)
        lab(g, u, sp.get("name"))

        if sp.get("warpCapableSpecies") is not None:
            g.add((u, ST.warpCapable, Literal(bool(sp["warpCapableSpecies"]))))
        if sp.get("telepathicSpecies") is not None:
            g.add((u, ST.telepathic, Literal(bool(sp["telepathicSpecies"]))))

        # homeworld: Planet как hint, AstronomicalObject как fallback
        hw = sp.get("homeworld")
        hw_u = (location(g, hw, hint="Planet", fallback="AstronomicalObject")
                if isinstance(hw, dict) else None)
        if hw_u:
            put(g, u, ST.homeworld, hw_u)

        # quadrant: Quadrant как hint, AstronomicalObject как fallback
        qd = sp.get("quadrant")
        if isinstance(qd, dict) and qd.get("uid"):
            qd_u = location(g, qd, hint="Quadrant", fallback="AstronomicalObject")
            if qd_u:
                put(g, u, ST.hasQuadrant, qd_u)
                with_quadrant += 1

        n += 1
    print(f"  рас: {n}, с квадрантом: {with_quadrant}")


# ============================================================
# 5. Корабли, классы, оружие, технологии
# ============================================================

def process_spacecraft(g, data):
    print("[spacecraft_classes]")
    if isinstance(data, dict):
        data = data.get("spacecraftClasses", [])

    classes_n = ships_n = weapons_n = tech_n = affiliated_n = 0

    for cls in data:
        uid = cls.get("uid")
        if not uid:
            continue
        cu = get_uri("StarshipClass", cls.get("name"), uid, g)
        mark(g, cu, ST.StarshipClass)
        lab(g, cu, cls.get("name"))

        if cls.get("crewSize") is not None:
            try:
                g.add((cu, ST.crewSize, Literal(int(cls["crewSize"]))))
            except (TypeError, ValueError):
                pass
        classes_n += 1

        # ownedBy / operatedBy: domain = StarshipClass, только на класс
        for ou, _is_faction in org_uris(g, cls.get("owners")):
            put(g, cu, ST.ownedBy, ou)
        for ou, _is_faction in org_uris(g, cls.get("operators")):
            put(g, cu, ST.operatedBy, ou)

        # affiliatedWith: только Faction (government=true)
        for ou, is_faction in org_uris(g, cls.get("affiliations")):
            if is_faction:
                put(g, cu, ST.affiliatedWith, ou)
                affiliated_n += 1

        # вложенные корабли
        for ship in cls.get("spacecrafts") or []:
            if not isinstance(ship, dict) or not ship.get("uid"):
                continue
            su = get_uri("Starship", ship.get("name"), ship["uid"], g)
            mark(g, su, ST.Starship)
            lab(g, su, ship.get("name"))
            put(g, su, ST.hasClass, cu)

            if ship.get("registry"):
                g.add((su, ST.registry, Literal(ship["registry"])))

            ships_n += 1

        # armaments → Weapon
        for arm in cls.get("armaments") or []:
            if not isinstance(arm, dict) or not arm.get("uid"):
                continue
            au = get_uri("Weapon", arm.get("name"), arm["uid"], g)
            if (au, RDF.type, ST.Weapon) not in g:
                mark(g, au, ST.Weapon)
                lab(g, au, arm.get("name"))
            put(g, cu, ST.hasArmament, au)
            weapons_n += 1

        # defenses → Technology
        for dfn in cls.get("defenses") or []:
            if not isinstance(dfn, dict) or not dfn.get("uid"):
                continue
            du = get_uri("Technology", dfn.get("name"), dfn["uid"], g)
            if (du, RDF.type, ST.Technology) not in g:
                mark(g, du, ST.Technology)
                lab(g, du, dfn.get("name"))
            put(g, cu, ST.hasTechnology, du)
            tech_n += 1

    print(f"  классов: {classes_n}, кораблей: {ships_n}, "
          f"оружия: {weapons_n}, технологий: {tech_n}, "
          f"affiliatedWith: {affiliated_n}")


# ============================================================
# main
# ============================================================

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data",    default="finalized")
    parser.add_argument("--input",   default="startrek-new.ttl")
    parser.add_argument("--output",  default="startrek-new.ttl")
    parser.add_argument("--aliases", default=None)
    args = parser.parse_args()

    global ALIASES
    if args.aliases and os.path.exists(args.aliases):
        with open(args.aliases, "r", encoding="utf-8") as f:
            ALIASES = json.load(f)
        print(f"Загружено {len(ALIASES)} алиасов из {args.aliases}")

    if not os.path.exists(args.input):
        print(f"! Не найден {args.input}")
        sys.exit(1)

    print(f"Загружаю {args.input}")
    g = Graph()
    g.parse(args.input, format="turtle")
    print(f"  базовых триплетов: {len(g)}")

    print(f"\nЧитаю JSON из {args.data}/")
    ep_data = load_json(args.data, "episodes.json")
    ch_data = load_json(args.data, "characters.json")
    sp_data = load_json(args.data, "species.json")
    titles  = load_json(args.data, "titles.json")
    occs    = load_json(args.data, "occupations.json")
    sc_data = load_json(args.data, "spacecraft_classes.json")

    build_title_map(titles, occs)
    print(f"  классифицировано должностей: {len(TITLE_KIND)}")

    print()
    process_episodes(g, ep_data)
    process_occupations(g, titles, occs)
    process_characters(g, ch_data)
    process_species(g, sp_data)
    process_spacecraft(g, sc_data)

    print()
    finalize_locations(g)

    print(f"\nВсего триплетов: {len(g)}")
    print(f"Запросов к STAPI astronomicalObject: {len(ASTRO_CACHE)}")

    print("\nСоздано индивидов по классам:")
    for k, v in STATS.items():
        if v:
            print(f"  {k:<15} {v}")

    if DISAMBIG:
        print(f"\n⚠ Переименовано из-за коллизий: {len(DISAMBIG)}")
        for kind, orig, final in DISAMBIG[:20]:
            print(f"  {kind:<15} {orig!r:40} → st:{final}")
        if len(DISAMBIG) > 20:
            print(f"  ... и ещё {len(DISAMBIG) - 20}")

    g.serialize(destination=args.output, format="turtle")
    print(f"\nСохранено в {args.output}")


if __name__ == "__main__":
    main()