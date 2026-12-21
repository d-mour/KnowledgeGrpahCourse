"""Общие пути и чтение исходных CSV."""
import csv
import gzip
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
OUT_DIR = ROOT / "output"
ONTOLOGY_FILE = ROOT / "ontology" / "transfer-kg.ttl"

# Дата снимка датасета: всё, что позже, — запланированные события, а не факты.
SNAPSHOT_DATE = "2026-07-06"

TOP5_LEAGUES = {"GB1", "ES1", "IT1", "L1", "FR1"}

# Псевдоклубы Transfermarkt: не организации, а статус игрока.
PSEUDO_CLUBS = {
    "Without Club", "Retired", "Career break", "Unknown", "Ban",
    "Disqualification", "Own Youth", "Own Youth Team", "Not Registered",
}


KAGGLE_DIR = RAW_DIR / "kaggle"
KAGGLE_CLUB_LEAGUE = KAGGLE_DIR / "club_league.csv"


def read_kaggle(name: str):
    """Таблица датасета Kaggle otaviofbrito/soccer-player-transfer-dataset как словари."""
    with open(KAGGLE_DIR / f"{name}.csv", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            yield {k: (v.strip() if v and v.strip() else None) for k, v in row.items()}


def read_kaggle_transfers():
    """Переходы Kaggle: year — год начала сезона, transfer_type — Loan / End of loan / Not loan / Unknown."""
    with open(KAGGLE_DIR / "transfers.csv", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            row["year"] = int(row["year"])
            row["transfer_fee"] = float(row["transfer_fee"] or 0)
            yield row


def read_club_league():
    """Таблица Kaggle «клуб — лига — сезон»; 0 в squad/market_value означает «нет данных»."""
    with open(KAGGLE_CLUB_LEAGUE, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            yield {k: (None if v in ("", "0") and k in ("squad", "market_value") else v.strip())
                   for k, v in row.items()}


def read_table(name: str):
    """Строки таблицы как словари; пустые строки превращаются в None."""
    with gzip.open(RAW_DIR / f"{name}.csv.gz", "rt", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            yield {k: (v.strip() if v and v.strip() else None) for k, v in row.items()}
