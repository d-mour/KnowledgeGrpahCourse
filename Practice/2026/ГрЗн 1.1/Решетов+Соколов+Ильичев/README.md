# Граф крафтов и ограничений контрактов обмена скинов CS2

Авторы — Решетов, Соколов, Ильичев.

| Номер | Раздел | Материалы |
| --- | --- | --- |
| 01 | Тема | Граф крафтов и ограничений контрактов обмена скинов CS2. |
| 02 | Источники данных и правил | [LIS-SKINS](https://lis-skins.com/), [ByMykel/CSGO-API](https://github.com/ByMykel/CSGO-API), [Steam Support](https://help.steampowered.com/en/faqs/view/0151-608B-BCAA-D7D5), [Valve — контракты на пять Covert](https://www.counter-strike.net/newsentry/516350567072662004?l=english), [Valve — Souvenir](https://www.counter-strike.net/newsentry/685254577766793646?l=english) |
| 03 | Онтология | [Схема OWL в Turtle](cs2_ontology.ttl), [построение графа](cs2_build_graph.py) |
| 04 | Компетентностные вопросы | [Девять вопросов к графу](sparql/README.md) |
| 05 | RDFLib | [Загрузка графа и выполнение запросов](run_sparql.py) |
| 06 | SPARQL | [Девять запросов](sparql/) |
| 07 | Эмбеддинги | [Улучшенный ноутбук с результатами](cs2_graph_embeddings_practicum_improved.ipynb), [исходный эксперимент](cs2_graph_embeddings_practicum.ipynb) |
| 08 | Датасет | [CSV](cs2_skins.csv), [скрипт получения данных](cs2_skins_dataset.py) |
| 09 | Результаты | [Метрики и графики улучшенной версии](tradeup_results_improved/), [исходные результаты](tradeup_results/) |

## Запуск

Из этой папки выполните команды в терминале с Python.

```powershell
python -m pip install rdflib owlrl numpy pandas matplotlib scikit-learn
python cs2_build_graph.py --no-sample
python run_sparql.py
```



## Эксперимент

По рыночным данным сгенерировано 6 815 учебных сценариев контрактов. Проверка правил даёт целевую метку. Для классификации используются входные скины и их свойства. Группы исходных коллекций и кейсов разделены между train, validation и test. Параметры и пороги выбираются на validation. Итоговый test содержит 1 354 сценария.

| Модель | Accuracy | Macro F1 |
| --- | --- | --- |
| Исходный ComplEx | 50,81% | 0,4831 |
| Частый класс | 78,36% | 0,4393 |
| Улучшенный ComplEx и логистическая регрессия | 93,94% | 0,9152 |
| Настроенный One-Hot и логистическая регрессия | 99,78% | 0,9967 |

Оценки относятся к сгенерированным сценариям на известном каталоге. Варианты скинов могут встречаться в разных группах. Для предсказания пропущенных связей MRR составил 0,5186, Hits@10 — 0,6445. ARI кластеризации — 0,1327.
