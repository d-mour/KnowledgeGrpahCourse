#!/usr/bin/env python3
"""
Парсер оружия Clair Obscur: Expedition 33 (expedition33.wiki.fextralife.com) -> CSV.

Использование:
    pip install requests beautifulsoup4
    python parse_weapons.py weapons_list.html weapons.csv

weapons_list.html - локально сохранённый фрагмент со списком оружия (2-й файл).
Страницы отдельных оружий скачиваются и кешируются в папке ./cache.
Значения берутся из инфобокса страницы - он показывает оружие на 33 уровне.
"""
import csv
import re
import sys
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE = "https://expedition33.wiki.fextralife.com"
CACHE = Path("cache")
DELAY = 1.0  # пауза между запросами, сек
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) university-project-parser"}

# Заголовок h3 в списке -> имя персонажа в CSV (правьте как нужно)
CHARACTERS = [
    ("Gustave", "Verso"),  # оружие Густава/Версо - пишем Версо
    ("Verso", "Verso"),
    ("Lune", "Lune"),
    ("Maelle", "Maelle"),
    ("Sciel", "Sciel"),
    ("Monoco", "Monoco"),
]
ATTRS = ["Might", "Agility", "Defense", "Vitality", "Luck"]
PASSIVE_LEVELS = [4, 10, 20]

FIELDS = (
    ["name", "character", "level", "power", "element"]
    + [a.lower() for a in ATTRS]
    + [f"passive_lvl{l}" for l in PASSIVE_LEVELS]
    + ["passive_other", "url"]
)


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def character_for(heading: str):
    for key, ru in CHARACTERS:
        if key in heading:
            return ru
    return None


def parse_list(path: str):
    """Список (название, персонаж, url) из локального файла."""
    soup = BeautifulSoup(Path(path).read_text(encoding="utf-8"), "html.parser")
    result, seen = [], set()
    for h3 in soup.select("h3.special"):
        char = character_for(h3.get_text())
        if not char:
            continue
        for sib in h3.find_next_siblings():
            if sib.name == "h3":
                break
            for h4 in sib.select("h4"):
                # в h4 две ссылки: картинка и текст; берём ту, что с текстом
                link = next((a for a in h4.find_all("a", href=True) if clean(a.get_text())), None)
                if not link:
                    continue
                key = (char, link["href"])
                if key in seen:
                    continue
                seen.add(key)
                result.append((clean(link.get_text()), char, BASE + link["href"]))
    return result


def fetch(url: str) -> str:
    CACHE.mkdir(exist_ok=True)
    f = CACHE / (re.sub(r"[^\w()\-]", "_", url.split("/")[-1]) + ".html")
    if f.exists():
        return f.read_text(encoding="utf-8")
    for attempt in range(3):
        try:
            r = requests.get(url, headers=HEADERS, timeout=30)
            r.raise_for_status()
            f.write_text(r.text, encoding="utf-8")
            time.sleep(DELAY)
            return r.text
        except requests.RequestException as e:
            print(f"  ошибка {e}, попытка {attempt + 1}/3", file=sys.stderr)
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"не удалось скачать {url}")


def parse_weapon(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    box = soup.select_one("table.equipment_weapons")
    if box is None:
        raise ValueError("инфобокс не найден")
    d = {}

    # уровень
    lvl = box.select_one(".infoboxlevel")
    m = re.search(r"(\d+)", lvl.get_text()) if lvl else None
    d["level"] = int(m.group(1)) if m else ""

    # сила и скейлинг атрибутов
    for tr in box.select("tbody tr"):
        tds = tr.find_all("td", recursive=False)
        if tds and "Power" in tds[0].get_text():
            m = re.search(r"Power\s*(\d+)", clean(tds[0].get_text(" ")))
            d["power"] = int(m.group(1)) if m else ""
            for td in tds[1:]:
                m = re.match(r"^(\w+)\s+([SABCDE])\b", clean(td.get_text(" ")))
                if m and m.group(1) in ATTRS:
                    d[m.group(1).lower()] = m.group(2)

    # стихия: сначала из списка "Weapon Element", иначе из иконки инфобокса
    element = ""
    for li in soup.select("li"):
        if "Weapon Element" in li.get_text():
            a = li.find("a", href=re.compile(r"_Damage$"))
            if a:
                element = clean(a.get_text()).replace(" Damage", "")
            break
    if not element:
        img = box.select_one("td.element img")
        m = re.search(r"([A-Za-z]+)-element-icon", img["src"]) if img else None
        element = m.group(1).capitalize() if m else ""
    d["element"] = element

    # особые свойства (строки "LEVEL N" + описание)
    other = []
    for tr in box.select("tbody tr"):
        tds = tr.find_all("td", recursive=False)
        if len(tds) == 2 and "LEVEL" in tds[0].get_text():
            m = re.search(r"(\d+)", tds[0].get_text())
            if not m:
                continue
            lv, text = int(m.group(1)), clean(tds[1].get_text(" "))
            if lv in PASSIVE_LEVELS:
                d[f"passive_lvl{lv}"] = text
            else:
                other.append(f"[{lv}] {text}")
    d["passive_other"] = " | ".join(other)

    # название
    h2 = box.select_one("h2")
    d["name_page"] = clean(h2.get_text()) if h2 else ""
    return d


def main():
    list_path = sys.argv[1] if len(sys.argv) > 1 else "weapons.html"
    out_path = sys.argv[2] if len(sys.argv) > 2 else "weapons.csv"

    weapons = parse_list(list_path)
    print(f"В списке найдено оружия: {len(weapons)}")

    rows = []
    for i, (name, char, url) in enumerate(weapons, 1):
        print(f"[{i}/{len(weapons)}] {name} ({char})")
        try:
            data = parse_weapon(fetch(url))
        except Exception as e:
            print(f"  ПРОПУСК: {e}", file=sys.stderr)
            continue
        if data["level"] != 33:
            print(f"  внимание: уровень в инфобоксе {data['level']}, не 33", file=sys.stderr)
        row = {k: data.get(k, "") for k in FIELDS}
        row.update(name=name, character=char, url=url)
        rows.append(row)

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"Готово: {len(rows)} строк -> {out_path}")


if __name__ == "__main__":
    main()