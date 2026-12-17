"""Сбор: список страниц -> скачивание (с кэшем) -> разбор -> JSON-файлы для построения графа."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from .api import MediaWikiClient
from .config import EXCLUDE_TITLES, KINDS, LICENSE_NOTE, WEAKNESS_SECTION, WIKIS, Wiki
from .records import (
    annotate_links, build_name_index, build_record, complete_participants, link_battle_arcs,
    link_unlinked_participants, split_group_members,
)

BATCH = 50  # больше 50 страниц за запрос API не отдаёт
SERVICE_PAGE = re.compile(r"^(Шаблон|Template|Категория|Category|Файл|File|Участник|User|Модуль|Module)\s*:", re.I)


def log(message: str) -> None:
    print(message, flush=True)


def _read_json(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _write_json(path: Path, data, indent: int | None = 1) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=indent), encoding="utf-8")
    tmp.replace(path)


def list_pages(client: MediaWikiClient, templates: tuple[str, ...]) -> dict[int, dict]:
    """Статьи (пространство имён 0), в которых стоит любой из шаблонов, с номером последней правки."""
    pages: dict[int, dict] = {}
    for template in templates:
        for data in client.query(generator="embeddedin", geititle=template, geinamespace=0,
                                 geilimit="max", prop="info"):
            for page in data.get("query", {}).get("pages", []):
                pages[page["pageid"]] = {"pageid": page["pageid"], "title": page["title"],
                                         "lastrevid": page.get("lastrevid")}
    return pages


def list_category_pages(client: MediaWikiClient, categories: tuple[str, ...]) -> dict[int, dict]:
    """Статьи из категорий (только пространство имён 0, без подкатегорий)."""
    pages: dict[int, dict] = {}
    for category in categories:
        for data in client.query(generator="categorymembers", gcmtitle=category, gcmnamespace=0,
                                 gcmlimit="max", prop="info"):
            for page in data.get("query", {}).get("pages", []):
                pages[page["pageid"]] = {"pageid": page["pageid"], "title": page["title"],
                                         "lastrevid": page.get("lastrevid")}
    return pages


def fetch_pages(client: MediaWikiClient, wiki: Wiki, pageids: list[int]):
    """Текст, категории и межъязыковая ссылка; по 50 страниц за запрос."""
    for start in range(0, len(pageids), BATCH):
        chunk = pageids[start:start + BATCH]
        merged: dict[int, dict] = {}
        for data in client.query(pageids="|".join(map(str, chunk)), prop="revisions|categories|langlinks",
                                 rvprop="ids|timestamp|content", rvslots="main", cllimit="max",
                                 clshow="!hidden", lllang=wiki.other_lang, lllimit="max"):
            for page in data.get("query", {}).get("pages", []):
                entry = merged.setdefault(page["pageid"], {"pageid": page["pageid"], "title": page["title"],
                                                           "categories": [], "langlinks": []})
                if page.get("revisions"):
                    revision = page["revisions"][0]
                    entry["revid"] = revision.get("revid")
                    entry["timestamp"] = revision.get("timestamp")
                    entry["wikitext"] = revision["slots"]["main"]["content"]
                for category in page.get("categories", []):
                    if category["title"] not in entry["categories"]:
                        entry["categories"].append(category["title"])
                for link in page.get("langlinks", []):
                    pair = {"lang": link["lang"], "title": link["title"]}
                    if pair not in entry["langlinks"]:
                        entry["langlinks"].append(pair)
        yield from merged.values()
        log(f"    скачано {min(start + BATCH, len(pageids))}/{len(pageids)}")


def redirect_map(client: MediaWikiClient) -> dict[str, str]:
    """Все перенаправления статей: 'Один за всех' -> 'Один За Всех'."""
    # Сначала заголовки страниц-перенаправлений, затем куда каждая из них ведёт (по id страницы).
    sources: dict[int, str] = {}
    for data in client.query(list="allpages", apnamespace=0, apfilterredir="redirects", aplimit="max"):
        for page in data.get("query", {}).get("allpages", []):
            sources[page["pageid"]] = page["title"]
    mapping: dict[str, str] = {}
    for data in client.query(list="allredirects", arnamespace=0, arprop="ids|title", arlimit="max"):
        for item in data.get("query", {}).get("allredirects", []):
            source = sources.get(item["fromid"])
            if source:
                mapping[source] = item["title"]
    # Двойные перенаправления: A -> B -> C превращаем в A -> C.
    for source in mapping:
        seen = {source}
        while mapping[source] in mapping and mapping[source] not in seen:
            seen.add(mapping[source])
            mapping[source] = mapping[mapping[source]]
    return mapping


def run(data_dir: Path, langs: list[str], kinds: list[str], limit: int | None = None,
        delay: float = 1.0, refresh: bool = False, resolve_redirects: bool = True) -> dict:
    raw_dir, out_dir = data_dir / "raw", data_dir / "processed"
    if limit:
        out_dir = data_dir / "sample"  # пробный запуск не затирает полную выгрузку
    old_manifest = _read_json(out_dir / "manifest.json", {})
    stats: dict = dict(old_manifest.get("stats", {})) if not limit else {}
    records_by_lang: dict[str, dict[str, list[dict]]] = {}

    for lang in langs:
        wiki = WIKIS[lang]
        client = MediaWikiClient(wiki.api_url, delay=delay)
        cache_dir = raw_dir / lang / "pages"
        log(f"[{lang}] {wiki.api_url}")

        # Сначала страницы с инфобоксом нужного вида, затем статьи из категорий, которые
        # ещё не попали ни в один вид (без инфобокса или с нестандартным шаблоном).
        # Страницы с инфобоксом любого вида (даже не запрошенного) из категорий не добираются,
        # иначе при --kinds quirks статья о персонаже из категории «Причуды» стала бы причудой.
        by_template = {kind: list_pages(client, wiki.templates[kind]) for kind in KINDS}
        listings: dict[str, dict[int, dict]] = {kind: by_template[kind] for kind in kinds}
        claimed = {pid for pages in by_template.values() for pid in pages}
        for kind in kinds:
            extra = {pid: {**info, "listed_by": "category"}
                     for pid, info in list_category_pages(client, wiki.categories[kind]).items()
                     if pid not in claimed and "/" not in info["title"]
                     and info["title"] not in EXCLUDE_TITLES[lang]}
            listings[kind].update(extra)
            claimed.update(extra)
            if limit:
                listings[kind] = dict(sorted(listings[kind].items(), key=lambda kv: kv[1]["title"])[:limit])
            if not limit:
                _write_json(raw_dir / lang / f"index_{kind}.json",
                            sorted(listings[kind].values(), key=lambda p: p["title"]))
            log(f"  {kind}: найдено страниц {len(listings[kind])} (из них только по категориям {len(extra)})")

        # Скачиваем только новые или изменённые с прошлого запуска страницы.
        wanted = {pid: info for pages in listings.values() for pid, info in pages.items()}
        stale = [pid for pid, info in wanted.items()
                 if refresh or _read_json(cache_dir / f"{pid}.json", {}).get("revid") != info["lastrevid"]]
        log(f"  скачиваем {len(stale)} из {len(wanted)} страниц (остальные уже в кэше)")
        for page in fetch_pages(client, wiki, sorted(stale)):
            _write_json(cache_dir / f"{page['pageid']}.json", page, indent=None)

        redirects_path = raw_dir / lang / "redirects.json"
        redirects: dict[str, str] = {}
        if resolve_redirects:
            if refresh or not redirects_path.exists():
                log("  собираем перенаправления")
                _write_json(redirects_path, redirect_map(client), indent=None)
            redirects = _read_json(redirects_path, {})

        index = {info["title"]: kind for kind, pages in listings.items() for info in pages.values()}
        records_by_lang[lang] = {}
        for kind, pages in listings.items():
            records = []
            for pid in sorted(pages, key=lambda p: pages[p]["title"]):
                page = _read_json(cache_dir / f"{pid}.json", None)
                if not page or "wikitext" not in page:
                    log(f"  ! нет текста страницы {pages[pid]['title']}")
                    continue
                record = build_record(page, kind, wiki)
                record["listed_by"] = pages[pid].get("listed_by", "template")
                annotate_links(record, redirects, index)
                records.append(record)
            records_by_lang[lang][kind] = records

        stats.update(postprocess_battles(lang, records_by_lang[lang], redirects))

        for kind, records in records_by_lang[lang].items():
            _write_json(out_dir / f"{lang}_{kind}.json", records)
            no_infobox = sum(1 for r in records if r["infobox_template"] is None)
            entry = {"records": len(records), "without_infobox": no_infobox}
            if kind == "quirks":
                entry["with_weakness_section"] = sum(1 for r in records if has_weakness_section(r))
            stats[f"{lang}_{kind}"] = entry
            log(f"  {kind}: записей {len(records)}" + (f", без инфобокса {no_infobox}" if no_infobox else ""))
        stats[f"{lang}_requests"] = client.requests_made

    if "ru" in records_by_lang and "en" in records_by_lang:
        pairs = link_languages(records_by_lang["ru"], records_by_lang["en"])
        _write_json(out_dir / "ru_en_links.json", pairs)
        entities = build_entities(records_by_lang["ru"], records_by_lang["en"], pairs)
        _write_json(out_dir / "entities.json", entities)
        stats["ru_en_links"] = len(pairs)
        stats["entities"] = len(entities)
        log(f"соответствий ru <-> en: {len(pairs)}, сущностей без дублей: {len(entities)}")

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sources": {lang: WIKIS[lang].page_url for lang in sorted(set(langs) | set(old_manifest.get("sources", {})))}
        if not limit else {lang: WIKIS[lang].page_url for lang in langs},
        "limit": limit,
        "stats": stats,
        "license": LICENSE_NOTE,
    }
    _write_json(out_dir / "manifest.json", manifest)
    return manifest


def has_weakness_section(record: dict) -> bool:
    return any(re.search(WEAKNESS_SECTION, s["title"], re.I) for s in record["sections"])


def postprocess_battles(lang: str, records: dict[str, list[dict]], redirects: dict[str, str]) -> dict:
    """Уточнение участников сражений и связь сражений с арками (нужны записи всех видов)."""
    battles = records.get("battles")
    if not battles:
        return {}
    stats = {}
    if "characters" in records:
        # Участники, записанные без ссылки («Deku», «Endeavor»), сопоставляются по именам.
        # Это делается до выноса групп: иначе персонаж без ссылки («All For One») сошёл бы за группу.
        stats[f"{lang}_participants_linked_by_name"] = link_unlinked_participants(
            battles, build_name_index(records))
    stats[f"{lang}_group_members_split"] = sum(split_group_members(b) for b in battles)
    if "characters" in records:
        character_quirks = {r["title"]: {link["target"] for item in r["fields"].get("quirks", [])
                                         for link in item["links"]}
                            for r in records["characters"]}
        for battle in battles:
            complete_participants(battle, character_quirks)
    if "arcs" in records:
        stats[f"{lang}_battle_arcs_linked"] = link_battle_arcs(
            battles, {r["title"] for r in records["arcs"]}, redirects)
    log("  сражения: " + ", ".join(f"{k.split('_', 1)[1]} {v}" for k, v in stats.items()))
    return stats


def build_entities(ru: dict[str, list[dict]], en: dict[str, list[dict]], pairs: list[dict]) -> list[dict]:
    """Снятие дублей: каждая сущность один раз, с заголовками на обоих языках, если они есть.

    uid — английский заголовок (английская вики полнее), а если английской статьи нет — русский.
    Пары, где на одном языке статья о персонаже, а на другом о причуде-тёзке (Ампивольт / Amplivolt),
    не объединяются: межъязыковая ссылка в вики здесь неточная.
    Если две русские статьи ведут на одну английскую («Собака» и «Мощные мышцы» -> Dog), это дубль
    внутри русской вики: вторая статья попадает в ru_duplicates той же сущности.
    """
    ru_kind = {r["title"]: kind for kind, records in ru.items() for r in records}
    en_kind = {r["title"]: kind for kind, records in en.items() for r in records}
    entities, used_ru, by_en = [], set(), {}
    for pair in pairs:
        ru_title = pair["ru"] if pair["ru"] in ru_kind else None
        en_title = pair["en"] if pair["en"] in en_kind else None
        if not (ru_title and en_title) or ru_title in used_ru:
            continue  # статьи без пары попадут ниже как отдельные сущности
        if ru_kind[ru_title] != en_kind[en_title]:
            continue
        used_ru.add(ru_title)
        if en_title in by_en:
            by_en[en_title].setdefault("ru_duplicates", []).append(ru_title)
            continue
        entity = {"uid": f"en:{en_title}", "kind": en_kind[en_title], "ru": ru_title, "en": en_title}
        by_en[en_title] = entity
        entities.append(entity)
    used_en = set(by_en)
    for title, kind in en_kind.items():
        if title not in used_en:
            entities.append({"uid": f"en:{title}", "kind": kind, "ru": None, "en": title})
    for title, kind in ru_kind.items():
        if title not in used_ru:
            entities.append({"uid": f"ru:{title}", "kind": kind, "ru": title, "en": None})
    return sorted(entities, key=lambda e: (e["kind"], e["uid"]))


def link_languages(ru: dict[str, list[dict]], en: dict[str, list[dict]]) -> list[dict]:
    """Пары «русская статья — английская статья» по межъязыковым ссылкам с обеих сторон.

    Ссылки на служебные страницы (некоторые статьи ссылаются на «Шаблон:...Navibox») отбрасываются.
    """
    en_titles = {r["title"]: kind for kind, records in en.items() for r in records}
    ru_titles = {r["title"]: kind for kind, records in ru.items() for r in records}
    pairs: dict[tuple[str, str], dict] = {}
    for kind, records in ru.items():
        for r in records:
            target = r["langlinks"].get("en")
            if target and not SERVICE_PAGE.match(target):
                pairs[(r["title"], target)] = {"ru": r["title"], "en": target, "kind": kind,
                                               "en_collected": target in en_titles}
    for kind, records in en.items():
        for r in records:
            target = r["langlinks"].get("ru")
            if target and not SERVICE_PAGE.match(target) and (target, r["title"]) not in pairs:
                pairs[(target, r["title"])] = {"ru": target, "en": r["title"], "kind": kind,
                                               "en_collected": True, "ru_collected": target in ru_titles}
    for pair in pairs.values():
        pair.setdefault("ru_collected", pair["ru"] in ru_titles)
        if pair["ru"] in ru_titles and pair["en"] in en_titles and ru_titles[pair["ru"]] != en_titles[pair["en"]]:
            pair["kind_mismatch"] = {"ru": ru_titles[pair["ru"]], "en": en_titles[pair["en"]]}
    return sorted(pairs.values(), key=lambda p: (p["kind"], p["ru"]))
