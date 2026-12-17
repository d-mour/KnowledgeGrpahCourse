# 05. RDFLib

- [questions.py](questions.py) загружает Turtle, выполняет запросы и печатает таблицы ответов
- [populate-onotology.py](populate-onotology.py) добавляет в базовый Turtle экземпляры из локальных JSON и дополняет типы локаций через STAPI

## Просмотр вопросов и запуск запросов

Запускайте команды из корня папки команды в Python 3.12.

```bash
python -m pip install -r requirements.txt
python 05_RDFLib/questions.py --list
python 05_RDFLib/questions.py --ttl startrek.ttl -q 1
```

Первая команда со скриптом печатает список вопросов. Вторая использует локальный граф и запрос № 1. Параметр `--show` добавляет текст запроса, а `--limit 0` выводит все строки результата.

## Наполнение экземплярами

Скрипт принимает папку локальных JSON, входной Turtle и путь для результата. В папке ожидаются `episodes.json`, `characters.json`, `species.json`, `titles.json`, `occupations.json` и `spacecraft_classes.json`. Ключ `--aliases` принимает необязательный JSON с алиасами.

```bash
python 05_RDFLib/populate-onotology.py --data finalized --input 03_Онтология/ontology.ttl --output startrek.ttl
```

Для этой команды нужны подготовленные выгрузки. Она наполняет схему данными из JSON. Воспроизведение ручных дополнений рабочего снимка требует исходных материалов.
