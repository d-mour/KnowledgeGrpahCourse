"""Скачивание исходных таблиц transfermarkt-datasets (dcaribou, CC0-1.0).

Файлы берутся из публичного бакета Cloudflare R2, на который ссылается README
репозитория https://github.com/dcaribou/transfermarkt-datasets.
Повторный запуск не перекачивает уже скачанные файлы (--force — перекачать).

    python scripts/download.py [--force]
"""
import argparse
import hashlib
import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE_URL = "https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data"
TABLES = ["competitions", "countries", "clubs", "players", "transfers", "player_valuations"]

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"


def download(url: str, dest: Path, retries: int = 3) -> None:
    tmp = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "transfer-kg-student-project"})
            with urllib.request.urlopen(req, timeout=60) as resp, open(tmp, "wb") as f:
                while chunk := resp.read(1 << 16):
                    f.write(chunk)
            tmp.replace(dest)
            return
        except Exception as e:  # сеть/таймаут — повторяем с паузой
            print(f"  попытка {attempt}/{retries} не удалась: {e}", file=sys.stderr)
            time.sleep(2 * attempt)
    raise RuntimeError(f"не удалось скачать {url}")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="перекачать уже скачанные файлы")
    args = ap.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    manifest = {"source": BASE_URL, "license": "CC0-1.0", "files": {}}
    for table in TABLES:
        name = f"{table}.csv.gz"
        dest = RAW_DIR / name
        if dest.exists() and not args.force:
            print(f"[skip] {name} уже есть")
        else:
            print(f"[get ] {name}")
            download(f"{BASE_URL}/{name}", dest)
        manifest["files"][name] = {"bytes": dest.stat().st_size, "sha256": sha256(dest)}

    manifest["downloaded_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (RAW_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Готово: {RAW_DIR}")


if __name__ == "__main__":
    main()
