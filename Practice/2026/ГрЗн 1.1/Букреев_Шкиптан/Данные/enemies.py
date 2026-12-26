#!/usr/bin/env python3
"""
Парсер таблицы противников Clair Obscur: Expedition 33 -> CSV.

Использование:
    pip install requests beautifulsoup4
    python parse_enemies.py                      # скачает https://expedition33.wiki.fextralife.com/Enemies
    python parse_enemies.py enemies.html out.csv # или возьмёт локально сохранённую страницу

Колонки: name, weaknesses, resistances, nullified, absorbed, url
Несколько стихий в одной ячейке разделяются через ";". "n/a" -> пустая ячейка.
Слово " Damage" у стихий убирается (Ice Damage -> Ice).
"""
import csv
import re
import sys
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE = "https://expedition33.wiki.fextralife.com"
URL = BASE + "/Enemies"
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) university-project-parser"}

# заголовок столбца на сайте -> колонка в CSV
COLUMNS = {
    "Weaknesses": "weaknesses",
    "Resistances": "resistances",
    "Nullified Elements": "nullified",
    "Absorbed Elements": "absorbed",
}
FIELDS = ["name"] + list(COLUMNS.values()) + ["url"]


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def norm_element(s: str) -> str:
    return clean(re.sub(r"\bDamage\b", "", s))


def cell_values(td) -> str:
    """Список стихий из ячейки через ';'."""
    items = [norm_element(a.get_text()) for a in td.find_all("a")]
    if not items:
        text = clean(td.get_text(" "))
        if text.lower() in ("", "n/a", "-"):
            return ""
        items = [norm_element(x) for x in re.split(r"[,/;]", text)]
    # убрать пустые и дубли, сохранив порядок
    out = []
    for i in items:
        if i and i.lower() != "n/a" and i not in out:
            out.append(i)
    return ";".join(out)


def load_html(src):
    if src and Path(src).exists():
        return Path(src).read_text(encoding="utf-8")
    r = requests.get(URL, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.text


def parse(html: str):
    soup = BeautifulSoup(html, "html.parser")
    rows = []
    for table in soup.select("table.wikitable"):
        headers = [clean(th.get_text()) for th in table.select("thead th")]
        if not headers:
            first = table.find("tr")
            headers = [clean(c.get_text()) for c in first.find_all(["th", "td"])] if first else []
        if "Enemy Name" not in headers:
            continue
        idx = {h: i for i, h in enumerate(headers)}
        for tr in table.select("tbody tr"):
            tds = tr.find_all("td", recursive=False)
            if len(tds) < len(headers):
                continue
            name_td = tds[idx["Enemy Name"]]
            link = name_td.find("a", href=True)
            row = {
                "name": clean(link.get_text()) if link else clean(name_td.get_text()),
                "url": BASE + link["href"] if link else "",
            }
            for site_col, csv_col in COLUMNS.items():
                row[csv_col] = cell_values(tds[idx[site_col]]) if site_col in idx else ""
            if row["name"]:
                rows.append(row)
    return rows


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else None
    out = sys.argv[2] if len(sys.argv) > 2 else "enemies.csv"
    rows = parse(load_html(src))
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"Готово: {len(rows)} противников -> {out}")


if __name__ == "__main__":
    main()