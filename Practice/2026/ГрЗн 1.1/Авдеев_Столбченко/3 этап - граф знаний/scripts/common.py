"""Общие пути и функции чтения CSV для всех скриптов."""
import csv
import gzip
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TM_DIR = ROOT / "data" / "transfermarkt"      # transfermarkt-datasets (скачивает download.py)
KAGGLE_DIR = ROOT / "data" / "kaggle"         # Kaggle otaviofbrito (кладётся вручную)
OUTPUT_DIR = ROOT / "output"
ONTOLOGY_FILE = ROOT / "ontology" / "transfer-kg.ttl"
GRAPH_FILE = OUTPUT_DIR / "graph.ttl"

# Коды лиг топ-5 в Transfermarkt: АПЛ, Ла Лига, Серия А, Бундеслига, Лига 1
TOP5_LEAGUES = {"GB1", "ES1", "IT1", "L1", "FR1"}

# ID «псевдоклубов» Transfermarkt: Without Club, Retired, Career break, Unknown, Ban
PSEUDO_CLUBS = {"515", "123", "2113", "75", "2077"}


def clean(row):
    """Пустые строки в CSV превращаем в None."""
    return {k: (v.strip() if v and v.strip() else None) for k, v in row.items()}


def read_tm(name):
    """Таблица transfermarkt-datasets (сжатый csv.gz)."""
    with gzip.open(TM_DIR / f"{name}.csv.gz", "rt", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            yield clean(row)


def read_kaggle(name):
    """Таблица Kaggle (обычный csv)."""
    with open(KAGGLE_DIR / f"{name}.csv", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            yield clean(row)


def season_start(label):
    """Сезон Transfermarkt '23/24' -> 2023, '99/00' -> 1999."""
    year = int(label[:2])
    return 1900 + year if year >= 90 else 2000 + year
