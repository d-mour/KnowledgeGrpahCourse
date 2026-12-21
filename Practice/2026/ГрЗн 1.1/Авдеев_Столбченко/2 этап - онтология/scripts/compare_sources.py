"""Сопоставление переходов transfermarkt-datasets и Kaggle (otaviofbrito).

Ключ сопоставления: (ID игрока, год начала сезона, клуб-источник, клуб-получатель) —
в обоих источниках ID Transfermarkt. Скрипт считает долю совпадений и проверяет
эвристику определения типа перехода (classify в build_graph.py) по столбцу
transfer_type из Kaggle. Результат — output/source_comparison.json.

    python scripts/compare_sources.py
"""
import json
from collections import Counter, defaultdict

from build_graph import KAGGLE_CLUB_ALIASES, classify, season_start
from common import OUT_DIR, read_kaggle_transfers, read_table

# Тип Kaggle -> какой класс онтологии ему соответствует
KAGGLE_TO_CLASS = {"Loan": "Аренда", "End of loan": "ВозвратИзАренды", "Not loan": "permanent"}
PERMANENT = {"ПлатныйПереход", "БесплатныйПереход", "ПереходБезСуммы"}


def main():
    tm = list(read_table("transfers"))
    tm_players = {t["player_id"] for t in tm}

    kaggle = defaultdict(list)
    kaggle_total = 0
    stats = Counter()
    for k in read_kaggle_transfers():
        kaggle_total += 1
        if k["player_id"] in tm_players:
            kaggle[(k["player_id"], k["year"],
                    KAGGLE_CLUB_ALIASES.get(k["left_club_id"], k["left_club_id"]),
                    KAGGLE_CLUB_ALIASES.get(k["joined_club_id"], k["joined_club_id"]))].append(k)

    # неуникальные ключи (два перехода X→Y у игрока в одном сезоне) не сопоставляем
    key_counts = Counter((t["player_id"], season_start(t["transfer_season"]), t["from_club_id"], t["to_club_id"])
                         for t in tm)
    for key, n in key_counts.items():
        if n > 1 and kaggle.pop(key, None):
            stats["ambiguous_keys"] += 1

    careers = defaultdict(list)
    for t in tm:
        careers[t["player_id"]].append(t)

    confusion = Counter()  # (наш класс, тип Kaggle)
    for moves in careers.values():
        moves.sort(key=lambda t: t["transfer_date"])
        for m, (cls, _) in zip(moves, classify(moves)):
            stats["tm_transfers"] += 1
            key = (m["player_id"], season_start(m["transfer_season"]), m["from_club_id"], m["to_club_id"])
            matches = kaggle.get(key)
            if not matches:
                continue
            stats["matched"] += 1
            k_type = matches[0]["transfer_type"]
            ours = "не переход" if cls is None else cls.split("#")[-1]
            confusion[(ours, k_type)] += 1
            if k_type in KAGGLE_TO_CLASS:
                expected = KAGGLE_TO_CLASS[k_type]
                ok = ours == expected or (expected == "permanent" and ours in PERMANENT)
                stats["typed_compared"] += 1
                stats["typed_agree"] += ok
            if m["transfer_fee"] in (None,) or (m["transfer_fee"] and float(m["transfer_fee"]) == 0):
                if matches[0]["transfer_fee"] > 0:
                    stats["fee_added_by_kaggle"] += 1

    stats["kaggle_transfers_total"] = kaggle_total
    stats["kaggle_rows_for_tm_players"] = sum(len(v) for v in kaggle.values())
    result = {
        "stats": dict(stats),
        "match_rate": round(stats["matched"] / stats["tm_transfers"], 4),
        "heuristic_accuracy_on_typed": round(stats["typed_agree"] / stats["typed_compared"], 4),
        "confusion_ours_vs_kaggle": {f"{a} | {b}": n for (a, b), n in confusion.most_common()},
    }
    (OUT_DIR / "source_comparison.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
