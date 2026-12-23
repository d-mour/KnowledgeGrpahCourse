# Граф знаний Civilization VI

Граф по базовой Civilization VI. Схема онтологии находится в `ontology/civ6-schema.ttl`. После сборки откройте `ontology/civ6.owl` в Protégé. Для сборки и запуска запросов:

```sh
python -m pip install -r requirements.txt
python -X utf8 scripts/build_kg.py
python -X utf8 sparql/run_queries.py
```

Эмбеддинги — в `embedding/civ6_embeddings.ipynb`. Для запуска нужен Python 3.10 и зависимости из `embedding/requirements.txt`.

Источник данных: [игровые XML](https://github.com/mrobaczyk/civ6).

Презентация отражает ранний этап проекта. Актуальная иерархия классов приведена в схеме, результаты эксперимента с эмбеддингами — в ноутбуке.

Для дополнительной проверки SHACL после сборки установите `python -m pip install pyshacl` и выполните `python -X utf8 scripts/validation/validate_shacl.py --selftest`.
