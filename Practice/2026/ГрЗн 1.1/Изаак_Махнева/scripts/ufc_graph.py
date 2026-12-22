"""Построение RDF-графа UFC по онтологии: схема (ontology/ufc-ontology.ttl) + данные из data/processed.

    g = load_schema()
    add_data(g)                    # весь датасет
    add_data(g, fighter_ids=ids)   # только выбранные бойцы и бои между ними (демо для Protégé)

В граф пишутся только «сырые» факты: победитель и проигравший боя (для ничьих — участники),
тип боя, турнир и т.д. Отношение «победил», классы «Чемпион» и т.п. выводятся из них
(резонером в Protégé или правилами в ноутбуке).
"""

import re
from pathlib import Path

import pandas as pd
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS, XSD

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "processed"
UFC = Namespace("http://ufc-kg.org/ontology#")

# 12 бойцов демо-версии: (IRI, имя по-русски). У остальных IRI и подпись — латиницей, как в источнике.
FIGHTERS_RU = {
    "Khabib Nurmagomedov": ("Хабиб_Нурмагомедов", "Хабиб Нурмагомедов"),
    "Islam Makhachev": ("Ислам_Махачев", "Ислам Махачев"),
    "Conor McGregor": ("Конор_Макгрегор", "Конор Макгрегор"),
    "Dustin Poirier": ("Дастин_Порье", "Дастин Порье"),
    "Justin Gaethje": ("Джастин_Гэтжи", "Джастин Гэтжи"),
    "Charles Oliveira": ("Чарльз_Оливейра", "Чарльз Оливейра"),
    "Michael Chandler": ("Майкл_Чендлер", "Майкл Чендлер"),
    "Nate Diaz": ("Нейт_Диас", "Нейт Диас"),
    "Max Holloway": ("Макс_Холлоуэй", "Макс Холлоуэй"),
    "Alexander Volkanovski": ("Александр_Волкановски", "Александр Волкановски"),
    "Ilia Topuria": ("Илия_Топурия", "Илия Топурия"),
    "Jose Aldo": ("Жозе_Алду", "Жозе Алду"),
}

# значения из CSV -> индивиды-справочники схемы
WEIGHT_CLASS = {
    "Flyweight": "Наилегчайший_вес", "Bantamweight": "Легчайший_вес",
    "Featherweight": "Полулёгкий_вес", "Lightweight": "Лёгкий_вес",
    "Welterweight": "Полусредний_вес", "Middleweight": "Средний_вес",
    "LightHeavyweight": "Полутяжёлый_вес", "Heavyweight": "Тяжёлый_вес",
    "WomensStrawweight": "Женский_минимальный_вес", "WomensFlyweight": "Женский_наилегчайший_вес",
    "WomensBantamweight": "Женский_легчайший_вес", "WomensFeatherweight": "Женский_полулёгкий_вес",
    "CatchWeight": "Промежуточный_вес", "OpenWeight": "Абсолютный_вес",
}
METHOD = {
    "KO_TKO": "КО_ТКО", "Submission": "Сабмишн", "DoctorStoppage": "ОстановкаВрачом",
    "UnanimousDecision": "ЕдиногласноеРешение", "SplitDecision": "РаздельноеРешение",
    "MajorityDecision": "РешениеБольшинства", "Disqualification": "Дисквалификация",
    "Overturned": "РезультатОтменён", "CouldNotContinue": "НеСмогПродолжить", "OtherMethod": "ДругойСпособ",
}
OUTCOME = {"Win": "Победа", "Draw": "Ничья", "NoContest": "БойНеСостоялся"}
TITLE = {"undisputed": "БойЗаТитул", "interim": "БойЗаВременныйТитул", "tournament": "ФиналТурнира"}
STANCE = {"Orthodox": "Правосторонняя", "Southpaw": "Левосторонняя", "Switch": "Смешанная",
          "OpenStance": "Открытая", "Sideways": "Боковая"}
DIVISION = {  # рейтинг UFC.com -> (IRI, подпись)
    "Men's Pound-for-Pound": ("Рейтинг_P4P_мужчины", "Рейтинг вне зависимости от веса (мужчины)"),
    "Women's Pound-for-Pound": ("Рейтинг_P4P_женщины", "Рейтинг вне зависимости от веса (женщины)"),
    "Flyweight": ("Рейтинг_наилегчайший_вес", "Рейтинг: наилегчайший вес"),
    "Bantamweight": ("Рейтинг_легчайший_вес", "Рейтинг: легчайший вес"),
    "Featherweight": ("Рейтинг_полулёгкий_вес", "Рейтинг: полулёгкий вес"),
    "Lightweight": ("Рейтинг_лёгкий_вес", "Рейтинг: лёгкий вес"),
    "Welterweight": ("Рейтинг_полусредний_вес", "Рейтинг: полусредний вес"),
    "Middleweight": ("Рейтинг_средний_вес", "Рейтинг: средний вес"),
    "Light Heavyweight": ("Рейтинг_полутяжёлый_вес", "Рейтинг: полутяжёлый вес"),
    "Heavyweight": ("Рейтинг_тяжёлый_вес", "Рейтинг: тяжёлый вес"),
    "Women's Strawweight": ("Рейтинг_женский_минимальный_вес", "Рейтинг: женский минимальный вес"),
    "Women's Flyweight": ("Рейтинг_женский_наилегчайший_вес", "Рейтинг: женский наилегчайший вес"),
    "Women's Bantamweight": ("Рейтинг_женский_легчайший_вес", "Рейтинг: женский легчайший вес"),
}
COUNTRY_RU = {
    "Afghanistan": "Афганистан", "Angola": "Ангола", "United Arab Emirates": "ОАЭ", "Argentina": "Аргентина",
    "Armenia": "Армения", "Australia": "Австралия", "Austria": "Австрия", "Azerbaijan": "Азербайджан",
    "Belgium": "Бельгия", "Bulgaria": "Болгария", "Bosnia and Herzegovina": "Босния и Герцеговина",
    "Belarus": "Беларусь", "Bolivia": "Боливия", "Brazil": "Бразилия", "Canada": "Канада",
    "Switzerland": "Швейцария", "Chile": "Чили", "China": "Китай", "Cameroon": "Камерун",
    "Democratic Republic of the Congo": "ДР Конго", "Colombia": "Колумбия", "Cape Verde": "Кабо-Верде",
    "Cuba": "Куба", "Czech Republic": "Чехия", "Germany": "Германия", "Denmark": "Дания",
    "Dominican Republic": "Доминиканская Республика", "Ecuador": "Эквадор", "Egypt": "Египет",
    "Spain": "Испания", "Finland": "Финляндия", "France": "Франция", "United Kingdom": "Великобритания",
    "Georgia": "Грузия", "Ghana": "Гана", "Guinea": "Гвинея", "Greece": "Греция", "Grenada": "Гренада",
    "Guyana": "Гайана", "Croatia": "Хорватия", "Haiti": "Гаити", "Hungary": "Венгрия", "India": "Индия",
    "Ireland": "Ирландия", "Iran": "Иран", "Iraq": "Ирак", "Iceland": "Исландия", "Israel": "Израиль",
    "Italy": "Италия", "Jamaica": "Ямайка", "Jordan": "Иордания", "Japan": "Япония",
    "Kazakhstan": "Казахстан", "Kyrgyzstan": "Киргизия", "South Korea": "Южная Корея", "Lebanon": "Ливан",
    "Lithuania": "Литва", "Latvia": "Латвия", "Morocco": "Марокко", "Moldova": "Молдавия", "Mexico": "Мексика",
    "North Macedonia": "Северная Македония", "Myanmar": "Мьянма", "Montenegro": "Черногория",
    "Nigeria": "Нигерия", "Netherlands": "Нидерланды", "Norway": "Норвегия", "New Zealand": "Новая Зеландия",
    "Panama": "Панама", "Peru": "Перу", "Philippines": "Филиппины", "Poland": "Польша",
    "Puerto Rico": "Пуэрто-Рико", "Portugal": "Португалия", "Qatar": "Катар", "Romania": "Румыния",
    "Russia": "Россия", "Saudi Arabia": "Саудовская Аравия", "Singapore": "Сингапур",
    "El Salvador": "Сальвадор", "Serbia": "Сербия", "Soviet Union": "СССР", "Suriname": "Суринам",
    "Slovakia": "Словакия", "Sweden": "Швеция", "Syria": "Сирия", "Tajikistan": "Таджикистан",
    "Trinidad and Tobago": "Тринидад и Тобаго", "Tunisia": "Тунис", "Turkey": "Турция", "Taiwan": "Тайвань",
    "Uganda": "Уганда", "Ukraine": "Украина", "Uruguay": "Уругвай", "United States": "США",
    "Uzbekistan": "Узбекистан", "Venezuela": "Венесуэла", "Vietnam": "Вьетнам", "South Africa": "ЮАР",
}
CITY_RU = {
    "Las Vegas": "Лас-Вегас", "Boston": "Бостон", "Saskatoon": "Саскатун", "Rio de Janeiro": "Рио-де-Жанейро",
    "Detroit": "Детройт", "Glendale": "Глендейл", "Atlanta": "Атланта", "Abu Dhabi": "Абу-Даби",
    "Houston": "Хьюстон", "New York City": "Нью-Йорк", "Phoenix": "Финикс", "Perth": "Перт",
    "Salt Lake City": "Солт-Лейк-Сити", "Anaheim": "Анахайм", "Newark": "Ньюарк",
    "New Orleans": "Новый Орлеан", "Washington": "Вашингтон", "Denver": "Денвер",
}


def slug(s):
    return re.sub(r"[^\w]+", "_", str(s)).strip("_")


def date_lit(d):
    return Literal(f"{d}T00:00:00", datatype=XSD.dateTime)


def load_schema():
    g = Graph()
    g.parse(ROOT / "ontology" / "ufc-ontology.ttl")
    g.bind("ufc", UFC)
    return g


def read_data():
    rd = lambda f: pd.read_csv(DATA / f, dtype=str)
    return {n: rd(f"{n}.csv") for n in ("fighters", "fights", "events", "fighter_countries", "countries", "rankings")}


def add_data(g, fighter_ids=None):
    """Добавляет в граф бойцов, бои, турниры, страны и рейтинги.
    fighter_ids=None — весь датасет; иначе только эти бойцы и бои между ними.
    Возвращает {fighter_id: IRI бойца}."""
    d = read_data()
    fighters, fights, events = d["fighters"], d["fights"], d["events"]
    if fighter_ids is not None:
        fighters = fighters[fighters.fighter_id.isin(fighter_ids)]
        fights = fights[fights.fighter_a_id.isin(fighter_ids) & fights.fighter_b_id.isin(fighter_ids)]
        events = events[events.event_id.isin(fights.event_id)]
    ids = set(fighters.fighter_id)

    def individual(s, cls, ru=None, en=None):
        g.add((s, RDF.type, OWL.NamedIndividual))
        g.add((s, RDF.type, UFC[cls]))
        if ru:
            g.add((s, RDFS.label, Literal(ru, lang="ru")))
        if en:
            g.add((s, RDFS.label, Literal(en, lang="en")))

    # ---- страны
    country_name = dict(zip(d["countries"].country_code, d["countries"].name))
    used_countries = set(events.country_code.dropna()) | set(
        d["fighter_countries"][d["fighter_countries"].fighter_id.isin(ids)].country_code)
    country = {}
    for code in sorted(used_countries):
        s = country[code] = UFC[f"Страна_{code}"]
        individual(s, "Страна", COUNTRY_RU.get(country_name[code]), country_name[code])
        g.add((s, UFC["кодISO"], Literal(code)))

    # ---- бойцы
    dup = set(fighters.name[fighters.name.duplicated(keep=False)])  # тёзки
    node, surname, display = {}, {}, {}
    for r in fighters.itertuples():
        if r.name in FIGHTERS_RU:
            local, ru = FIGHTERS_RU[r.name]
        else:
            local, ru = slug(r.name) + (f"_{r.fighter_id[:6]}" if r.name in dup else ""), None
        s = node[r.fighter_id] = UFC[local]
        display[r.fighter_id] = ru or r.name
        surname[r.fighter_id] = slug(ru.split()[-1] if ru else (r.last_name if pd.notna(r.last_name) else r.name))
        individual(s, "Боец", ru, r.name)
        for col, prop in (("first_name", "имя"), ("last_name", "фамилия")):
            if pd.notna(getattr(r, col)):
                g.add((s, UFC[prop], Literal(getattr(r, col))))
        if pd.notna(r.birth_date):
            g.add((s, UFC["датаРождения"], date_lit(r.birth_date)))
        for col, prop in (("height_cm", "ростСм"), ("reach_cm", "размахРукСм"), ("weight_lbs", "весФунтов")):
            if pd.notna(getattr(r, col)):
                g.add((s, UFC[prop], Literal(getattr(r, col), datatype=XSD.decimal)))
        for col, prop in (("ufc_wins", "побед"), ("ufc_losses", "поражений"),
                          ("ufc_draws", "ничьих"), ("ufc_no_contests", "безРезультата")):
            g.add((s, UFC[prop], Literal(getattr(r, col), datatype=XSD.nonNegativeInteger)))
        if pd.notna(r.stance):
            g.add((s, UFC["стойка"], UFC[STANCE[r.stance]]))
        for url in (r.ufcstats_url, r.wikipedia_url):
            if pd.notna(url):
                g.add((s, RDFS.seeAlso, URIRef(url)))
        if pd.notna(r.wikidata_id):
            g.add((s, RDFS.seeAlso, URIRef("http://www.wikidata.org/entity/" + r.wikidata_id)))
    fc = d["fighter_countries"]
    for fid, code in zip(fc.fighter_id, fc.country_code):
        if fid in node:
            g.add((node[fid], UFC["гражданство"], country[code]))

    # ---- города и турниры
    ambiguous = set(events.groupby("city").country_code.nunique().loc[lambda x: x > 1].index)
    ev_node, ev_tag = {}, {}
    for e in events.itertuples():
        num = re.match(r"UFC (\d+(?:\.\d+)?)", e.name)  # UFC 229, UFC 37.5
        s = ev_node[e.event_id] = UFC[f"Турнир_UFC_{slug(num[1])}" if num else "Турнир_" + slug(e.name)]
        ev_tag[e.event_id] = e.name.split(":")[0]
        individual(s, "Турнир", e.name)
        if pd.notna(e.date):
            g.add((s, UFC["дата"], date_lit(e.date)))
        if pd.notna(e.city):
            city = UFC["Город_" + slug(e.city) + (f"_{e.country_code}" if e.city in ambiguous else "")]
            individual(city, "Город", CITY_RU.get(e.city), e.city)
            g.add((city, UFC["вСтране"], country[e.country_code]))
            g.add((s, UFC["местоПроведения"], city))
        url = e.ufcstats_url if pd.notna(e.ufcstats_url) else e.source_url
        if pd.notna(url):
            g.add((s, RDFS.seeAlso, URIRef(url)))

    # ---- бои
    used = set()
    for f in fights.itertuples():
        a, b = surname[f.fighter_a_id], surname[f.fighter_b_id]
        local = f"Бой_{slug(ev_tag[f.event_id])}_{a}_{b}"
        if local in used:  # одинаковые фамилии на одном турнире
            local += "_" + f.fight_id[-6:]
        used.add(local)
        s = UFC[local]
        date = pd.Timestamp(f.date).strftime("%d.%m.%Y") if pd.notna(f.date) else "дата неизвестна"
        individual(s, TITLE.get(f.title_fight, "Бой"), f"{a} — {b} ({ev_tag[f.event_id]}, {date})")
        g.add((s, UFC["частьТурнира"], ev_node[f.event_id]))
        if pd.notna(f.date):
            g.add((s, UFC["дата"], date_lit(f.date)))
        g.add((s, UFC["исход"], UFC[OUTCOME[f.outcome]]))
        if f.outcome == "Win":  # участники следуют из победителя и проигравшего
            g.add((s, UFC["победитель"], node[f.winner_id]))
            g.add((s, UFC["проигравший"], node[f.loser_id]))
        else:
            g.add((s, UFC["участник"], node[f.fighter_a_id]))
            g.add((s, UFC["участник"], node[f.fighter_b_id]))
        g.add((s, UFC["весоваяКатегория"], UFC[WEIGHT_CLASS[f.weight_class]]))
        g.add((s, UFC["способЗавершения"], UFC[METHOD[f.method]]))
        g.add((s, UFC["раунд"], Literal(f.end_round, datatype=XSD.positiveInteger)))
        g.add((s, UFC["времяВРаундеСек"], Literal(f.end_time_seconds, datatype=XSD.nonNegativeInteger)))
        url = f.ufcstats_url if pd.notna(f.ufcstats_url) else f.source_url
        if pd.notna(url):
            g.add((s, RDFS.seeAlso, URIRef(url)))

    # ---- рейтинги UFC.com
    rk = d["rankings"][d["rankings"].fighter_id.isin(ids)]
    wc_by_label = {"Light Heavyweight": "LightHeavyweight", "Women's Strawweight": "WomensStrawweight",
                   "Women's Flyweight": "WomensFlyweight", "Women's Bantamweight": "WomensBantamweight"}
    for r in rk.itertuples():
        div_iri, div_label = DIVISION[r.division]
        div = UFC[div_iri]
        individual(div, "РейтинговыйДивизион", div_label)
        if "Pound" not in r.division:
            g.add((div, UFC["дляКатегории"], UFC[WEIGHT_CLASS[wc_by_label.get(r.division, r.division)]]))
        s = UFC[f"Позиция_{div_iri.removeprefix('Рейтинг_')}_{node[r.fighter_id].split('#')[-1]}"]
        place = "чемпион" if r.rank == "0" else f"№{r.rank}"
        individual(s, "ПозицияВРейтинге", f"{display[r.fighter_id]}: {div_label.lower()}, {place}")
        g.add((s, UFC["занимаетБоец"], node[r.fighter_id]))
        g.add((s, UFC["вДивизионе"], div))
        g.add((s, UFC["место"], Literal(r.rank, datatype=XSD.nonNegativeInteger)))
        g.add((s, UFC["дата"], date_lit(r.date)))

    return node
