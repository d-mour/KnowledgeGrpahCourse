"""Превращение скачанной страницы в запись о сущности: персонаж, причуда, сражение или арка."""

from __future__ import annotations

import re
import urllib.parse

from . import wikitext as wt
from .config import INFOBOX_NAMES, LIST_FIELDS, MEDIA_FIELDS, SKIP_PARAMS, SKIP_SECTIONS, Wiki


def page_url(wiki: Wiki, title: str) -> str:
    return wiki.page_url + urllib.parse.quote(title.replace(" ", "_"), safe="/():,'!")


def _first_param(params: dict[str, str], names: tuple[str, ...]) -> str | None:
    lowered = {k.lower(): v for k, v in params.items()}
    for name in names:
        value = lowered.get(name.lower())
        if value is not None and value.strip():
            return value
    return None


def _strip_namespace(category: str) -> str:
    return category.split(":", 1)[1] if ":" in category else category


def character_roles(wiki: Wiki, categories: list[str], infobox_template: str | None) -> list[str]:
    names = {_strip_namespace(c) for c in categories}
    roles = [role for role, cats in wiki.role_categories.items() if names & set(cats)]
    if infobox_template in {"character infobox/villain", "персонаж/злодей"} and "villain" not in roles:
        roles.append("villain")
    if infobox_template == "character infobox/pro" and "hero" not in roles:
        roles.append("hero")
    return roles


def battle_participants(params: dict[str, str]) -> list[dict]:
    """powers1/powers2: участник (уровень 0), под ним его причуды и снаряжение (*), приёмы (**)."""
    participants = []
    for side in (1, 2):
        current = None
        for item in wt.split_items(_first_param(params, (f"powers{side}",)) or ""):
            if item["level"] == 0 or current is None:
                current = {"side": side, "text": item["text"], "links": item["links"], "powers": []}
                participants.append(current)
            else:
                current["powers"].append(item)
    return participants


def build_record(page: dict, kind: str, wiki: Wiki) -> dict:
    code = wt.parse(page.get("wikitext", ""))
    infobox = wt.find_template(code, INFOBOX_NAMES[kind])
    params = wt.template_params(infobox) if infobox is not None else {}

    fields = {}
    for field, names in LIST_FIELDS[kind].items():
        raw = _first_param(params, names)
        if raw is not None:
            items = wt.split_items(raw)
            if items:
                fields[field] = items

    media = {}
    for field, names in MEDIA_FIELDS[kind].items():
        raw = _first_param(params, names)
        if raw is not None:
            refs = wt.media_refs(raw)
            if refs:
                media[field] = refs

    infobox_text = {}
    for name, raw in params.items():
        if name.lower() in SKIP_PARAMS:
            continue
        text = wt.plain(raw)
        if text:
            infobox_text[name] = text

    secs = wt.sections(code, SKIP_SECTIONS)
    all_sources = wt.dedupe_sources([s for sec in secs for s in sec["sources"]])

    record = {
        "id": f"{wiki.lang}:{page['title']}",
        "kind": kind,
        "lang": wiki.lang,
        "title": page["title"],
        "url": page_url(wiki, page["title"]),
        "pageid": page["pageid"],
        "revid": page.get("revid"),
        "timestamp": page.get("timestamp"),
        "infobox_template": wt.template_name(infobox) if infobox is not None else None,
        "fields": fields,
        "media": media,
        "infobox": infobox_text,
        "categories": [_strip_namespace(c) for c in page.get("categories", [])],
        "langlinks": {l["lang"]: l["title"] for l in page.get("langlinks", [])},
        "sections": secs,
        "sources": all_sources,
    }
    if kind == "characters":
        record["roles"] = character_roles(wiki, page.get("categories", []), record["infobox_template"])
    if kind == "battles":
        record["participants"] = battle_participants(params)
    return record


def iter_links(obj):
    """Все словари-ссылки {'target', 'text'} внутри записи."""
    if isinstance(obj, dict):
        if "target" in obj and "text" in obj:
            yield obj
        for value in obj.values():
            yield from iter_links(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from iter_links(value)


def _name_key(text: str) -> str:
    text = re.sub(r"\([^)]*\)", " ", text)  # пояснения в скобках: (former), (ранее), японское написание
    text = text.replace('"', " ").replace("«", " ").replace("»", " ")
    return re.sub(r"\s+", " ", text).strip().lower()


def build_name_index(records: dict[str, list[dict]]) -> dict[str, set[str]]:
    """Имя или прозвище -> заголовки статей о персонажах с таким именем.

    Источники имён: заголовки статей, поля name и alias инфобоксов (у прозвищ вида
    «Герой с щупальцами: Щупальце» берём и часть после двоеточия) и подписи ссылок
    на персонажей во всех выгруженных записях ([[Shota Aizawa|Eraser Head]]).
    """
    candidates: dict[str, set[str]] = {}

    def add(name: str, title: str) -> None:
        key = _name_key(name)
        if len(key) > 2:
            candidates.setdefault(key, set()).add(title)

    for record in records.get("characters", []):
        title = record["title"]
        add(title, title)
        for field in ("name", "alias"):
            for item in record["fields"].get(field, []):
                add(item["text"], title)
                if ":" in item["text"]:
                    add(item["text"].rsplit(":", 1)[1], title)
    for kind_records in records.values():
        for record in kind_records:
            for link in iter_links(record):
                if link.get("kind") == "characters":
                    add(link["text"], link["target"])
    return candidates


def link_unlinked_participants(battles: list[dict], name_index: dict[str, set[str]]) -> int:
    """Участникам сражений без ссылки ставит ссылку на персонажа по имени; такие ссылки помечены inferred.

    Если имя носят несколько персонажей («Ingenium»), выбираем того, для кого у сражения есть
    категория «<Персонаж> Battles». Если и так не однозначно, ссылку не ставим.
    """
    linked = 0
    for battle in battles:
        categories = set(battle.get("categories", []))
        for participant in battle.get("participants", []):
            if participant["links"]:
                continue
            titles = name_index.get(_name_key(participant["text"]), set())
            if len(titles) > 1:
                titles = {t for t in titles if f"{t} Battles" in categories}
            if len(titles) == 1:
                title = next(iter(titles))
                participant["links"] = [{"target": title, "text": participant["text"], "kind": "characters",
                                         "inferred": True}]
                linked += 1
    return linked


def _first_link_kind(item: dict) -> str | None:
    return item["links"][0].get("kind") if item["links"] else None


def split_group_members(battle: dict) -> int:
    """Выносит в участники персонажей, вложенных в группу.

    В английских сражениях бывает «Firing Squad» -> *Victor -> **его причуда: персонажи стоят
    там же, где причуды. Такой элемент становится отдельным участником с полем group,
    а всё, что вложено глубже него, — его силами.

    Выносим только из группы (у родителя нет ссылки на персонажа) и только с первого уровня.
    Под персонажем ссылки на других персонажей означают другое: облики причуды Тоги, двойников
    Twice, модули брони Всемогущего, названные в честь учеников, — это не участники.
    """
    moved = 0
    participants = []
    for participant in battle.get("participants", []):
        participants.append(participant)
        if any(link.get("kind") == "characters" for link in participant["links"]):
            continue
        kept, member, member_level = [], None, 0
        for item in participant["powers"]:
            if member is not None and item["level"] > member_level:
                member["powers"].append(item)
                continue
            member = None
            if item["level"] == 1 and _first_link_kind(item) == "characters":
                member = {"side": participant["side"], "text": item["text"], "links": item["links"],
                          "powers": [], "group": participant["text"]}
                member_level = item["level"]
                participants.append(member)
                moved += 1
            else:
                kept.append(item)
        participant["powers"] = kept
    battle["participants"] = participants
    return moved


def complete_participants(battle: dict, character_quirks: dict[str, set[str]]) -> None:
    """Приводит участников сражения к виду «персонаж + его силы».

    На русской вики в powers1/powers2 часто стоят сразу причуды стороны («[[Взрыв]]»), без имени
    персонажа, а часть участников указана только в side1/side2. Поэтому:
    1) «участники», ссылающиеся только на причуды, превращаются в силы своей стороны;
    2) персонажи из side1/side2, которых нет среди участников, добавляются;
    3) силы стороны отдаются тому участнику, у кого эта причуда есть в инфобоксе, а если
       участник на стороне один — ему. Что распределить нельзя, остаётся в side_powers.
    """
    side_powers: dict[int, list[dict]] = {1: [], 2: []}
    kept = []
    for participant in battle.get("participants", []):
        links = participant["links"]
        if links and all(link.get("kind") == "quirks" for link in links):
            side_powers[participant["side"]].append(
                {"text": participant["text"], "links": links, "former": False, "level": 1})
            side_powers[participant["side"]].extend(participant["powers"])
        else:
            kept.append(participant)

    present = {link["target"] for p in kept for link in p["links"] if link.get("kind") == "characters"}
    for side in (1, 2):
        for item in battle["fields"].get(f"side{side}", []):
            for link in item["links"]:
                if link.get("kind") != "characters" or link["target"] in present:
                    continue
                present.add(link["target"])
                # «Giulio» без ссылки в powers и [[Giulio Gandini]] в side — один и тот же участник.
                full_name = set(_name_key(f"{link['text']} {link['target']}").split())
                same = [p for p in kept if p["side"] == side and not p["links"] and _name_key(p["text"])
                        and set(_name_key(p["text"]).split()) <= full_name]
                if len(same) == 1:
                    same[0]["links"] = [{**link, "inferred": True}]
                else:
                    kept.append({"side": side, "text": link["text"], "links": [link], "powers": [],
                                 "from_side_field": True})

    unassigned = []
    for side, powers in side_powers.items():
        people = [p for p in kept if p["side"] == side]
        for power in powers:
            targets = {link["target"] for link in power["links"]}
            owners = [p for p in people
                      if any(character_quirks.get(link["target"], set()) & targets for link in p["links"])]
            owner = owners[0] if len(owners) == 1 else people[0] if len(people) == 1 else None
            if owner is not None:
                owner["powers"].append(power)
            else:
                unassigned.append({**power, "side": side})
    battle["participants"] = kept
    if unassigned:
        battle["side_powers"] = unassigned


def link_battle_arcs(battles: list[dict], arc_titles: set[str], redirects: dict[str, str]) -> int:
    """Поле arc сражения -> статья об арке. На английской вики там текст «School Days» без ссылки,
    а статья называется «School Days Arc»; на русской ссылка может отличаться регистром."""
    lookup = {title.casefold(): title for title in arc_titles}
    linked = 0
    for battle in battles:
        for item in battle["fields"].get("arc", []):
            if any(link.get("kind") == "arcs" for link in item["links"]):
                continue
            candidates = [link["target"] for link in item["links"]]
            candidates += [item["text"], f"{item['text']} Arc", f"Арка {item['text']}"]
            for candidate in candidates:
                title = lookup.get(redirects.get(candidate, candidate).casefold())
                if title:
                    item["links"] = [{"target": title, "text": item["text"], "kind": "arcs", "inferred": True}]
                    linked += 1
                    break
    return linked


def annotate_links(record: dict, redirects: dict[str, str], index: dict[str, str]) -> None:
    """Раскрывает перенаправления и помечает, на какую выгруженную сущность ведёт ссылка."""
    for link in iter_links(record):
        target = redirects.get(link["target"], link["target"])
        link["target"] = target
        link["kind"] = index.get(target)
