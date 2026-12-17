import argparse
from pathlib import Path

from .config import KINDS, WIKIS
from .pipeline import run


def main() -> None:
    parser = argparse.ArgumentParser(description="Выгрузка персонажей, причуд и сражений с вики «Моей геройской академии».")
    parser.add_argument("--langs", nargs="+", choices=sorted(WIKIS), default=["ru", "en"])
    parser.add_argument("--kinds", nargs="+", choices=KINDS, default=list(KINDS))
    parser.add_argument("--limit", type=int, default=None, help="не больше N страниц каждого вида (для пробного запуска)")
    parser.add_argument("--delay", type=float, default=1.0, help="пауза между запросами, секунды")
    parser.add_argument("--refresh", action="store_true", help="скачать всё заново, не глядя на кэш")
    parser.add_argument("--no-redirects", action="store_true", help="не собирать перенаправления")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()
    manifest = run(args.data_dir, args.langs, args.kinds, limit=args.limit, delay=args.delay,
                   refresh=args.refresh, resolve_redirects=not args.no_redirects)
    print("Готово:", manifest["stats"])


if __name__ == "__main__":
    main()
