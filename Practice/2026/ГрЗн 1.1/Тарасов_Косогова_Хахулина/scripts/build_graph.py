"""Собирает N-Triples из протоколов партий."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from rdflib import Graph

from protocol_graph import add_game_facts, add_player_profiles
from rdf_probe import ROOT, exclusion_reason

def build(source, version, paths, output):
    """Записать граф атомарно. При ошибке оставить прежнюю выгрузку."""
    output.parent.mkdir(parents=True, exist_ok=True)
    # В каждый экспорт включаем и OWL-схему, и факты, чтобы файл был самодостаточен.
    schema = Graph()
    for name in ("polemica_v2.ttl", "protocol_import.ttl"):
        schema.parse(ROOT / "ontology" / name, format="turtle")

    profiles = {}
    exclusions = {}
    timeline_issues = defaultdict(list)
    vote_conflicts = {}
    vote_repairs = {}
    stats = Counter()
    game_ids = set()

    # Пишем во временный файл рядом с результатом; готовый граф заменит старый
    # только после успешной обработки всех JSON.
    temporary = NamedTemporaryFile(prefix=f".{output.name}.", suffix=".tmp",
                                   dir=output.parent, delete=False)
    temp_path = Path(temporary.name)
    temporary.close()
    open_output = gzip.open if output.name.endswith(".gz") else open
    options = {"compresslevel": 1} if output.name.endswith(".gz") else {}
    try:
        with open_output(temp_path, "wb", **options) as stream:
            schema.serialize(stream, format="nt", encoding="utf-8")
            stats["schema_triples"] = len(schema)
            # Отдельный маленький Graph на игру позволяет сериализовать её сразу,
            # вместо удержания миллионов троек полного набора в памяти.
            for index, path in enumerate(paths, 1):
                try:
                    record = json.loads(path.read_text(encoding="utf-8"))
                    gid = record["id"]
                    if gid != int(path.stem) or gid in game_ids:
                        raise ValueError("Повтор ID или ID не совпадает с именем файла")
                    game_ids.add(gid)
                    reason = exclusion_reason(record)
                    if reason:
                        exclusions[gid] = reason
                    else:
                        graph = Graph()
                        add_game_facts(graph, record, version, path.relative_to(source).as_posix(),
                                       stats, profiles, timeline_issues, vote_conflicts, vote_repairs)
                        graph.serialize(stream, format="nt", encoding="utf-8")
                        stats["games"] += 1
                        stats["data_triples"] += len(graph)
                except (KeyError, TypeError, ValueError) as error:
                    raise ValueError(f"Ошибка импорта {path}: {error}") from error
                if index % 2000 == 0:
                    print(f"{version}: обработано {index} из {len(paths)}", flush=True)
            # Профили аккаунтов дополняются по всей выгрузке, поэтому записываем
            # их в конце, когда уже собраны все варианты ника.
            profile_graph = Graph()
            add_player_profiles(profile_graph, profiles)
            profile_graph.serialize(stream, format="nt", encoding="utf-8")
            stats["data_triples"] += len(profile_graph)
        temp_path.replace(output)
    finally:
        temp_path.unlink(missing_ok=True)
    return {
        "version": version,
        "input_games": len(paths),
        "imported_games": stats["games"],
        "excluded_games": len(exclusions),
        "known_players": len(profiles),
        "schema_triples": stats["schema_triples"],
        "data_triples": stats["data_triples"],
        "rdf_triples": stats["schema_triples"] + stats["data_triples"],
        "games_with_end_phase": stats["games_with_end_phase"],
        "games_with_end_reason": stats["games_with_end_reason"],
        "exits": stats["exits"],
        "discarded_shots_after_exit": stats["discarded_shots_after_exit"],
        "games_with_vote_conflicts": len(vote_conflicts),
        "games_with_repaired_votes": len(vote_repairs),
        "discarded_vote_records": sum(map(len, vote_repairs.values())),
        "timeline_issues": {key: len(ids) for key, ids in sorted(timeline_issues.items())},
    }, {"excluded": exclusions, "timeline_issue_games": timeline_issues,
        "vote_conflicts": vote_conflicts, "vote_repairs": vote_repairs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="каталог протоколов; по умолчанию examples")
    parser.add_argument("--version", choices=("demo", "v1", "v2", "v3"), default="demo")
    parser.add_argument("--output", type=Path, help="путь к файлу .nt или .nt.gz")
    parser.add_argument("--report", type=Path, help="отдельный JSON со списками исключений и пробелов")
    parser.add_argument("--game", type=int, action="append", help="ID игры для точечной выгрузки")
    parser.add_argument("--limit", type=int, help="ограничить количество входных протоколов")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit должен быть положительным")

    # Версия выбирает ровно одну распакованную выгрузку. --game и --limit
    # удобны для короткого ручного примера; обычный запуск обрабатывает всё.
    source = args.input if args.input else ROOT / "examples"
    paths = sorted(source.rglob("*.json"))
    if args.game:
        paths = [p for p in paths if int(p.stem) in args.game]
        missing = set(args.game) - {int(p.stem) for p in paths}
        if missing:
            parser.error(f"В {args.version} не найдены игры {sorted(missing)}")
    if args.limit:
        paths = paths[:args.limit]
    if not paths:
        parser.error(f"В {source} не найдены протоколы")
    suffix = "-sample" if args.limit or args.game else ""
    output = args.output or ROOT / "graphs" / f"polemica-{args.version}{suffix}.nt.gz"
    if not (output.name.endswith(".nt") or output.name.endswith(".nt.gz")):
        parser.error("--output должен оканчиваться на .nt или .nt.gz")
    if args.report and args.report.resolve() == output.resolve():
        parser.error("Путь отчёта должен отличаться от пути графа")

    summary, detail = build(source, args.version, paths, output)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps({"summary": summary, **detail}, ensure_ascii=False, indent=2),
                               encoding="utf-8")
    print(json.dumps({"output": str(output.resolve()), **summary}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
