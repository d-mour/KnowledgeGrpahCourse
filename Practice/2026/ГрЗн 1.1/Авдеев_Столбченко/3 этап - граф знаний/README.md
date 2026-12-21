# Этап 3. Граф знаний и SPARQL

Проект «Граф знаний футбольного трансферного рынка» использует онтологию и семь компетентностных вопросов второго этапа. Статистика графа, результаты и ограничения описаны в отчёте. [Отчёт](%D0%9E%D1%82%D1%87%D0%B5%D1%82%203%20%D1%8D%D1%82%D0%B0%D0%BF.md)

## Запуск запросов

Откройте PowerShell в папке этого этапа. Для запуска используется готовый `output/graph.ttl`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -X utf8 scripts\run_queries.py
```

Введите номер вопроса от 1 до 7, `все` для полного прогона или `0` для выхода. Ключ `--all` выполняет все запросы без меню и записывает `output/results/summary.txt`. Тексты запросов находятся в списке `QUERIES` в `scripts/run_queries.py`.

## Пересборка графа

1. Установите зависимости по командам выше.
2. Скачайте вручную `transfers.csv`, `club_league.csv` и `leagues.csv` и положите их в `data/kaggle/`. [Датасет Kaggle](https://www.kaggle.com/datasets/otaviofbrito/soccer-player-transfer-dataset)
3. Выполните команды из папки этапа.

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts\download.py
.\.venv\Scripts\python.exe -X utf8 scripts\check_data.py
.\.venv\Scripts\python.exe -X utf8 scripts\build_graph.py
```

| Скрипт | Результат |
|---|---|
| `download.py` | Загружает пять таблиц transfermarkt-datasets в `data/transfermarkt/` и проверяет наличие файлов Kaggle |
| `check_data.py` | Записывает сведения о пропусках, псевдоклубах и других особенностях данных в `output/data_problems.txt` |
| `build_graph.py` | Собирает `output/graph.ttl` и записывает статистику в `output/graph_stats.txt` |
| `run_queries.py` | Выполняет SPARQL и записывает ответы в `output/results/` |

Готовый граф служит входом для ноутбуков четвёртого этапа. [Эмбеддинги графа знаний](../4%20этап%20-%20embedding/README.md) · [Инструкция по показу SPARQL](%D0%9F%D0%BE%D0%BA%D0%B0%D0%B7/%D0%9A%D0%B0%D0%BA%20%D0%BF%D0%BE%D0%BA%D0%B0%D0%B7%D1%8B%D0%B2%D0%B0%D1%82%D1%8C%20SPARQL-%D0%B7%D0%B0%D0%BF%D1%80%D0%BE%D1%81%D1%8B.pdf)
