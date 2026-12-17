# Граф знаний для интерпретации кодов OBD-II

Бурносов и Якименко, ГрЗн 1.1

Связали коды ошибок зажигания и топливоподачи бензинового двигателя с возможными причинами, симптомами и компонентами. Данные дополнили из [OBDex](https://github.com/foerbsnavi/OBDex).

[Онтология для Protégé](ontology/obd-vehicle-codes.owl) · [8 запросов SPARQL](queries/) · [Ноутбук с TransE](embeddings/obd_kg_embeddings.ipynb) · [Результаты](embeddings/results/metrics.json)

## Запуск

Из папки проекта с Python 3.13:

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/run_sparql.py queries/03_common_causes.rq
jupyter lab embeddings/obd_kg_embeddings.ipynb
```

Запрос ищет общие причины для P0301 и P0171. В ноутбуке сохранены результаты обучения, кластеризации, классификации и поиска скрытых связей.
