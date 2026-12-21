"""Шаг 1. Выгрузка данных.

transfermarkt-datasets скачивается автоматически по прямым ссылкам из README проекта
https://github.com/dcaribou/transfermarkt-datasets (лицензия CC0).

Датасет Kaggle https://www.kaggle.com/datasets/otaviofbrito/soccer-player-transfer-dataset
скачивается вручную через сайт (нужен аккаунт Kaggle); файлы transfers.csv, club_league.csv
и leagues.csv нужно положить в data/kaggle. Скрипт только проверяет, что они на месте.

    python scripts/download.py
"""
import urllib.request

from common import KAGGLE_DIR, TM_DIR

BASE_URL = "https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data"
TM_TABLES = ["transfers", "players", "clubs", "competitions", "countries"]
KAGGLE_FILES = ["transfers.csv", "club_league.csv", "leagues.csv"]


def main():
    TM_DIR.mkdir(parents=True, exist_ok=True)
    for table in TM_TABLES:
        path = TM_DIR / f"{table}.csv.gz"
        if path.exists():
            print(f"{path.name}: уже скачан")
            continue
        print(f"{path.name}: скачиваю...")
        # Без своего User-Agent сервер отвечает 403 Forbidden на стандартный «Python-urllib»
        request = urllib.request.Request(f"{BASE_URL}/{table}.csv.gz", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(request, timeout=120) as response:
            path.write_bytes(response.read())
        print(f"{path.name}: {path.stat().st_size // 1024} КБ")

    missing = [name for name in KAGGLE_FILES if not (KAGGLE_DIR / name).exists()]
    if missing:
        print(f"Нет файлов Kaggle: {', '.join(missing)} — скачайте их вручную в {KAGGLE_DIR}")
    else:
        print("Файлы Kaggle на месте")


if __name__ == "__main__":
    main()
