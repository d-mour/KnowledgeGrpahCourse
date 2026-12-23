"""Парсер внутриигровой Civilopedia Civilization VI (базовая игра) — без сайта, из официальных файлов игры.

Как устроена Civilopedia в самой игре:
  Civilopedia.xml — разделы, статические страницы и SQL-запросы, которыми игра строит страницы
                    из своей базы (по странице на каждую технологию, здание, курс…);
  Vanilla_ru_RU.xml — тексты статей: LOC_PEDIA_<РАЗДЕЛ>_PAGE_<СТРАНИЦА>_CHAPTER_<ГЛАВА>_PARA_<N>.
Парсер повторяет это: грузит игровые таблицы в SQLite, выполняет те же запросы и собирает главы.

Запуск:  python -X utf8 scripts/build_civilopedia.py
Выход:   civilopedia/civilopedia_ru.json
"""
import json
import re
import sqlite3
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "civ6-base"
OUT = ROOT / "civilopedia" / "civilopedia_ru.json"
RES = "https://civ6-kg.example/resource/"
SKIP_FILES = {"Civilopedia.xml", "Vanilla_ru_RU.xml"}


# ---------------------------------------------------------------- игровая база в SQLite
def rows_of(element):
    for row in element.findall("Row"):
        values = dict(row.attrib)
        for child in row:
            values[child.tag] = (child.text or "").strip()
        yield values


def to_sql_value(v):
    return {"true": 1, "false": 0}.get(v.lower(), v)  # в файлах игры встречаются и true, и True


def load_game_db():
    db = sqlite3.connect(":memory:")
    columns = {}  # таблица -> {имя_в_нижнем_регистре: имя}
    for path in sorted(DATA.glob("*.xml")):
        if path.name in SKIP_FILES:
            continue
        for table in ET.parse(path).getroot():
            name = table.tag
            for values in rows_of(table):
                cols = columns.setdefault(name, {})
                if not cols:
                    db.execute(f'CREATE TABLE "{name}" (_dummy)')
                for c in values:
                    if c.lower() not in cols:
                        cols[c.lower()] = c
                        db.execute(f'ALTER TABLE "{name}" ADD COLUMN "{c}"')
                keys = list(values)
                db.execute(f'INSERT INTO "{name}" ({", ".join(chr(34) + k + chr(34) for k in keys)}) '
                           f'VALUES ({", ".join("?" * len(keys))})', [to_sql_value(values[k]) for k in keys])
    # Булевы столбцы в XML часто опущены (значение по умолчанию false) — в базе игры там 0
    for name, cols in columns.items():
        for c in cols.values():
            distinct = {r[0] for r in db.execute(f'SELECT DISTINCT "{c}" FROM "{name}" WHERE "{c}" IS NOT NULL')}
            if distinct and distinct <= {0, 1}:
                db.execute(f'UPDATE "{name}" SET "{c}" = 0 WHERE "{c}" IS NULL')
    return db


# ---------------------------------------------------------------- тексты
def load_texts():
    texts = {}
    for node in ET.parse(DATA / "Vanilla_ru_RU.xml").getroot().iter():
        tag, body = node.attrib.get("Tag"), node.find("Text")
        if tag and body is not None and body.text:
            texts[tag] = body.text
    return texts


TEXTS = load_texts()


def clean(text, name=False):
    if text is None:
        return None
    if name:
        text = text.split("|")[0]  # первая падежная форма
    text = text.replace("[NEWLINE]", "\n")
    text = re.sub(r"\[ICON_\w+\]", "", text)
    text = re.sub(r"\[[^\]]*\]", "", text)
    return re.sub(r"[ \t]+", " ", text).strip()


def tr(key, name=False):
    return clean(TEXTS.get(key), name) if key else None


# ---------------------------------------------------------------- Civilopedia
pedia = ET.parse(DATA / "Civilopedia.xml").getroot()


def pedia_rows(table):
    for section in pedia.iter(table):
        for values in rows_of(section):
            # в файле игры встречается и SectionId, и SectionID
            yield {("SectionId" if k.lower() == "sectionid" else k): v for k, v in values.items()}


def chapters_for(section, page, layout, layout_chapters):
    prefix = f"LOC_PEDIA_{section}_PAGE_{page}_CHAPTER_"
    chapter_ids = [c for c in layout_chapters.get(layout, [])]
    # главы, которые есть в текстах, но не объявлены в макете (например, INTRO у концепций)
    for key in TEXTS:
        if key.startswith(prefix):
            cid = re.match(r"([A-Z]+)_", key[len(prefix):])
            if cid and cid.group(1) not in chapter_ids:
                chapter_ids.append(cid.group(1))
    chapters = []
    for cid in chapter_ids:
        base = prefix + cid
        paragraphs, n = [], 1
        while base + f"_PARA_{n}" in TEXTS:
            paragraphs.append(tr(base + f"_PARA_{n}"))
            n += 1
        if base + "_BODY" in TEXTS:
            paragraphs.insert(0, tr(base + "_BODY"))
        if paragraphs:
            chapters.append({"id": cid, "title": tr(base + "_TITLE"), "paragraphs": paragraphs})
    return chapters


def build():
    db = load_game_db()
    layout_chapters = {}
    for r in sorted(pedia_rows("CivilopediaPageLayoutChapters"), key=lambda r: int(r.get("SortIndex", 0))):
        layout_chapters.setdefault(r["PageLayoutId"], []).append(r["ChapterId"])

    game_ids = {r[0] for t in ("Types",) for r in db.execute('SELECT Type FROM "Types"')}

    sections = {}
    for r in sorted(pedia_rows("CivilopediaSections"), key=lambda r: int(r.get("SortIndex", 0))):
        sections[r["SectionId"]] = {"id": r["SectionId"], "name": tr(r["Name"], name=True), "groups": {}, "pages": []}

    for r in pedia_rows("CivilopediaPageGroups"):
        if r["SectionId"] in sections:
            sections[r["SectionId"]]["groups"][r["PageGroupId"]] = tr(r["Name"], name=True)
    for r in pedia_rows("CivilopediaPageGroupQueries"):
        for gid, gname, *_ in db.execute(r["SQL"]):
            sections[r["SectionId"]]["groups"].setdefault(gid, tr(gname, name=True))

    pages = [(r["SectionId"], r["PageId"], r.get("PageGroupId"), r["PageLayoutId"], r.get("Name"))
             for r in pedia_rows("CivilopediaPages")]
    failed = []
    for r in pedia_rows("CivilopediaPageQueries"):
        try:
            cur = db.execute(r["SQL"])
        except sqlite3.Error as e:
            failed.append((r["SectionId"], str(e)))
            continue
        cols = [d[0].lower() for d in cur.description]
        for values in cur:
            v = dict(zip(cols, values))
            pages.append((r["SectionId"], v["pageid"], v.get("pagegroupid"), v["pagelayoutid"], v.get("name")))

    for section, page, group, layout, name in pages:
        if section not in sections:
            continue
        entry = {"id": page, "name": tr(name, name=True), "group": group, "layout": layout,
                 "chapters": chapters_for(section, page, layout, layout_chapters)}
        if page in game_ids:
            entry["iri"] = RES + page  # ссылка на объект в графе знаний (если он там есть)
        if section == "LEADERS":
            for extra in ("TITLE", "SUBTITLE", "QUOTE"):
                text = tr(f"LOC_PEDIA_LEADERS_PAGE_{page}_{extra}")
                if text:
                    entry[extra.lower()] = text
        sections[section]["pages"].append(entry)

    result = {"source": "Civilization VI (базовая игра): Civilopedia.xml + Vanilla_ru_RU.xml",
              "sections": list(sections.values())}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")

    total = sum(len(s["pages"]) for s in sections.values())
    with_text = sum(1 for s in sections.values() for p in s["pages"] if p["chapters"])
    print(f"{OUT.relative_to(ROOT)}: разделов {len(sections)}, страниц {total}, с текстом {with_text}")
    for s in sections.values():
        print(f"  {s['id']:<15} {s['name'] or '':<28} страниц {len(s['pages']):>4}, "
              f"с текстом {sum(1 for p in s['pages'] if p['chapters']):>4}")
    for section, err in failed:
        print(f"  ! запрос раздела {section} не выполнился: {err}")


if __name__ == "__main__":
    build()
