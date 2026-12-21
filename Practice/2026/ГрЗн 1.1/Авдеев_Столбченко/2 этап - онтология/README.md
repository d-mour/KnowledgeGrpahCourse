# Этап 2. Онтология

Проект «Граф знаний футбольного трансферного рынка» (Столбченко И. В., Авдеев В. А.).

- [Отчет 2 этап.md](Отчет%202%20этап.md) — источники, сопоставление источников, онтология, проблемы данных,
  ответы на вопросы проекта, что не удалось выгрузить и что делать дальше.
- [Как показать в Protege.md](Как%20показать%20в%20Protege.md) — сценарий показа онтологии в Protégé и проверенные запросы DL Query.

## Источники

| Источник | Как получен | Где лежит |
|---|---|---|
| [transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets) (dcaribou, CC0-1.0): transfers, players, clubs, competitions, countries, player_valuations | `scripts/download.py`, прямые ссылки из README проекта, без регистрации | `data/raw/*.csv.gz`, `data/raw/manifest.json` |
| [Soccer Player Transfer Dataset](https://www.kaggle.com/datasets/otaviofbrito/soccer-player-transfer-dataset) (Otavio Brito, MIT, версия 2 от 03.09.2024): transfers, players, clubs, leagues, club_league | выгружен вручную с Kaggle | `data/raw/kaggle/*.csv` |

Оба источника построены на данных Transfermarkt, поэтому ID игроков, клубов и лиг в них совпадают.

## Как запустить

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python scripts/download.py
.venv/Scripts/python scripts/compare_sources.py
.venv/Scripts/python scripts/build_graph.py
.venv/Scripts/python scripts/run_queries.py
.venv/Scripts/python scripts/build_graph.py --players "Kevin De Bruyne,Mohamed Salah,Romelu Lukaku,Erling Haaland" --reason --out output/sample.ttl
```

- `download.py` — скачивает основной датасет. Файлы Kaggle нужно положить в `data/raw/kaggle/` вручную.
- `compare_sources.py` — сопоставляет переходы двух источников и проверяет правило определения типа по Kaggle
  (`output/source_comparison.json`).
- `build_graph.py` — граф по объёму 1 этапа: сезоны 2015/16–2025/26, игроки, связанные с клубами топ-5
  (`--from-season`, `--to-season`, `--scope top5|all`). Результат — `output/transfer-kg-data.ttl`
  и статистика `output/transfer-kg-data.stats.json`. Работает около минуты.
- `build_graph.py --players ... --reason` — граф для Protégé: онтология + карьеры нескольких игроков
  (`output/sample.ttl`) и тот же граф после вывода OWL RL (`output/sample-inferred.ttl`).
- `run_queries.py` — выполняет `queries/*.rq` и сохраняет ответы в `output/results/*.csv`.

## Структура

```
data/raw/            таблицы transfermarkt-datasets + manifest.json
data/raw/kaggle/     таблицы Kaggle
ontology/            transfer-kg.ttl — онтология (OWL 2 DL, Turtle), версия 1.0
scripts/             download.py, compare_sources.py, build_graph.py, run_queries.py, common.py
queries/             SPARQL-запросы к семи вопросам проекта (CQ1–CQ7)
output/              граф, статистика, сравнение источников, граф для Protégé, результаты запросов
```

## Кратко о результате

| | |
|---|---|
| Онтология | 17 классов, 14 объектных свойств, 13 свойств данных; профиль OWL 2 DL, HermiT без ошибок |
| Граф | 570 148 триплетов: 5 578 игроков, 41 341 переход, 4 741 клуб |
| Сопоставление источников | 60,8% переходов основного датасета нашлись в Kaggle; правило определения типа совпало с Kaggle в 97,2% случаев |
| Вопросы проекта | 7 SPARQL-запросов; CQ1–CQ4 проверены на полном графе (4–27 с в rdflib), CQ5–CQ7 — на учебном |
