# XCOM 2: граф знаний для подготовки отряда к угрозам миссии

**Автор:** Бармичев Григорий Андреевич, P3310.

Граф знаний объединяет данные сохранений XCOM 2: War of the Chosen с правилами игры. Он помогает проверить, кто в отряде может противостоять конкретной угрозе, какие условия для этого нужны и что изменится при замене бойца.

## Материалы проекта

| Материал | Ссылки |
| --- | --- |
| Презентация | [PPTX](docs/report.pptx) · [PDF](docs/report.pdf) |
| Онтология | [XCOM_WotC.owl](ontology/XCOM_WotC.owl) · [Модули](ontology/modules/) · [Ограничения SHACL](ontology/shapes/) |
| Данные | [Выгрузки четырёх кампаний](data/exports/) · [Скрипты экспорта](scripts/export/) |
| SPARQL | [Девять компетентностных вопросов](docs/questions.md) · [Запросы SELECT](queries/) · [Представления CONSTRUCT](queries/views/) · [Скрипты запуска](scripts/kg/) |
| Эмбеддинги | [Ноутбук с результатами](embedding/XCOM_Embedding.ipynb) |

## Данные и результаты

- **Онтология и SPARQL.** В основном снимке 42 бойца: 6 в отряде и 36 в резерве. Запросы сопоставляют изученные навыки и выданную экипировку с требованиями игровых правил.
- **Эмбеддинги.** Для обучения TransE и DistMult использованы данные 108 бойцов из четырёх кампаний. При восстановлении навыков лучший MRR показал частотный метод (0,752). XGBoost на векторах TransE верно определил класс 105 из 107 бойцов.

## Запуск и воспроизведение

### Сборка графов и запуск SPARQL

RDF-графы собираются из приложенных JSON-выгрузок. Команды выполняются из корня проекта в Bash с Python 3.10 или новее:

```bash
python -m pip install -r requirements.txt
for id in test_a Baza wotc2017 report674; do
  python scripts/kg/import_campaign.py "data/exports/campaign_project_${id}.json" -o "data/graphs/save_${id}.ttl"
done
python -m scripts.kg.questions
```

### Эмбеддинги

После сборки графов используйте отдельное окружение Python 3.12. В Linux сначала установите CPU-версию PyTorch:

```bash
python -m pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
```

Затем установите зависимости и запустите ноутбук:

```bash
python -m pip install -r embedding/requirements.txt
python -m jupyterlab embedding/XCOM_Embedding.ipynb
```
