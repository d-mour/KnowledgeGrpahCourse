# UFC: граф побед бойцов

Курс «Графы знаний», группа 1.1. Авторы проекта: Изаак Герман и Махнева Ирина.

В проекте описаны бойцы UFC, результаты боёв, турниры, весовые категории и позиции в рейтингах. Подготовленный датасет содержит 2 778 бойцов, 8 958 боёв и 795 турниров.

## Материалы

| Этап | Файлы |
| --- | --- |
| Тема проекта | [Презентация первого этапа](presentations/01-ufc-project.pptx) |
| Данные и онтология | [Презентация второго этапа](presentations/02-ufc-data-and-ontology.pptx), [актуальная онтология OWL в Turtle](ontology/ufc-ontology.ttl), [описание источников](SOURCES.md) |
| Граф и SPARQL | [Компетентностные вопросы](КВ.md), [запросы](queries/), [ноутбук RDFLib](notebooks/rdflib.ipynb), [ноутбук SPARQL](notebooks/sparql_competency_questions.ipynb), [ответы](data/results/) |
| Эмбеддинги | [Отчёт](EMBEDDING.md), [скрипты](scripts/), [метрики, кластеры, ранги и веса модели](data/embeddings/) |

Презентации сохраняют содержание соответствующих этапов. Текущие классы и свойства сверяйте с файлом `ontology/ufc-ontology.ttl`. Исходные выгрузки находятся в `data/raw/`, обработанные таблицы в `data/processed/`, результаты сверки в `data/verification/`.

## Запуск RDFLib и SPARQL

Команды выполняются из папки проекта в окружении Python 3.12.

```sh
python -m pip install -r requirements-console.txt
python console/build_graph.py
python console/run_questions.py
```

Скрипт сборки создаёт `data/processed/ufc-knowledge-graph.ttl` из приложенных таблиц и онтологии. Второй скрипт предлагает выбрать вопрос по номеру или принимает номер сразу, например `python console/run_questions.py 3`. Проверка семи ответов по исходным данным запускается командой `python scripts/verify_competency_questions.py`.

Для запуска ноутбуков установите `requirements-rdflib.txt`. Для пересборки обработанных таблиц из исходных выгрузок установите `requirements.txt` и выполните `python scripts/build_dataset.py`. При необходимости пример для Protégé создаётся командой `python scripts/build_ontology.py`.

## Запуск экспериментов с эмбеддингами

Сохранённые результаты можно посмотреть в отчёте или вывести командой `python scripts/embeddings.py metrics`. Повторный запуск использует граф, собранный предыдущим шагом:

```sh
python -m pip install -r requirements-embeddings.txt
python scripts/embeddings.py train
```

Обучение выполняется на CPU. Скрипт также создаёт локальные файлы троек и RDF-гипотез. После обучения пример можно проверить командой `python scripts/embeddings.py predict "Ислам Махачев" --limit 3`.
