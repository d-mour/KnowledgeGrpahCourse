"""Сборка структурированного датасета UFC из сырых источников.

Вход (data/raw):
  ufc_*.csv                         — выгрузка UFCStats.com (github.com/Greco1899/scrape_ufc_stats)
  wikidata/ufc_fighters_wikidata.csv      — бойцы с UFC athlete ID (P9722) из Wikidata
  wikidata/mma_fighters_sherdog_wikidata.csv — бойцы ММА с Sherdog ID (P2818) из Wikidata
  ufc_com_rankings.html             — страница https://www.ufc.com/rankings

Выход (data/processed):
  fighters.csv, events.csv, fights.csv, wins.csv,
  weight_classes.csv, countries.csv, rankings.csv, fighter_countries.csv
Сохраняются только поля, которые отражены в онтологии (ontology/ufc-ontology.ttl),
плюс идентификаторы и ссылки на источник записи.
"""

import html
import re
import unicodedata
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"
RANKINGS_DATE = "2026-10-22"  # дата загрузки страницы рейтингов UFC.com

# Имена из таблицы боёв, которые в справочнике бойцов UFCStats записаны иначе.
# Проверено вручную: у кандидата из справочника нет других боёв под своим именем,
# весовая категория совпадает.
NAME_ALIASES = {
    "Shem Rock": "Shaqueme Rock",
    "Ilimbek Akylbek": "Ilimbek Akylbek Uulu",
    "Patricio Pitbull": "Patricio Freire",
    "Zach Reese": "Zachary Reese",
    "Waldo Cortes Acosta": "Waldo Cortes-Acosta",
    "YiSak Lee": "Yi Sak Lee",
    "Sean King III": "Sean King",
    "Mahammadali Osmanli": "Mehemmedeli Osmanli",
    "Michael Aswell Jr.": "Michael Aswell",
    "Levi Rodrigues Jr.": "Levi Rodrigues",
    "Cam Nelson": "Cameron Nelson",
    "Ben Johnston": "Benjamin Donovan Johnston",
    "Rafael Cerquiera": "Rafael Cerqueira",
    "Nick Galanti": "Nicholas Galanti",
    "Hector Santiago": "Hector de Sousa Santiago",
    "Muhammad Saidov": "Muhammad Said",
    "Kai Kamaka III": "Kai Kamaka",
}

# Весовые категории: (id, название, пол, лимит в фунтах)
WEIGHT_CLASSES = [
    ("Flyweight", "Flyweight", "male", 125),
    ("Bantamweight", "Bantamweight", "male", 135),
    ("Featherweight", "Featherweight", "male", 145),
    ("Lightweight", "Lightweight", "male", 155),
    ("Welterweight", "Welterweight", "male", 170),
    ("Middleweight", "Middleweight", "male", 185),
    ("LightHeavyweight", "Light Heavyweight", "male", 205),
    ("Heavyweight", "Heavyweight", "male", 265),
    ("WomensStrawweight", "Women's Strawweight", "female", 115),
    ("WomensFlyweight", "Women's Flyweight", "female", 125),
    ("WomensBantamweight", "Women's Bantamweight", "female", 135),
    ("WomensFeatherweight", "Women's Featherweight", "female", 145),
    ("CatchWeight", "Catch Weight", None, None),
    ("OpenWeight", "Open Weight", None, None),
]
WC_BY_LABEL = {label: wid for wid, label, _, _ in WEIGHT_CLASSES}
WC_LIMIT = {wid: lim for wid, _, _, lim in WEIGHT_CLASSES}

METHODS = {
    "KO/TKO": "KO_TKO",
    "Submission": "Submission",
    "TKO - Doctor's Stoppage": "DoctorStoppage",
    "Decision - Unanimous": "UnanimousDecision",
    "Decision - Split": "SplitDecision",
    "Decision - Majority": "MajorityDecision",
    "DQ": "Disqualification",
    "Overturned": "Overturned",
    "Could Not Continue": "CouldNotContinue",
    "Other": "OtherMethod",
}

# Страны проведения турниров -> ISO 3166-1 alpha-3
EVENT_COUNTRY_ISO = {
    "USA": "USA", "Brazil": "BRA", "Canada": "CAN", "United Kingdom": "GBR",
    "United Arab Emirates": "ARE", "Australia": "AUS", "China": "CHN", "Mexico": "MEX",
    "Japan": "JPN", "Singapore": "SGP", "Sweden": "SWE", "Germany": "DEU", "France": "FRA",
    "New Zealand": "NZL", "Russia": "RUS", "Ireland": "IRL", "Azerbaijan": "AZE",
    "Saudi Arabia": "SAU", "South Korea": "KOR", "Poland": "POL", "Netherlands": "NLD",
    "Serbia": "SRB", "Qatar": "QAT", "Denmark": "DNK", "Uruguay": "URY",
    "Czech Republic": "CZE", "Argentina": "ARG", "Chile": "CHL", "Croatia": "HRV",
    "Philippines": "PHL", "Puerto Rico": "PRI",
}
COUNTRY_NAME_FIX = {"USA": "United States"}

# Исправления по Википедии — найдены сверкой scripts/verify_sources.py.
WIKI = "https://en.wikipedia.org/wiki/"
# Победы, которые UFCStats показывает, но которые отменены из-за допинга (No Contest)
OVERTURNED = {
    "d2105d00baa3e15e": WIKI + "UFC_Fight_Night:_Hunt_vs._Mir",              # Andrade vs. Walsh, станозолол
    "7ffdaa44fc8d111b": WIKI + "UFC_Fight_Night:_Strickland_vs._Hernandez",  # Idiris vs. Osbourne, диуретик
}
# UFC 1 (12.11.1993) отсутствует в выгрузке UFCStats; бои взяты из статьи «UFC 1»
UFC1 = {"event_id": "wp-ufc-1", "name": "UFC 1: The Beginning", "date": "1993-11-12",
        "city": "Denver", "country_code": "USA", "source": "Wikipedia", "source_url": WIKI + "UFC_1"}
UFC1_BOUTS = [  # победитель, проигравший, метод, время, финал турнира
    ("Gerard Gordeau", "Teila Tuli", "KO_TKO", "0:26", False),
    ("Kevin Rosier", "Zane Frazier", "KO_TKO", "4:20", False),
    ("Royce Gracie", "Art Jimmerson", "Submission", "2:18", False),
    ("Ken Shamrock", "Patrick Smith", "Submission", "1:49", False),
    ("Gerard Gordeau", "Kevin Rosier", "KO_TKO", "0:59", False),
    ("Royce Gracie", "Ken Shamrock", "Submission", "0:57", False),
    ("Jason DeLucia", "Trent Jenkins", "Submission", "0:52", False),
    ("Royce Gracie", "Gerard Gordeau", "Submission", "1:44", True),
]


def norm_name(s: str) -> str:
    """Имя для сопоставления: без диакритики, регистра, пунктуации и суффиксов Jr./III."""
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z ]", " ", s.lower())
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b", " ", s)
    return " ".join(s.split())


def slugify(s: str) -> str:
    return norm_name(s).replace(" ", "-")


def last_id(url: str) -> str:
    return str(url).rstrip("/").split("/")[-1]


def feet_inches_to_cm(v):
    m = re.match(r"(\d+)' (\d+)\"", str(v))
    return round((int(m[1]) * 12 + int(m[2])) * 2.54, 1) if m else None


def inches_to_cm(v):
    m = re.match(r"([\d.]+)\"", str(v))
    return round(float(m[1]) * 2.54, 1) if m else None


def lbs(v):
    m = re.match(r"([\d.]+) lbs", str(v))
    return float(m[1]) if m else None


def parse_date(v):
    d = pd.to_datetime(v, format="mixed", errors="coerce")
    return None if pd.isna(d) else d.date().isoformat()


def clock_to_seconds(v):
    m = re.match(r"(\d+):(\d+)", str(v))
    return int(m[1]) * 60 + int(m[2]) if m else None


def parse_weight_class(raw: str):
    """'UFC Interim Bantamweight Title Bout' -> (Bantamweight, 'interim')"""
    s = raw.strip()
    if "Tournament" in s:
        kind = "tournament"
    elif "Interim" in s:
        kind = "interim"
    elif "Title" in s or "Championship" in s:
        kind = "undisputed"
    else:
        kind = None
    # ищем самое длинное название категории внутри строки
    # ("Ultimate Fighter Brazil 3 Middleweight Tournament Title Bout" -> Middleweight)
    wc = None
    if "Super Heavyweight" not in s:
        for label in sorted(WC_BY_LABEL, key=len, reverse=True):
            if label in s:
                wc = WC_BY_LABEL[label]
                break
    # ранние турниры UFC проходили без весовых категорий
    return wc or "OpenWeight", kind


# ---------------------------------------------------------------- бойцы
def build_fighters():
    tott = pd.read_csv(RAW / "ufc_fighter_tott.csv")
    det = pd.read_csv(RAW / "ufc_fighter_details.csv")
    f = tott.merge(det, on="URL", how="left")
    f["fighter_id"] = f.URL.map(last_id)
    out = pd.DataFrame({
        "fighter_id": f.fighter_id,
        "name": f.FIGHTER.str.strip(),
        "first_name": f.FIRST,
        "last_name": f.LAST,
        "birth_date": f.DOB.map(parse_date),
        "height_cm": f.HEIGHT.map(feet_inches_to_cm),
        "reach_cm": f.REACH.map(inches_to_cm),
        "weight_lbs": f.WEIGHT.map(lbs),
        "stance": f.STANCE.str.replace(" ", "", regex=False),
        "ufcstats_url": f.URL,
    })
    return out


def resolve_fighter(name, wc_id, by_name, fighters):
    """Имя в бою -> fighter_id. Тёзки различаются по весу, ближайшему к лимиту категории."""
    name = NAME_ALIASES.get(name, name)
    ids = by_name.get(name, [])
    if len(ids) == 1:
        return ids[0]
    if not ids:
        return None
    limit = WC_LIMIT.get(wc_id)
    w = fighters.set_index("fighter_id").weight_lbs
    return min(ids, key=lambda i: abs((w[i] if pd.notna(w[i]) else 999) - (limit or 0)))


# ---------------------------------------------------------------- турниры
def build_events():
    e = pd.read_csv(RAW / "ufc_event_details.csv")
    loc = e.LOCATION.fillna("").str.split(",")
    country = loc.str[-1].str.strip()
    return pd.DataFrame({
        "event_id": e.URL.map(last_id),
        "name": e.EVENT.str.strip(),
        "date": e.DATE.map(parse_date),
        "city": loc.str[0].str.strip(),
        "country_code": country.map(EVENT_COUNTRY_ISO),
        "ufcstats_url": e.URL,
    })


# ---------------------------------------------------------------- бои
def build_fights(fighters, events):
    r = pd.read_csv(RAW / "ufc_fight_results.csv")
    r["EVENT"] = r.EVENT.str.strip()
    ev_by_name = dict(zip(events.name, events.event_id))
    # одна и та же карта встречается под двумя названиями (UFC Fight Night / Noche UFC):
    # оставляем строку, чьё название есть в списке турниров
    r["has_event"] = r.EVENT.isin(ev_by_name)
    r = r.sort_values("has_event", ascending=False).drop_duplicates("URL").sort_index()

    by_name = fighters.groupby("name").fighter_id.apply(list).to_dict()
    extra = {}  # бойцы, которых нет в справочнике UFCStats

    def fid(name, wc):
        i = resolve_fighter(name, wc, by_name, fighters)
        if i is None:
            i = extra.setdefault(name, "x-" + slugify(name))
        return i

    rows = []
    for _, x in r.iterrows():
        a, b = [s.strip() for s in re.split(r"\s+vs\.\s+", x.BOUT.strip())]
        wc, title = parse_weight_class(x.WEIGHTCLASS)
        fa, fb = fid(a, wc), fid(b, wc)
        res = x.OUTCOME.strip()
        winner = loser = None
        if res == "W/L":
            winner, loser, outcome = fa, fb, "Win"
        elif res == "L/W":
            winner, loser, outcome = fb, fa, "Win"
        elif res == "D/D":
            outcome = "Draw"
        else:
            outcome = "NoContest"
        rows.append({
            "fight_id": last_id(x.URL),
            "event_id": ev_by_name.get(x.EVENT),
            "event_name": x.EVENT,
            "fighter_a_id": fa,
            "fighter_b_id": fb,
            "fighter_a": a,
            "fighter_b": b,
            "outcome": outcome,
            "winner_id": winner,
            "loser_id": loser,
            "weight_class": wc,
            "title_fight": title,
            "method": METHODS.get(str(x.METHOD).strip()),
            "end_round": x.ROUND,
            "end_time_seconds": clock_to_seconds(x.TIME),
            "ufcstats_url": x.URL,
        })
    fights = pd.DataFrame(rows)

    # турниры, которых нет в списке (новые карты): создаём запись по названию
    missing = fights[fights.event_id.isna()].event_name.unique()
    new_events = pd.DataFrame({"event_id": ["x-" + slugify(n) for n in missing], "name": missing})
    fights.loc[fights.event_id.isna(), "event_id"] = fights.event_name.map(dict(zip(new_events.name, new_events.event_id)))
    events = pd.concat([events, new_events], ignore_index=True)
    fights = fights.merge(events[["event_id", "date"]], on="event_id", how="left")
    fights = fights.rename(columns={"date": "date"}).sort_values(["date", "fight_id"])

    extra_df = pd.DataFrame({"fighter_id": list(extra.values()), "name": list(extra.keys())})
    fighters = pd.concat([fighters, extra_df], ignore_index=True)
    fights["source"] = "UFCStats"
    events["source"] = "UFCStats"
    return fights, fighters, events


def apply_wikipedia_fixes(fights, events, fighters):
    """Исправления, найденные сверкой с Википедией: отменённые победы и пропущенный UFC 1."""
    over = fights.fight_id.isin(OVERTURNED)
    fights.loc[over, ["outcome", "method"]] = ["NoContest", "Overturned"]
    fights.loc[over, ["winner_id", "loser_id"]] = None
    fights.loc[over, "source"] = "UFCStats; исход исправлен по Wikipedia"
    fights.loc[over, "source_url"] = fights.loc[over, "fight_id"].map(OVERTURNED)

    by_name = dict(zip(fighters.name, fighters.fighter_id))
    rows = []
    for i, (w, l, method, t, final) in enumerate(UFC1_BOUTS, 1):
        rows.append({
            "fight_id": f"wp-ufc-1-{i}", "event_id": UFC1["event_id"], "event_name": UFC1["name"],
            "fighter_a_id": by_name[w], "fighter_b_id": by_name[l], "fighter_a": w, "fighter_b": l,
            "outcome": "Win", "winner_id": by_name[w], "loser_id": by_name[l],
            "weight_class": "OpenWeight", "title_fight": "tournament" if final else None, "method": method,
            "end_round": 1, "end_time_seconds": clock_to_seconds(t), "ufcstats_url": None, "date": UFC1["date"],
            "source": "Wikipedia", "source_url": UFC1["source_url"],
        })
    fights = pd.concat([pd.DataFrame(rows), fights], ignore_index=True)
    events = pd.concat([pd.DataFrame([UFC1]), events], ignore_index=True)
    print(f"исправлено по Википедии: {over.sum()} отменённые победы, добавлен UFC 1 ({len(rows)} боёв)")
    return fights, events


def add_records(fighters, fights):
    def count(col, mask=None):
        s = fights if mask is None else fights[mask]
        return s[col].value_counts()

    wins, losses = count("winner_id"), count("loser_id")
    part = pd.concat([fights[["fighter_a_id", "outcome"]].rename(columns={"fighter_a_id": "f"}),
                      fights[["fighter_b_id", "outcome"]].rename(columns={"fighter_b_id": "f"})])
    draws = part[part.outcome == "Draw"].f.value_counts()
    ncs = part[part.outcome == "NoContest"].f.value_counts()
    title = fights[fights.title_fight.isin(["undisputed", "interim"])]
    und = set(title[title.title_fight == "undisputed"].winner_id.dropna())
    inter = set(title[title.title_fight == "interim"].winner_id.dropna())
    fighters["ufc_wins"] = fighters.fighter_id.map(wins).fillna(0).astype(int)
    fighters["ufc_losses"] = fighters.fighter_id.map(losses).fillna(0).astype(int)
    fighters["ufc_draws"] = fighters.fighter_id.map(draws).fillna(0).astype(int)
    fighters["ufc_no_contests"] = fighters.fighter_id.map(ncs).fillna(0).astype(int)
    fighters["is_champion"] = fighters.fighter_id.isin(und)
    fighters["is_interim_champion"] = fighters.fighter_id.isin(inter)
    return fighters


# ---------------------------------------------------------------- Wikidata
def link_wikidata(fighters):
    ufc = pd.read_csv(RAW / "wikidata" / "ufc_fighters_wikidata.csv")
    sher = pd.read_csv(RAW / "wikidata" / "mma_fighters_sherdog_wikidata.csv")
    wd = pd.concat([ufc, sher], ignore_index=True)
    wd["qid"] = wd.p.map(last_id)
    wd["dob"] = wd.dob.str[:10]
    wd["n"] = wd.label.map(norm_name)

    info = wd.groupby("qid").agg(
        label=("label", "first"), dob=("dob", "first"), n=("n", "first"),
        article=("article", "first"), ufc_slug=("ufcId", "first"),
    )
    by_slug = info.dropna(subset=["ufc_slug"]).reset_index().groupby("ufc_slug").qid.apply(list)
    by_n = info.reset_index().groupby("n").qid.apply(list)

    qids = []
    for _, f in fighters.iterrows():
        nn, dob = norm_name(f["name"]), f.birth_date
        cands = set(by_slug.get(slugify(f["name"]), [])) | set(by_n.get(nn, []))
        pick = None
        if dob and isinstance(dob, str):
            same = [q for q in cands if info.dob[q] == dob]
            if len(same) == 1:
                pick = same[0]
        if pick is None:
            # без совпадения по дате принимаем только однозначного бойца с UFC athlete ID,
            # у которого дата не противоречит
            ufc_c = [q for q in cands if pd.notna(info.ufc_slug[q])
                     and (not isinstance(dob, str) or pd.isna(info.dob[q]))]
            if len(ufc_c) == 1 and len(cands) == 1:
                pick = ufc_c[0]
        qids.append(pick)
    fighters["wikidata_id"] = qids
    # одному Q-id может соответствовать только один боец
    dup = fighters.wikidata_id.notna() & fighters.wikidata_id.duplicated(keep=False)
    fighters.loc[dup, "wikidata_id"] = None
    fighters["wikipedia_url"] = fighters.wikidata_id.map(info.article)
    fighters["ufc_com_slug"] = fighters.wikidata_id.map(info.ufc_slug)

    # гражданство: может быть несколько стран
    cc = wd.dropna(subset=["countryCode"])[["qid", "countryLabel", "countryCode"]].drop_duplicates()
    fc = fighters[["fighter_id", "wikidata_id"]].dropna().merge(cc, left_on="wikidata_id", right_on="qid")
    fc = fc.rename(columns={"countryCode": "country_code", "countryLabel": "country"})[["fighter_id", "country_code", "country"]]
    return fighters, fc


# ---------------------------------------------------------------- рейтинги UFC.com
def parse_rankings(fighters):
    h = (RAW / "ufc_com_rankings.html").read_text(encoding="utf8")
    exact = dict(zip(fighters.ufc_com_slug, fighters.fighter_id))  # ID UFC.com из Wikidata
    by_slug, by_n = {}, {}
    for n, i in zip(fighters.name, fighters.fighter_id):
        by_slug.setdefault(slugify(n), []).append(i)
        by_n.setdefault(norm_name(n), []).append(i)
    weight = fighters.set_index("fighter_id").weight_lbs

    def resolve(slug, name, division):
        if slug in exact:
            return exact[slug]
        ids = by_slug.get(slug) or by_n.get(norm_name(name), [])
        if len(ids) <= 1:
            return ids[0] if ids else None
        # тёзки (два Jean Silva): берём того, чей вес ближе к лимиту дивизиона
        lim = WC_LIMIT.get(WC_BY_LABEL.get(division))
        return min(ids, key=lambda i: abs(weight[i] - lim) if lim and pd.notna(weight[i]) else 999)

    # берём только официальный рейтинг («All Rankings»); ниже на странице идёт
    # «All Meta Rankings» — сводный рейтинг СМИ, он повторяет те же дивизионы
    h = h.split("All Meta Rankings")[0]
    rows = []
    for block in h.split('<div class="view-grouping-header">')[1:]:
        division = html.unescape(block[: block.index("<")]).strip()
        champ = re.search(r'<h5><a href="/athlete/([^"]+)"[^>]*>([^<]+)</a></h5>', block)
        entries = []
        # в P4P нет чемпиона: в шапке блока стоит №1, он же есть в таблице
        if champ and "Pound-for-Pound" not in division:
            entries.append((0, champ[1], champ[2]))
        for rank, slug, name in re.findall(
                r'weight-class-rank">\s*(\d+)\s*</td>\s*<td[^>]*><a href="/athlete/([^"]+)"[^>]*>([^<]+)</a>', block):
            entries.append((int(rank), slug, name))
        for rank, slug, name in entries:
            name = html.unescape(name).strip()
            fid = resolve(slug, name, division)
            rows.append({"division": division, "rank": rank, "fighter_id": fid,
                         "fighter_name": name, "ufc_com_slug": slug, "date": RANKINGS_DATE})
    rk = pd.DataFrame(rows).drop_duplicates(["division", "rank", "ufc_com_slug"])
    # в P4P у тёзок нет весового лимита: берём того же бойца, что в его весовом дивизионе
    in_division = rk[~rk.division.str.contains("Pound")].drop_duplicates("ufc_com_slug").set_index("ufc_com_slug").fighter_id
    p4p = rk.division.str.contains("Pound")
    rk.loc[p4p, "fighter_id"] = rk.loc[p4p, "ufc_com_slug"].map(in_division).fillna(rk.loc[p4p, "fighter_id"])
    rk["weight_class"] = rk.division.map(WC_BY_LABEL)  # для P4P остаётся пусто
    return rk


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    fighters = build_fighters()
    events = build_events()
    fights, fighters, events = build_fights(fighters, events)
    fights, events = apply_wikipedia_fixes(fights, events, fighters)
    fighters = add_records(fighters, fights)
    # справочник UFCStats шире UFC: в нём есть бойцы Pride, Strikeforce и др., не выступавшие в UFC
    no_fights = fighters[["ufc_wins", "ufc_losses", "ufc_draws", "ufc_no_contests"]].sum(axis=1) == 0
    print(f"исключено бойцов без боёв в UFC: {no_fights.sum()}")
    fighters = fighters[~no_fights].reset_index(drop=True)
    fighters, fighter_countries = link_wikidata(fighters)
    rankings = parse_rankings(fighters)
    fighters["ufc_com_slug"] = fighters.ufc_com_slug.fillna(
        fighters.fighter_id.map(rankings.dropna(subset=["fighter_id"]).drop_duplicates("fighter_id")
                                .set_index("fighter_id").ufc_com_slug))

    wins = fights[fights.outcome == "Win"][["winner_id", "loser_id", "fight_id", "date", "method", "title_fight"]]
    wc = pd.DataFrame(WEIGHT_CLASSES, columns=["weight_class", "label", "gender", "limit_lbs"])
    countries = pd.concat([
        pd.DataFrame({"country_code": list(EVENT_COUNTRY_ISO.values()),
                      "name": [COUNTRY_NAME_FIX.get(k, k) for k in EVENT_COUNTRY_ISO]}),
        fighter_countries.rename(columns={"country": "name"})[["country_code", "name"]],
    ]).drop_duplicates("country_code").sort_values("country_code")

    fighters.to_csv(OUT / "fighters.csv", index=False)
    fighter_countries.to_csv(OUT / "fighter_countries.csv", index=False)
    events.sort_values("date").to_csv(OUT / "events.csv", index=False)
    fights.to_csv(OUT / "fights.csv", index=False)
    wins.to_csv(OUT / "wins.csv", index=False)
    wc.to_csv(OUT / "weight_classes.csv", index=False)
    countries.to_csv(OUT / "countries.csv", index=False)
    rankings.to_csv(OUT / "rankings.csv", index=False)

    print(f"бойцов: {len(fighters)} (без ID UFCStats: {fighters.fighter_id.str.startswith('x-').sum()})")
    print(f"  связано с Wikidata: {fighters.wikidata_id.notna().sum()}, со страной: {fighter_countries.fighter_id.nunique()}")
    print(f"турниров: {len(events)}, боёв: {len(fights)}, побед: {len(wins)}")
    print(f"  исходы: {fights.outcome.value_counts().to_dict()}")
    print(f"  без весовой категории: {fights.weight_class.isna().sum()}, без метода: {fights.method.isna().sum()}")
    print(f"чемпионов: {fighters.is_champion.sum()}, временных: {fighters.is_interim_champion.sum()}")
    print(f"позиций в рейтинге: {len(rankings)}, не сопоставлено: {rankings.fighter_id.isna().sum()}")


if __name__ == "__main__":
    main()
