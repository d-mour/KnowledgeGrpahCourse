"""Создать локальную выборку из основного CSV raymond9326/clash-royale-battles."""
from pathlib import Path
import sys

import pandas as pd
from rdflib import Graph, Namespace


FOLDER = Path(__file__).resolve().parent
SOURCE = Path.home() / "Downloads" / "clash_royale_battles.csv"
SAMPLE = FOLDER / "battles.csv.gz"
COLUMNS = [f"{side}_card_{i}" for side in ("player", "opponent") for i in range(1, 9)]


def prepare(source, size=10_000):
    graph = Graph().parse(FOLDER.parent / "data" / "updated_graph.ttl", format="turtle")
    cr = Namespace(dict(graph.namespaces())["cr"])
    names = {str(graph.value(card, cr["name"])) for card in graph.subjects(cr.elixirCost)}

    # Читаем частями и сохраняем для выборки только составы рейтинговых колод.
    chunks = pd.read_csv(source, usecols=["battle_id", "battle_type", *COLUMNS], chunksize=100_000)
    ranked = pd.concat([chunk.loc[chunk.battle_type == "pathOfLegend"] for chunk in chunks])
    ranked = ranked.drop_duplicates("battle_id")
    known = ranked[COLUMNS].isin(names).all(axis=1)
    valid = ranked.loc[known, COLUMNS]
    # В каждой из двух колод должны быть восемь разных карт.
    distinct = [len(set(row[:8])) == len(set(row[8:])) == 8
                for row in valid.itertuples(index=False, name=None)]
    valid = valid.loc[distinct]
    print(f"Рейтинговых боёв {len(ranked)}, с известной стоимостью всех карт {len(valid)}")
    if len(valid) < size:
        raise ValueError(f"Недостаточно подходящих боёв для выборки из {size}")
    sample = valid.sample(n=size, random_state=42)
    sample.to_csv(SAMPLE, index=False, compression={"method": "gzip", "mtime": 0})
    print(f"Сохранено {len(sample)} боёв в {SAMPLE}")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]) if len(sys.argv) > 1 else SOURCE)
