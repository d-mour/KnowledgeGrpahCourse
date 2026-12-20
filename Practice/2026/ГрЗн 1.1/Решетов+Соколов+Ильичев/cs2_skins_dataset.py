"""
Датасет скинов CS2: цена, название, редкость, износ, сувенир, StatTrak.

Источники:
  1) LIS-SKINS — полный JSON-прайс (каждый лот отдельно); лоты схлопываются
     в одну строку на предмет с минимальной ценой.
     Ссылку сверь с докой: https://lis-skins.stoplight.io/docs/lis-skins/l6th4ko9av64c-json-price-lists
     (раздел CS2/CSGO, «полный» прайс-лист) и при необходимости передай через --url.
  2) ByMykel/CSGO-API — каталог скинов, отсюда берём редкость и коллекцию.
     У ножей и перчаток коллекции нет — для них пишем кейсы, из которых они падают.

Запуск:
  python cs2_skins_dataset.py                       # -> cs2_skins.csv
  python cs2_skins_dataset.py --xlsx                # + cs2_skins.xlsx
  python cs2_skins_dataset.py --url <ссылка> --all  # другая ссылка, не фильтровать не-скины
"""
import argparse
import csv
import json
import re
import urllib.request

LIS_URL = "https://lis-skins.com/market_export_json/api_csgo_full.json"  # проверь в доке
CATALOG_URL = "https://raw.githubusercontent.com/ByMykel/CSGO-API/main/public/api/en/skins.json"
# Скины, у которых в каталоге нет ни коллекции, ни кейса
COLLECTION_OVERRIDES = {"M4A4 | Howl": "Huntsman Weapon Case (изъят, Contraband)"}

WEARS = ["Factory New", "Minimal Wear", "Field-Tested", "Well-Worn", "Battle-Scarred"]
WEAR_RE = re.compile(r"\((" + "|".join(WEARS) + r")\)\s*$")
# LIS-SKINS пишет фазу в названии: «★ Karambit | Doppler Phase 4 (Factory New)»
PHASE_RE = re.compile(r"^((?:Gamma )?Doppler) (Phase [1-4]|Black Pearl|Ruby|Sapphire|Emerald)$")
COLUMNS = ["name", "price", "rarity", "wear", "is_souvenir", "is_stattrak",
           "weapon", "skin", "phase", "collection", "source"]


def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read().decode("utf-8"))


def extract_items(payload):
    """Прайс может прийти списком или объектом с ключом items/data."""
    if isinstance(payload, list):
        return payload
    for key in ("items", "data", "skins"):
        if isinstance(payload.get(key), list):
            return payload[key]
    raise ValueError(f"Не нашёл список предметов, ключи: {list(payload)[:10]}")


def parse_name(name):
    wear_m = WEAR_RE.search(name)
    wear = wear_m.group(1) if wear_m else None
    base = WEAR_RE.sub("", name).strip()
    is_stattrak = "StatTrak™" in base
    is_souvenir = base.startswith("Souvenir ")
    key = base.replace("StatTrak™ ", "").replace("Souvenir ", "")  # «★ Karambit | Fade»
    weapon, _, skin = key.replace("★ ", "").partition(" | ")
    skin, phase = skin.strip() or None, None
    m = PHASE_RE.match(skin or "")
    if m:
        skin, phase = m.group(1), m.group(2)
        key = key[: key.index(" | ") + 3] + skin  # ключ каталога без фазы
    return wear, is_stattrak, is_souvenir, weapon.strip(), skin, phase, key


def unique(seq):
    return list(dict.fromkeys(seq))


def build_catalog(skins):
    """Ключ — название без износа/StatTrak/Souvenir. Фазы допплеров сливаются в одну запись."""
    catalog = {}
    for c in skins:
        e = catalog.setdefault(c["name"], {"rarity": None, "collections": [], "crates": []})
        e["rarity"] = e["rarity"] or (c.get("rarity") or {}).get("name")
        e["collections"] += [x["name"] for x in c.get("collections") or []]
        e["crates"] += [x["name"] for x in c.get("crates") or []]
    for key, e in catalog.items():
        if e["collections"]:
            e["collection"] = "; ".join(unique(e["collections"]))
        elif e["crates"]:
            e["collection"] = "; ".join(unique(e["crates"]))
        else:
            e["collection"] = COLLECTION_OVERRIDES.get(key)
    return catalog


def to_float(v):
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def build_rows(items, catalog, keep_all=False, source="lis-skins"):
    """Одна строка на предмет (название + износ), цена — минимальная среди лотов."""
    best = {}
    for it in items:
        name = it.get("name") or it.get("market_hash_name")
        price = to_float(it.get("price"))
        if not name or price is None:
            continue
        if name in best:
            best[name]["price"] = min(best[name]["price"], price)
            continue
        wear, st, sv, weapon, skin, phase, key = parse_name(name)
        cat = catalog.get(key)
        if not keep_all and wear is None and cat is None:
            continue  # стикеры, кейсы, агенты и т.п.
        best[name] = {
            "name": name,
            "price": price,
            "rarity": cat["rarity"] if cat else None,
            "wear": wear,
            "is_souvenir": sv,
            "is_stattrak": st,
            "weapon": weapon,
            "skin": skin,
            "phase": phase,
            "collection": cat["collection"] if cat else None,
            "source": source,
        }
    return list(best.values())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=LIS_URL)
    ap.add_argument("--out", default="cs2_skins")
    ap.add_argument("--xlsx", action="store_true")
    ap.add_argument("--all", action="store_true", help="не отбрасывать предметы без износа")
    args = ap.parse_args()

    print("Качаю каталог (редкость, коллекции)...")
    catalog = build_catalog(fetch_json(CATALOG_URL))
    print("Качаю прайс LIS-SKINS (файл большой, подожди)...")
    items = extract_items(fetch_json(args.url))
    rows = build_rows(items, catalog, keep_all=args.all)
    print(f"Лотов в прайсе: {len(items)}, предметов в датасете: {len(rows)}")

    with open(args.out + ".csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    print(f"Готово: {args.out}.csv")

    if args.xlsx:
        from openpyxl import Workbook
        wb = Workbook(write_only=True)
        ws = wb.create_sheet("skins")
        ws.append(COLUMNS)
        for r in rows:
            ws.append([r[c] for c in COLUMNS])
        wb.save(args.out + ".xlsx")
        print(f"Готово: {args.out}.xlsx")


if __name__ == "__main__":
    main()
