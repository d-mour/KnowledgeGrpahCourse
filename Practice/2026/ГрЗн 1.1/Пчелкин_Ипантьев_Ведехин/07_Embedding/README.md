# 07. KG Embeddings

В [embedding.ipynb](embedding.ipynb) приведены код исследования и результаты контрольного прогона. ComplEx обучается через AmpliGraph и TensorFlow на CPU. Мы сравниваем группы K-means с известными видами, классифицируем персонажей и восстанавливаем связи `hasSpecies`.

## Запуск

Используйте Python 3.12. Из корня папки команды установите зависимости.

```bash
python -m pip install -r 07_Embedding/requirements.txt
```

Положите локальный `startrek.ttl` в корень папки команды, откройте ноутбук и выберите ядро с установленными пакетами. Ноутбук ищет Turtle в рабочей папке ядра или на один уровень выше. При другом расположении укажите путь в `args.ttl`.

[practicum.py](../../local-data/practicum.py) запускает консольную реализацию эксперимента. Её функции находятся в [embedding.py](../../local-data/embedding.py) и [species_experiment.py](../../local-data/species_experiment.py). Для отдельного прогона из корня команды используйте `python 07_Embedding/practicum.py --ttl startrek.ttl`. Результаты команды сохраняются в `07_Embedding/artifacts/practicum/`. Контрольные числа ниже и в `results/` относятся к запуску ноутбука.

## Контрольный прогон

| Задача | Результат |
|---|---|
| Кластеризация по векторам | ARI 0,080 и NMI 0,279. Кластеры слабо совпали с видами |
| Классификация вида | ComplEx и one-hot дали по 85 из 87 правильных ответов (97,7%). Частый класс дал 86,2% |
| Восстановление связи с видом | Правильный вид занял первое место у 48 из 87 персонажей и вошёл в тройку у 57 из 87 |

- [Сводка](artifacts/summary.txt) и [метрики JSON](artifacts/report.json)
- [Кластеры на PCA](artifacts/species-pca.png), [матрица ошибок](artifacts/species-confusion.png) и [сравнение классификаторов](artifacts/species-metrics.png)
- [Разбиение персонажей](artifacts/characters.csv), [ответы классификаторов](artifacts/species-predictions.csv) и [ранги видов-кандидатов](artifacts/link-ranking.csv)
- [Векторы ComplEx](artifacts/embeddings.npz)

Репозиторная папка содержит контрольные результаты. Новые выгрузки ноутбука сохраняются в `artifacts/practicum/` относительно рабочей папки ядра.
