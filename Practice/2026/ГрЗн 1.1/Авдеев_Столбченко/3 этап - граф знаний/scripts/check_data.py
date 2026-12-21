"""Шаг 2. Проверка данных: считаем проблемы, с которыми столкнулись при сборе.

Результат печатается и сохраняется в output/data_problems.txt — эти числа вошли в отчёт.

    python scripts/check_data.py
"""
from collections import Counter, defaultdict

from common import OUTPUT_DIR, PSEUDO_CLUBS, read_kaggle, read_tm, season_start

SNAPSHOT_DATE = "2026-07-06"  # дата снимка transfermarkt-datasets


def percent(part, total):
    return f"{part} из {total} ({100 * part / total:.1f}%)"


def main():
    lines = []

    def report(text=""):
        print(text)
        lines.append(text)

    transfers = list(read_tm("transfers"))
    clubs = {c["club_id"] for c in read_tm("clubs")}
    countries = {c["country_name"] for c in read_tm("countries")}
    n = len(transfers)

    report("=== transfermarkt-datasets: transfers ===")
    report(f"Всего переходов: {n}")
    report("Типа перехода (аренда / покупка / возврат) в таблице нет — есть только сумма.")

    fees = Counter("пусто" if t["transfer_fee"] is None
                   else "0" if float(t["transfer_fee"]) == 0 else "больше 0" for t in transfers)
    for kind in ("пусто", "0", "больше 0"):
        report(f"Сумма перехода «{kind}»: {percent(fees[kind], n)}")

    pseudo = sum(1 for t in transfers if t["from_club_id"] in PSEUDO_CLUBS or t["to_club_id"] in PSEUDO_CLUBS)
    report(f"Переходы с псевдоклубами (Without Club, Retired, ...): {pseudo}")

    used_clubs = {t["from_club_id"] for t in transfers} | {t["to_club_id"] for t in transfers}
    report(f"Клубов в transfers: {len(used_clubs)}, из них есть в таблице clubs: {len(used_clubs & clubs)}")

    names = defaultdict(set)
    for t in transfers:
        names[t["from_club_id"]].add(t["from_club_name"])
        names[t["to_club_id"]].add(t["to_club_name"])
    report(f"Клубов с несколькими названиями: {sum(1 for v in names.values() if len(v) > 1)}")

    report(f"Переходов «в тот же клуб»: {sum(1 for t in transfers if t['from_club_id'] == t['to_club_id'])}")
    report(f"Переходов с датой позже снимка {SNAPSHOT_DATE}: {sum(1 for t in transfers if t['transfer_date'] > SNAPSHOT_DATE)}")

    report()
    report("=== transfermarkt-datasets: players, competitions ===")
    player_countries = Counter(p["country_of_citizenship"] for p in read_tm("players") if p["country_of_citizenship"])
    unknown = [c for c in player_countries if c not in countries]
    report(f"Названий стран у игроков, которых нет в таблице countries: {len(unknown)} "
           f"(например: {', '.join(sorted(unknown, key=player_countries.get, reverse=True)[:5])})")
    comp_names = Counter(c["name"] for c in read_tm("competitions"))
    report(f"Повторяющиеся названия турниров: {[name for name, k in comp_names.items() if k > 1]}")

    report()
    report("=== Kaggle: transfers ===")
    kaggle = list(read_kaggle("transfers"))
    k = len(kaggle)
    report(f"Всего переходов: {k}")
    report("Точной даты нет — только год начала сезона (поле year).")
    for kind, count in Counter(r["transfer_type"] for r in kaggle).most_common():
        report(f"transfer_type = «{kind}»: {percent(count, k)}")
    report(f"Сумма 0: {percent(sum(1 for r in kaggle if float(r['transfer_fee'] or 0) == 0), k)}")
    report(f"Псевдоклуб Retired с ID -5 (в transfermarkt-datasets у него ID 123): "
           f"{sum(1 for r in kaggle if '-5' in (r['left_club_id'], r['joined_club_id']))} строк")

    report()
    report("=== Сопоставление двух источников ===")
    key_counts = Counter((t["player_id"], season_start(t["transfer_season"]), t["from_club_id"], t["to_club_id"])
                         for t in transfers)
    kaggle_keys = {(r["player_id"], int(r["year"]), r["left_club_id"], r["joined_club_id"]) for r in kaggle}
    matched = sum(count for key, count in key_counts.items() if key in kaggle_keys)
    report(f"Переходов transfermarkt-datasets, найденных в Kaggle: {percent(matched, n)}")
    report(f"Неоднозначных ключей (два перехода X→Y у игрока в одном сезоне): "
           f"{sum(1 for v in key_counts.values() if v > 1)}")

    report()
    report("=== Kaggle: club_league ===")
    league_codes = {r["league_id"] for r in read_kaggle("club_league")}
    tm_codes = {c["competition_id"] for c in read_tm("competitions")}
    report(f"Кодов лиг: {len(league_codes)}, из них есть в competitions: {len(league_codes & tm_codes)}")
    seasons = [int(r["season"]) for r in read_kaggle("club_league")]
    report(f"Сезоны: с {min(seasons)} по {max(seasons)}")

    OUTPUT_DIR.mkdir(exist_ok=True)
    (OUTPUT_DIR / "data_problems.txt").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
