"""Шаг 3. Сборка графа знаний в rdflib по онтологии ontology/transfer-kg.ttl.

Что берём из источников:
  transfermarkt-datasets — переходы (дата, клубы, сумма), игроки, клубы, турниры;
  Kaggle transfers       — тип перехода (Loan / End of loan / Not loan) и плата за аренду;
  Kaggle club_league     — в какой лиге клуб играл в каждом сезоне;
  Kaggle leagues         — названия и страны лиг, которых нет в transfermarkt-datasets.

Объём (как договорились на 1 этапе): сезоны 2015/16–2025/26 и только игроки, у которых
в этом окне был переход в клуб топ-5 лиги или из него.

Результат — output/graph.ttl (только данные; онтология лежит отдельно).

    python scripts/build_graph.py
"""
import re
from collections import Counter, defaultdict

from rdflib import Graph, Literal, Namespace
from rdflib.namespace import RDF, RDFS, XSD

from common import (GRAPH_FILE, OUTPUT_DIR, PSEUDO_CLUBS, TOP5_LEAGUES,
                    read_kaggle, read_tm, season_start)

TKG = Namespace("http://example.org/transfer-kg/ontology#")
DATA = Namespace("http://example.org/transfer-kg/data#")

FIRST_SEASON, LAST_SEASON = 2015, 2025

# Молодёжные и вторые команды узнаём по названию: Benfica B, Ajax U21, Genk Youth, Castilla...
RESERVE_TEAM = re.compile(
    r"\bU-?\d{2}\b|\bB$|\bII$|\bYouth\b|\bYth\.?|\bReserves?\b|\bPrimavera\b|\bCastilla\b|\bJuvenil\b"
    r"|\bAcademy\b|^Jong\b|\bAthletic$|\bDeportivo$|\bProm$|\bAtl\.$|\bMadrileño$|\bMestalla$",
    re.IGNORECASE,
)


def name_for_uri(*parts):
    """'Chelsea FC', 631 -> 'Chelsea_FC_631' (читаемое имя индивида)."""
    return "_".join(re.sub(r"\W+", "_", str(p)).strip("_") for p in parts if p)


def is_paid(fee):
    return fee is not None and float(fee) > 0


def move_fee(move, kaggle_row):
    """Сумма перехода: из transfermarkt-datasets, а если там 0 или пусто — из Kaggle (плата за аренду)."""
    if not is_paid(move["transfer_fee"]) and kaggle_row and is_paid(kaggle_row["transfer_fee"]):
        return kaggle_row["transfer_fee"]
    return move["transfer_fee"]


def type_by_fee(fee):
    if fee is None:
        return TKG.ПереходБезСуммы
    return TKG.ПлатныйПереход if is_paid(fee) else TKG.БесплатныйПереход


# ---------------------------------------------------------------- загрузка данных

def load_club_leagues(clubs):
    """(клуб, год начала сезона) -> список кодов лиг. Kaggle — до 2024/25, дальше — таблица clubs."""
    club_leagues = defaultdict(list)
    for row in read_kaggle("club_league"):
        club_leagues[(row["club_id"], int(row["season"]))].append(row["league_id"])
    for club in clubs.values():
        if club["last_season"] and int(club["last_season"]) > 2024:
            club_leagues[(club["club_id"], int(club["last_season"]))].append(club["domestic_competition_id"])
    return club_leagues


def select_transfers(transfers, club_leagues):
    """Переходы окна 2015–2025 у игроков, связанных с клубами топ-5 (по лиге в сезоне перехода)."""
    def in_top5(club_id, season):
        return any(code in TOP5_LEAGUES for code in club_leagues.get((club_id, season), []))

    window = [t for t in transfers if FIRST_SEASON <= season_start(t["transfer_season"]) <= LAST_SEASON]
    players = {t["player_id"] for t in window
               if in_top5(t["to_club_id"], season_start(t["transfer_season"]))
               or in_top5(t["from_club_id"], season_start(t["transfer_season"]))}
    return [t for t in window if t["player_id"] in players]


def transfer_key(player_id, season, from_club, to_club):
    return player_id, season, from_club, to_club


def load_kaggle_transfers(selected):
    """Ключ (игрок, сезон, откуда, куда) -> строка Kaggle. Только однозначные ключи."""
    players = {t["player_id"] for t in selected}
    keys_count = Counter(transfer_key(t["player_id"], season_start(t["transfer_season"]),
                                      t["from_club_id"], t["to_club_id"]) for t in selected)
    kaggle = {}
    for row in read_kaggle("transfers"):
        if row["player_id"] not in players:
            continue
        # в Kaggle у «Retired» ID -5, а в transfermarkt-datasets — 123
        left = "123" if row["left_club_id"] == "-5" else row["left_club_id"]
        joined = "123" if row["joined_club_id"] == "-5" else row["joined_club_id"]
        key = transfer_key(row["player_id"], int(row["year"]), left, joined)
        # если у игрока два перехода X→Y в одном сезоне, нельзя понять, к какому относится строка
        if keys_count.get(key) == 1:
            kaggle[key] = row
    return kaggle


# ---------------------------------------------------------------- тип перехода

def transfer_types(moves, kaggle_rows):
    """Тип каждого перехода игрока (moves отсортированы по дате).

    1) если переход есть в Kaggle и там известен тип — берём его;
    2) правило «бумеранг»: X→Y, а следующий переход Y→X, оба без денег — аренда и возврат из аренды;
    3) иначе по сумме: > 0 — платный, 0 — бесплатный, пусто — сумма неизвестна.
    """
    types = [None] * len(moves)
    source = [None] * len(moves)
    for i, row in enumerate(kaggle_rows):
        kaggle_type = row["transfer_type"] if row else None
        if kaggle_type == "Loan":
            types[i] = TKG.Аренда
        elif kaggle_type == "End of loan":
            types[i] = TKG.ВозвратИзАренды
        elif kaggle_type == "Not loan":
            types[i] = type_by_fee(move_fee(moves[i], row))
        if types[i]:
            source[i] = "Kaggle"

    for i in range(len(moves) - 1):
        a, b = moves[i], moves[i + 1]
        boomerang = a["to_club_id"] == b["from_club_id"] and b["to_club_id"] == a["from_club_id"]
        a_ok = types[i] in (None, TKG.Аренда) and (types[i] or not is_paid(a["transfer_fee"]))
        b_ok = types[i + 1] in (None, TKG.ВозвратИзАренды) and (types[i + 1] or not is_paid(b["transfer_fee"]))
        if boomerang and a_ok and b_ok and not (types[i] and types[i + 1]):
            for j, cls in ((i, TKG.Аренда), (i + 1, TKG.ВозвратИзАренды)):
                if types[j] is None:
                    types[j], source[j] = cls, "правило «бумеранг»"

    for i, move in enumerate(moves):
        if types[i] is None:
            types[i] = type_by_fee(move["transfer_fee"])
            source[i] = "правило по сумме"
    return types, source


# ---------------------------------------------------------------- построение графа

class GraphBuilder:
    def __init__(self, competitions, kaggle_leagues, club_leagues):
        self.g = Graph()
        self.g.bind("tkg", TKG)
        self.g.bind("data", DATA)
        self.competitions = competitions
        self.kaggle_leagues = kaggle_leagues
        self.club_leagues = club_leagues
        self.clubs, self.leagues, self.countries, self.seasons = {}, {}, {}, {}
        self.stats = Counter()

    def add(self, s, p, o):
        if o is not None:
            self.g.add((s, p, o))

    def country(self, name):
        if not name:
            return None
        name = "Türkiye" if name == "Turkey" else name  # одна страна под двумя названиями
        if name not in self.countries:
            uri = DATA[name_for_uri(name)]
            self.add(uri, RDF.type, TKG.Страна)
            self.add(uri, RDFS.label, Literal(name))
            self.countries[name] = uri
        return self.countries[name]

    def league(self, code):
        if code in self.leagues:
            return self.leagues[code]
        tm, kg = self.competitions.get(code), self.kaggle_leagues.get(code)
        if tm:
            name, country = tm["name"].replace("-", " ").title(), tm["country_name"]
        elif kg:
            name, country = kg["league_name"], kg["country"]
        else:
            name, country = code, None
        uri = DATA[name_for_uri(name, code)]  # код в имени: две разные «Bundesliga» — L1 и A1
        self.add(uri, RDF.type, TKG.Турнир)
        if tm and tm["type"] == "domestic_league" and tm["sub_type"] == "first_tier":
            self.add(uri, RDF.type, TKG.ВысшийДивизион)
        if code in TOP5_LEAGUES:
            self.add(uri, RDF.type, TKG.ЛигаТоп5)
        self.add(uri, RDFS.label, Literal(f"{name} ({country})" if country else name))
        self.add(uri, TKG.идентификаторTransfermarkt, Literal(code))
        self.add(uri, TKG.вСтране, self.country(country))
        self.leagues[code] = uri
        return uri

    def season(self, year):
        if year not in self.seasons:
            uri = DATA[f"Сезон_{year}_{(year + 1) % 100:02d}"]
            self.add(uri, RDF.type, TKG.Сезон)
            self.add(uri, RDFS.label, Literal(f"{year}/{(year + 1) % 100:02d}"))
            self.add(uri, TKG.годНачала, Literal(year, datatype=XSD.integer))
            self.seasons[year] = uri
        return self.seasons[year]

    def add_club(self, club_id, name, profile):
        uri = DATA[name_for_uri(name, club_id)]
        self.add(uri, RDF.type, TKG.Клуб)
        if RESERVE_TEAM.search(name):
            self.add(uri, RDF.type, TKG.РезервнаяКоманда)
        self.add(uri, RDFS.label, Literal(name))
        self.add(uri, TKG.идентификаторTransfermarkt, Literal(club_id))
        if profile:  # клуб есть в таблице clubs — знаем лигу и стадион
            self.add(uri, TKG.выступаетВ, self.league(profile["domestic_competition_id"]))
            self.add(uri, TKG.стадион, Literal(profile["stadium_name"]) if profile["stadium_name"] else None)
            if profile["stadium_seats"]:
                self.add(uri, TKG.вместимостьСтадиона, Literal(int(profile["stadium_seats"])))
        self.clubs[club_id] = uri

    def add_player(self, p):
        uri = DATA[name_for_uri(p["name"], p["player_id"])]
        self.add(uri, RDF.type, TKG.Игрок)
        self.add(uri, RDFS.label, Literal(p["name"]))
        self.add(uri, TKG.идентификаторTransfermarkt, Literal(p["player_id"]))
        if p["date_of_birth"]:
            self.add(uri, TKG.датаРождения, Literal(p["date_of_birth"][:10] + "T00:00:00", datatype=XSD.dateTime))
        if p["height_in_cm"]:
            self.add(uri, TKG.рост, Literal(int(float(p["height_in_cm"]))))
        self.add(uri, TKG.рабочаяНога, Literal(p["foot"]) if p["foot"] else None)
        position = p["sub_position"] or (p["position"] if p["position"] != "Missing" else None)
        self.add(uri, TKG.позиция, Literal(position) if position else None)
        if p["market_value_in_eur"]:
            self.add(uri, TKG.рыночнаяСтоимостьЕвро, Literal(p["market_value_in_eur"], datatype=XSD.decimal))
        self.add(uri, TKG.гражданство, self.country(p["country_of_citizenship"]))
        return uri

    def add_career(self, player_uri, moves, kaggle):
        """Все переходы одного игрока по порядку + связи «следующий переход»."""
        rows = [kaggle.get(transfer_key(m["player_id"], season_start(m["transfer_season"]),
                                        m["from_club_id"], m["to_club_id"])) for m in moves]
        types, sources = transfer_types(moves, rows)
        previous, used_names = None, set()
        for move, row, cls, source in zip(moves, rows, types, sources):
            src, dst = move["from_club_id"], move["to_club_id"]
            if src == dst or dst in PSEUDO_CLUBS:  # «переход» в тот же клуб или уход без клуба
                self.stats["пропущено переходов"] += 1
                continue
            name = name_for_uri("Переход", move["player_name"], move["transfer_date"])
            if name in used_names:  # два перехода игрока в один день
                name = name_for_uri(name, src, dst)
            used_names.add(name)
            uri = DATA[name]
            season = season_start(move["transfer_season"])

            self.add(uri, RDF.type, cls)
            self.add(uri, RDFS.label, Literal(
                f"{move['player_name']}: {move['from_club_name']} → {move['to_club_name']} ({move['transfer_date']})"))
            self.add(uri, TKG.игрокПерехода, player_uri)
            if src not in PSEUDO_CLUBS:  # пришёл из клуба, а не «без клуба»
                self.add(uri, TKG.изКлуба, self.clubs[src])
                for code in self.club_leagues.get((src, season), []):
                    self.add(uri, TKG.лигаИсточника, self.league(code))
            self.add(uri, TKG.вКлуб, self.clubs[dst])
            for code in self.club_leagues.get((dst, season), []):
                self.add(uri, TKG.лигаПолучателя, self.league(code))
            self.add(uri, TKG.вСезоне, self.season(season))
            self.add(uri, TKG.датаПерехода,
                     Literal(move["transfer_date"] + "T00:00:00", datatype=XSD.dateTime))

            fee = move_fee(move, row)
            if fee != move["transfer_fee"]:
                self.stats["сумма взята из Kaggle"] += 1
            if fee is not None:
                self.add(uri, TKG.суммаЕвро, Literal(fee, datatype=XSD.decimal))
            if move["market_value_in_eur"]:
                self.add(uri, TKG.стоимостьИгрокаЕвро, Literal(move["market_value_in_eur"], datatype=XSD.decimal))
            self.add(uri, TKG.источникТипа, Literal(source))

            if previous is not None:
                self.add(previous, TKG.следующийПереход, uri)
            previous = uri
            self.stats["переходов"] += 1
            self.stats[f"тип: {cls.split('#')[-1]}"] += 1
            self.stats[f"источник типа: {source}"] += 1


def main():
    print("Читаю данные...")
    transfers = list(read_tm("transfers"))
    players = {p["player_id"]: p for p in read_tm("players")}
    clubs = {c["club_id"]: c for c in read_tm("clubs")}
    competitions = {c["competition_id"]: c for c in read_tm("competitions")}
    kaggle_leagues = {row["id"]: row for row in read_kaggle("leagues")}
    club_leagues = load_club_leagues(clubs)

    selected = select_transfers(transfers, club_leagues)
    kaggle = load_kaggle_transfers(selected)
    print(f"Выбрано переходов: {len(selected)}, из них найдено в Kaggle: {len(kaggle)}")

    careers = defaultdict(list)
    for t in selected:
        careers[t["player_id"]].append(t)

    builder = GraphBuilder(competitions, kaggle_leagues, club_leagues)

    # клубы: название из таблицы clubs, иначе — самое частое название в transfers
    club_names = defaultdict(Counter)
    for t in selected:
        club_names[t["from_club_id"]][t["from_club_name"]] += 1
        club_names[t["to_club_id"]][t["to_club_name"]] += 1
    for club_id, names in club_names.items():
        if club_id not in PSEUDO_CLUBS:
            profile = clubs.get(club_id)
            builder.add_club(club_id, profile["name"] if profile else names.most_common(1)[0][0], profile)

    print("Строю граф...")
    for player_id, moves in careers.items():
        moves.sort(key=lambda m: m["transfer_date"])
        builder.add_career(builder.add_player(players[player_id]), moves, kaggle)

    stats = builder.stats
    stats["игроков"] = len(careers)
    stats["клубов"] = len(builder.clubs)
    stats["турниров"] = len(builder.leagues)
    stats["стран"] = len(builder.countries)
    stats["сезонов"] = len(builder.seasons)
    stats["триплетов"] = len(builder.g)

    print("Сохраняю...")
    OUTPUT_DIR.mkdir(exist_ok=True)
    builder.g.serialize(GRAPH_FILE, format="turtle", encoding="utf-8")
    text = "\n".join(f"{key}: {value}" for key, value in sorted(stats.items()))
    (OUTPUT_DIR / "graph_stats.txt").write_text(text, encoding="utf-8")
    print(text)
    print(f"-> {GRAPH_FILE}")


if __name__ == "__main__":
    main()
