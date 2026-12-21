# Граф знаний чемпионов League of Legends

**Участники:** Чэнь Хаолинь, Чжун Цзяцзюнь.

Проект объединяет сбор данных о чемпионах и умениях, разработку OWL-онтологии, логический вывод с HermiT, запросы SPARQL и эксперимент с векторными представлениями ComplEx.

## Материалы проекта

| Материал | Расположение |
| --- | --- |
| Презентация | [League_of_Legends_KG.pptx](League_of_Legends_KG.pptx) |
| OWL-онтология (классы, свойства и аксиомы) | [lol_schema.owl](ontology/output/ontologies/lol_schema.owl) |
| Сбор и подготовка данных | [data](data/) |
| Построение онтологии и логический вывод | [ontology](ontology/) |
| Компетентностные вопросы и ответы | [Вопросы](ontology/competency_questions/QUESTIONS_RU.md), [ответы](ontology/competency_questions/ANSWERS_RU.md) |
| Запросы и проверка | [SPARQL](ontology/sparql/), [DL и SPARQL](ontology/queries/), [результаты](ontology/output/README.md), [скриншоты](ontology/evidence/) |
| Векторные представления | [Отчёт](embeddings/reports/report.md), [ноутбук](embeddings/notebooks/embeddings.ipynb), [исходный код](embeddings/src/), [метрики и результаты](embeddings/results/champion_holdout/) |

## Данные и воспроизведение

Использован снимок Riot Data Dragon 16.20.1 (ru_RU) с 173 чемпионами и 865 основными умениями. Разметка качественных эффектов охватывает Карму, Люкс и Моргану. Подготовленные входные данные сохранены в `data/16.20.1/ru_RU/`, `ontology/source/` и `embeddings/data/`. Последние два каталога также позволяют запускать соответствующие эксперименты отдельно. Исходные сетевые ответы и кэш изображений можно восстановить скриптом `data/fetch_lol_data.py` (для обновления требуется интернет).

### Онтология и запросы

Выполните из корня проекта в окружении Python с установленными зависимостями:

```powershell
python -m pip install -r ontology/requirements.txt
python ontology/build_ontology.py
```

Скрипт создаёт демонстрационный и полный графы в `ontology/output/ontologies/`. Для автоматизированной проверки HermiT нужен Protégé 5.6.9 и JDK 17. Укажите пути к установленным программам:

```powershell
.\ontology\tools\run_hermit.ps1 -ProtegeDirectory "C:/path/to/Protege-5.6.9" -JdkDirectory "C:/path/to/jdk-17"
python ontology/export_results.py
python ontology/make_diagrams.py
python ontology/sparql/run_queries.py
```

### Векторные представления

Для воспроизведения эксперимента на CPU рекомендуется Python 3.11. Из корня проекта выполните:

```powershell
python -m pip install -r embeddings/requirements.txt
python embeddings/src/run_champion_holdout.py
```

После запуска появится сгенерированный `embeddings/results/champion_holdout/graph.json` с разбиениями триплетов. Ноутбук запускает тот же эксперимент из каталога `embeddings/` или `embeddings/notebooks/`.

По указанию преподавателя сформированные графы знаний в OWL, Turtle и JSON в комплект сдачи не включены. Все необходимые для их построения исходные данные и скрипты приложены.
