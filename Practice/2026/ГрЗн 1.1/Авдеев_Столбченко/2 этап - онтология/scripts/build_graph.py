"""Сборка графа знаний (RDF-триплетов) по онтологии ontology/transfer-kg.ttl.

Источники: transfermarkt-datasets (переходы, игроки, клубы, турниры) и Kaggle
otaviofbrito/soccer-player-transfer-dataset (тип перехода и плата за аренду, лига клуба
по сезонам, названия лиг, второе гражданство). ID в обоих источниках — Transfermarkt.

Основной режим — граф по объёму 1 этапа: сезоны 2015/16–2025/26, игроки, у которых
в этом окне был переход в клуб, игравший в лиге топ-5, или из такого клуба:

    python scripts/build_graph.py

Учебный режим — маленький граф по нескольким игрокам (вся карьера) вместе с онтологией
и логическим выводом OWL RL; этот файл открывают в Protégé:

    python scripts/build_graph.py --players "Kevin De Bruyne,Erling Haaland" --reason --out output/sample.ttl
"""
import argparse
import json
import re
import sys
import time
from collections import Counter, defaultdict
from decimal import Decimal

from rdflib import Graph, Literal, Namespace
from rdflib.namespace import OWL, RDF, RDFS, XSD

from common import (ONTOLOGY_FILE, OUT_DIR, TOP5_LEAGUES, read_club_league, read_kaggle,
                    read_kaggle_transfers, read_table)

TKG = Namespace("http://example.org/transfer-kg/ontology#")
RES = Namespace("http://example.org/transfer-kg/data#")

# Псевдоклубы Transfermarkt: Without Club, Retired, Career break, Unknown, Ban.
# Это не клубы, а состояние игрока: уход в них переходом не считается.
PSEUDO_CLUB_IDS = {"515", "123", "2113", "75", "2077"}

# В Kaggle псевдоклуб «Retired» имеет ID -5, в transfermarkt-datasets — 123.
KAGGLE_CLUB_ALIASES = {"-5": "123"}

# В players и countries одна страна иногда названа по-разному.
COUNTRY_ALIASES = {"Turkey": "Türkiye"}

# Резервные и молодёжные команды распознаются только по названию.
RESERVE_RE = re.compile(
    r"(\bU-?\d{2}\b|(?<!Willem )\bII\b|\bB$|\bC$|\bYouth\b|\bYth\.?|\bSub-\d{2}\b|\bReserves?\b|\bPrimavera\b"
    r"|\bCastilla\b|\bJuvenil\b|\bAcademy\b|^Jong\b|\bAtlètic\b|\bAmateure?\b"
    # испанские резервы: Bilbao Athletic, Betis Deportivo, Valladolid Prom, Sevilla Atlético
    r"|\bAthletic$|\bDeportivo$|\bProm(esas)?$|\bAtlético$|\bAtl\.$|\bMadrileño$|\bMestalla$|\bVetusta$)",
    re.IGNORECASE,
)


def local_name(*parts) -> str:
    """Читаемое имя индивида для URI: 'Chelsea FC', 631 -> 'Chelsea_FC_631'."""
    return "_".join(re.sub(r"\W+", "_", str(p)).strip("_") for p in parts if p not in (None, ""))


def season_start(label: str) -> int:
    """'23/24' -> 2023, '99/00' -> 1999."""
    y = int(label[:2])
    return 1900 + y if y >= 90 else 2000 + y


def dec(value):
    return None if value is None else Decimal(value)


def fee_kind(fee):
    if fee is None:
        return "unknown"
    return "zero" if Decimal(fee) == 0 else "paid"


def effective_fee(m, k):
    """Сумма перехода: из основного датасета, а если там 0 или пусто — из Kaggle (плата за аренду и т. п.)."""
    if fee_kind(m["transfer_fee"]) != "paid" and k and k["transfer_fee"] > 0:
        return f"{k['transfer_fee']:.3f}", "kaggle"
    return m["transfer_fee"], "transfermarkt-datasets"


BY_FEE = {"paid": TKG.ПлатныйПереход, "zero": TKG.БесплатныйПереход, "unknown": TKG.ПереходБезСуммы}


def classify(moves, kaggle=None):
    """Тип каждого перехода. В основном датасете типа нет — он берётся из Kaggle или выводится правилами.

    1. Уход в псевдоклуб (Without Club, Retired, ...) и «переход» в тот же клуб — не переходы (None).
    2. Если переход нашёлся в Kaggle и там известен тип (Loan / End of loan / Not loan) — он.
    3. «Бумеранг»: X→Y без суммы, а следующий переход игрока Y→X тоже без суммы —
       аренда и возврат из аренды. Если X→Y платный, это продажа (например, продажа
       с арендой обратно: Genk→Chelsea за €8m, затем Chelsea→Genk), а не аренда.
       Если одна половина пары уже размечена по Kaggle, вторая размечается парной к ней.
    4. Иначе по сумме: > 0 — платный, 0 — бесплатный, пусто — сумма неизвестна.

    kaggle — список той же длины, что moves: строка Kaggle для перехода или None.
    Проверка правил 3–4 по Kaggle: совпадение 97,2% (scripts/compare_sources.py).
    """
    kaggle = kaggle or [None] * len(moves)
    result = [None] * len(moves)
    for i, m in enumerate(moves):
        k_type = kaggle[i]["transfer_type"] if kaggle[i] else None
        if m["from_club_id"] == m["to_club_id"]:
            result[i] = (None, "тот же клуб")
        elif m["to_club_id"] in PSEUDO_CLUB_IDS:
            result[i] = (None, "уход без клуба")
        elif k_type == "Loan":
            result[i] = (TKG.Аренда, "Kaggle")
        elif k_type == "End of loan":
            result[i] = (TKG.ВозвратИзАренды, "Kaggle")
        elif k_type == "Not loan":
            result[i] = (BY_FEE[fee_kind(effective_fee(m, kaggle[i])[0])], "Kaggle")
    for i in range(len(moves) - 1):
        a, b = moves[i], moves[i + 1]
        ra, rb = result[i], result[i + 1]
        if (ra and rb) or (ra and ra[0] != TKG.Аренда) or (rb and rb[0] != TKG.ВозвратИзАренды):
            continue
        if (a["to_club_id"] == b["from_club_id"] and b["to_club_id"] == a["from_club_id"]
                and (ra or fee_kind(a["transfer_fee"]) != "paid")
                and (rb or fee_kind(b["transfer_fee"]) != "paid")):
            result[i] = ra or (TKG.Аренда, "правило «бумеранг»")
            result[i + 1] = rb or (TKG.ВозвратИзАренды, "правило «бумеранг»")
    for i, m in enumerate(moves):
        if result[i] is None:
            result[i] = (BY_FEE[fee_kind(m["transfer_fee"])], "правило по сумме")
    return result


class GraphBuilder:
    def __init__(self, competitions, kaggle_leagues, club_leagues):
        self.g = Graph()
        for prefix, ns in [("tkg", TKG), ("data", RES), ("owl", OWL), ("xsd", XSD)]:
            self.g.bind(prefix, ns)
        self.stats = Counter()
        self.competitions = competitions      # код -> строка competitions (основной датасет)
        self.kaggle_leagues = kaggle_leagues  # код -> строка leagues.csv (Kaggle)
        self.club_leagues = club_leagues      # (клуб, год начала сезона) -> коды турниров
        self.club_uri = {}                    # ID клуба -> URI
        self.leagues, self.countries, self.seasons, self.move_names = {}, {}, set(), set()

    def add(self, s, p, o):
        if o is not None:
            self.g.add((s, p, o))

    @staticmethod
    def lit(value, datatype=None):
        return None if value is None else Literal(value, datatype=datatype)

    # --- справочники -------------------------------------------------------

    def country(self, name):
        if not name:
            return None
        name = COUNTRY_ALIASES.get(name, name)
        if name not in self.countries:
            uri = RES[local_name(name)]
            self.countries[name] = uri
            self.add(uri, RDF.type, TKG.Страна)
            self.add(uri, RDFS.label, Literal(name))
        return self.countries[name]

    def league(self, code):
        """Турнир по коду Transfermarkt: из competitions основного датасета, иначе из leagues Kaggle."""
        if code in self.leagues:
            return self.leagues[code]
        c, k = self.competitions.get(code), self.kaggle_leagues.get(code)
        if c:
            name, country = c["name"].replace("-", " ").title(), c["country_name"]
        elif k:
            name, country = k["league_name"], k["country"]
        else:
            name, country = code, None
        uri = RES[local_name(name, code)]
        self.leagues[code] = uri
        self.add(uri, RDF.type, TKG.Турнир)
        if c and c["type"] == "domestic_league" and c["sub_type"] == "first_tier":
            self.add(uri, RDF.type, TKG.ВысшийДивизион)
        if code in TOP5_LEAGUES:
            self.add(uri, RDF.type, TKG.ЛигаТоп5)
        self.add(uri, RDFS.label, Literal(f"{name} ({country})" if country else name))
        self.add(uri, TKG.идентификаторTransfermarkt, Literal(code))
        self.add(uri, TKG.вСтране, self.country(country))
        return uri

    def season(self, start: int):
        uri = RES[f"Сезон_{start}_{(start + 1) % 100:02d}"]
        if start not in self.seasons:
            self.seasons.add(start)
            self.add(uri, RDF.type, TKG.Сезон)
            self.add(uri, RDFS.label, Literal(f"{start}/{(start + 1) % 100:02d}"))
            self.add(uri, TKG.годНачала, Literal(start, datatype=XSD.integer))
        return uri

    # --- сущности ----------------------------------------------------------

    def add_club(self, club_id, name, profile=None):
        uri = RES[local_name(name, club_id)]
        self.club_uri[club_id] = uri
        self.add(uri, RDF.type, TKG.Клуб)
        if RESERVE_RE.search(name):
            self.add(uri, RDF.type, TKG.РезервнаяКоманда)
            self.stats["clubs_reserve"] += 1
        self.add(uri, RDFS.label, Literal(name))
        self.add(uri, TKG.идентификаторTransfermarkt, Literal(club_id))
        if profile:  # клуб из таблицы clubs основного датасета
            self.add(uri, TKG.выступаетВ, self.league(profile["domestic_competition_id"]))
            self.add(uri, TKG.стадион, self.lit(profile["stadium_name"]))
            self.add(uri, TKG.вместимостьСтадиона, self.lit(profile["stadium_seats"], XSD.integer))
        self.stats["clubs"] += 1

    def add_player(self, r, second_citizenship=None):
        uri = RES[local_name(r["name"], r["player_id"])]
        self.add(uri, RDF.type, TKG.Игрок)
        self.add(uri, RDFS.label, Literal(r["name"]))
        self.add(uri, TKG.идентификаторTransfermarkt, Literal(r["player_id"]))
        if r["date_of_birth"]:
            self.add(uri, TKG.датаРождения, Literal(r["date_of_birth"][:10] + "T00:00:00", datatype=XSD.dateTime))
        self.add(uri, TKG.рост, self.lit(r["height_in_cm"], XSD.integer))
        self.add(uri, TKG.рабочаяНога, self.lit(r["foot"]))
        position = r["sub_position"] or (r["position"] if r["position"] != "Missing" else None)
        self.add(uri, TKG.позиция, self.lit(position))
        self.add(uri, TKG.рыночнаяСтоимостьЕвро, self.lit(dec(r["market_value_in_eur"]), XSD.decimal))
        self.add(uri, TKG.гражданство, self.country(r["country_of_citizenship"]))
        if second_citizenship:  # второе гражданство есть только в players Kaggle
            self.add(uri, TKG.гражданство, self.country(second_citizenship))
            self.stats["players_second_citizenship"] += 1
        self.stats["players"] += 1
        return uri

    def add_career(self, player, moves, kaggle):
        """Переходы одного игрока, отсортированные по дате; kaggle — совпавшие строки Kaggle."""
        prev = None
        for m, k, (cls, rule) in zip(moves, kaggle, classify(moves, kaggle)):
            if cls is None:
                self.stats[f"skipped: {rule}"] += 1
                continue
            name = local_name("Переход", m["player_name"], m["transfer_date"])
            if name in self.move_names:  # два перехода игрока в один день
                name = local_name(name, m["from_club_id"], m["to_club_id"])
            self.move_names.add(name)
            uri = RES[name]
            start = season_start(m["transfer_season"])
            src, dst = m["from_club_id"], m["to_club_id"]

            self.add(uri, RDF.type, cls)
            self.add(uri, RDFS.label, Literal(
                f"{m['player_name']}: {m['from_club_name']} → {m['to_club_name']} ({m['transfer_date']})"))
            self.add(uri, TKG.игрокПерехода, player)
            if src not in PSEUDO_CLUB_IDS:
                self.add(uri, TKG.изКлуба, self.club_uri[src])
                for code in self.club_leagues.get((src, start), ()):
                    self.add(uri, TKG.лигаИсточника, self.league(code))
            self.add(uri, TKG.вКлуб, self.club_uri[dst])
            for code in self.club_leagues.get((dst, start), ()):
                self.add(uri, TKG.лигаПолучателя, self.league(code))
            self.add(uri, TKG.вСезоне, self.season(start))
            self.add(uri, TKG.датаПерехода, Literal(m["transfer_date"] + "T00:00:00", datatype=XSD.dateTime))
            fee, fee_source = effective_fee(m, k)
            self.add(uri, TKG.суммаЕвро, self.lit(dec(fee), XSD.decimal))
            self.add(uri, TKG.стоимостьИгрокаЕвро, self.lit(dec(m["market_value_in_eur"]), XSD.decimal))
            self.add(uri, TKG.источникТипа, Literal(rule))
            if prev is not None:
                self.add(prev, TKG.следующийПереход, uri)
            prev = uri

            self.stats[f"moves: {cls.split('#')[-1]}"] += 1
            self.stats["moves_total"] += 1
            self.stats["moves_matched_kaggle"] += k is not None
            self.stats["moves_type_from_kaggle"] += rule == "Kaggle"
            self.stats["moves_fee_from_kaggle"] += fee_source == "kaggle"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from-season", type=int, default=2015, help="первый сезон (год начала)")
    ap.add_argument("--to-season", type=int, default=2025, help="последний сезон (год начала)")
    ap.add_argument("--scope", choices=["top5", "all"], default="top5",
                    help="top5 — только игроки, связанные с клубами топ-5 лиг; all — все переходы окна")
    ap.add_argument("--players", help="имена игроков через запятую (учебный граф, вся карьера)")
    ap.add_argument("--reason", action="store_true", help="добавить онтологию и выполнить вывод OWL RL")
    ap.add_argument("--out", default=str(OUT_DIR / "transfer-kg-data.ttl"))
    args = ap.parse_args()
    t0 = time.time()

    players = {r["player_id"]: r for r in read_table("players")}
    clubs = {r["club_id"]: r for r in read_table("clubs")}
    competitions = {r["competition_id"]: r for r in read_table("competitions")}
    transfers = list(read_table("transfers"))

    # Лига клуба по сезонам: Kaggle (по 2024/25) + таблица clubs для более поздних сезонов.
    club_leagues = defaultdict(list)
    for p in read_club_league():
        club_leagues[(p["club_id"], int(p["season"]))].append(p["league_id"])
    kaggle_last = max(s for _, s in club_leagues)
    for c in clubs.values():
        if c["last_season"] and int(c["last_season"]) > kaggle_last:
            club_leagues[(c["club_id"], int(c["last_season"]))].append(c["domestic_competition_id"])

    def in_top5(club_id, season_label):
        return any(code in TOP5_LEAGUES for code in club_leagues.get((club_id, season_start(season_label)), ()))

    # --- отбор переходов ----------------------------------------------------
    if args.players:
        wanted = {n.strip().lower() for n in args.players.split(",")}
        ids = {pid for pid, p in players.items() if p["name"].lower() in wanted}
        missing = wanted - {players[i]["name"].lower() for i in ids}
        if missing:
            sys.exit(f"Не найдены игроки: {', '.join(sorted(missing))}")
        selected = [t for t in transfers if t["player_id"] in ids]
    else:
        window = [t for t in transfers
                  if args.from_season <= season_start(t["transfer_season"]) <= args.to_season]
        if args.scope == "top5":  # клуб был в топ-5 именно в сезоне перехода
            ids = {t["player_id"] for t in window
                   if in_top5(t["to_club_id"], t["transfer_season"]) or in_top5(t["from_club_id"], t["transfer_season"])}
            selected = [t for t in window if t["player_id"] in ids]
        else:
            selected = window

    careers = defaultdict(list)
    for t in selected:
        careers[t["player_id"]].append(t)
    for moves in careers.values():
        moves.sort(key=lambda t: t["transfer_date"])

    # --- клубы: название из clubs, иначе самое частое название в transfers ---
    names = defaultdict(Counter)
    for t in selected:
        for side in ("from", "to"):
            cid = t[f"{side}_club_id"]
            if cid not in PSEUDO_CLUB_IDS:
                names[cid][t[f"{side}_club_name"] or f"club {cid}"] += 1

    b = GraphBuilder(competitions, {r["id"]: r for r in read_kaggle("leagues")}, club_leagues)
    for cid, counter in names.items():
        profile = clubs.get(cid)
        b.add_club(cid, profile["name"] if profile else counter.most_common(1)[0][0], profile)

    # --- переходы Kaggle тех же игроков: (игрок, год начала сезона, откуда, куда) ---
    def move_key(t):
        return t["player_id"], season_start(t["transfer_season"]), t["from_club_id"], t["to_club_id"]

    kaggle_moves = {}
    for k in read_kaggle_transfers():
        if k["player_id"] in careers:
            key = (k["player_id"], k["year"],
                   KAGGLE_CLUB_ALIASES.get(k["left_club_id"], k["left_club_id"]),
                   KAGGLE_CLUB_ALIASES.get(k["joined_club_id"], k["joined_club_id"]))
            kaggle_moves.setdefault(key, k)
    # Ключ неуникален, если у игрока два перехода X→Y в одном сезоне (продажа и возврат из аренды):
    # строку Kaggle нельзя однозначно отнести ни к одному из них — такие переходы не сопоставляем.
    for key, n in Counter(move_key(t) for t in selected).items():
        if n > 1 and kaggle_moves.pop(key, None):
            b.stats["kaggle_ambiguous_keys"] += 1

    second_citizenship = {r["id"]: r["citizenship_2"] for r in read_kaggle("players")
                          if r["id"] in careers and r["citizenship_2"]}
    for pid, moves in careers.items():
        player = b.add_player(players[pid], second_citizenship.get(pid))
        b.add_career(player, moves, [kaggle_moves.get(move_key(t)) for t in moves])

    b.stats["leagues"] = len(b.leagues)
    b.stats["countries"] = len(b.countries)
    b.stats["seasons"] = len(b.seasons)
    b.stats["triples_asserted"] = len(b.g)

    # --- логический вывод (только для небольших графов) ---------------------
    out = args.out
    if args.reason:
        import owlrl
        # Онтология + факты — этот файл открывают в Protégé и запускают ризонер там.
        b.g.parse(ONTOLOGY_FILE, format="turtle")
        b.g.serialize(destination=out, format="turtle", encoding="utf-8")
        out = re.sub(r"\.ttl$", "", out) + "-inferred.ttl"
        b.stats["triples_with_ontology"] = len(b.g)
        owlrl.DeductiveClosure(owlrl.OWLRL_Semantics, axiomatic_triples=False,
                               datatype_axioms=False).expand(b.g)
        b.stats["triples_after_reasoning"] = len(b.g)
        b.stats["inconsistent"] = len(list(b.g.subjects(RDF.type, OWL.Nothing)))
        for what, triple in [("предшествует", (None, TKG.предшествует, None)),
                             ("отправилИгрокаВ", (None, TKG.отправилИгрокаВ, None)),
                             ("переходыИгрока", (None, TKG.переходыИгрока, None)),
                             ("КлубТоп5", (None, RDF.type, TKG.КлубТоп5)),
                             ("ПереходВТоп5", (None, RDF.type, TKG.ПереходВТоп5))]:
            b.stats[f"inferred: {what}"] = len(list(b.g.triples(triple)))
        _drop_reasoner_noise(b.g)

    b.g.serialize(destination=out, format="turtle", encoding="utf-8")
    b.stats["seconds"] = round(time.time() - t0, 1)
    stats_file = OUT_DIR / (re.sub(r"\.ttl$", "", args.out.replace("\\", "/").split("/")[-1]) + ".stats.json")
    stats_file.write_text(json.dumps(dict(sorted(b.stats.items())), indent=2, ensure_ascii=False), encoding="utf-8")
    for k, v in sorted(b.stats.items()):
        print(f"{k:32} {v}")
    print(f"-> {out}")


def _drop_reasoner_noise(g: Graph):
    """OWL RL добавляет тривиальные триплеты (x sameAs x, x a owl:Thing и т. п.) — убираем их."""
    noise = [t for t in g if (t[1] == OWL.sameAs and t[0] == t[2])
             or (t[1] == RDF.type and t[2] in (OWL.Thing, RDFS.Resource))
             or isinstance(t[0], Literal)]
    for t in noise:
        g.remove(t)


if __name__ == "__main__":
    main()
