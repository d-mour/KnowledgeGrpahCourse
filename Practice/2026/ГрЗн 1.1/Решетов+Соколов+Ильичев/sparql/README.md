# SPARQL-запросы к графу CS2

Запросы рассчитаны на полный CS2-граф `cs2_knowledge_graph.ttl` и онтологию `cs2_ontology.ttl`. Импортируйте граф в GraphDB, затем откройте файл нужного запроса в SPARQL-редакторе.

| Файл | Вопрос |
| --- | --- |
| [01_case_without_collection.rq](01_case_without_collection.rq) | Скины из кейсов, не входящие в коллекции |
| [02_collections_without_covert.rq](02_collections_without_covert.rq) | Коллекции без скинов Covert |
| [03_covert_above_average.rq](03_covert_above_average.rq) | Предметы Covert дороже средней цены Covert |
| [04_rarity_price_anomalies.rq](04_rarity_price_anomalies.rq) | Более редкий скин дешевле менее редкого при одинаковых оружии, износе и качестве |
| [05_collection_and_souvenir_drop.rq](05_collection_and_souvenir_drop.rq) | Скины одновременно из коллекции и сувенирного набора |
| [06_collections_case_and_souvenir.rq](06_collections_case_and_souvenir.rq) | Коллекции со скинами, выпадающими и из кейсов, и из сувенирных наборов |
| [07_collections_five_weapon_classes.rq](07_collections_five_weapon_classes.rq) | Коллекции с пятью и более классами оружия |
| [08_reasoner_contains_skin.rq](08_reasoner_contains_skin.rq) | Обратная связь `containsSkin`, выведенная reasoner-ом |
| [09_wear_stattrak_vs_normal_over_100.rq](09_wear_stattrak_vs_normal_over_100.rq) | Износ, у которого больше скинов дороже $100 в StatTrak, чем в Normal |

Запрос № 8 в GraphDB требует включённого OWL reasoner (например, OWL RL). В исходном графе записана связь `Skin cs2:inCollection Collection`; обратная `Collection cs2:containsSkin Skin` задана в онтологии как `owl:inverseOf`. Python-скрипт материализует эту обратную связь перед запросом № 8.

Запрос № 4 сравнивает предметы одного качества (`Normal`, `StatTrak` или `Souvenir`), чтобы не смешивать разные рыночные версии. Он проверяет наличие аномалии через `ASK`, а пары редкостей задаёт через `VALUES`, затем подтверждает их порядок по `cs2:moreRareThan`. В запросе № 9 «обычная версия» означает качество `Normal`; сувенирные версии в это сравнение не входят. Средняя цена в запросе № 3 считается по всем рыночным предметам Covert, то есть отдельные износы и качества участвуют как отдельные предметы.

Запрос № 4 возвращает `ASK`-ответ «Да» или «Нет», потому что исходная формулировка спрашивает о наличии аномалии. Он завершает поиск при первом совпадении.

## Запуск из Python

Из корня проекта запустите все запросы командой `python run_sparql.py`. У запросов есть номер, тема и описание; поддерживаются выбор по номеру и список запросов.

```powershell
python run_sparql.py          # все запросы
python run_sparql.py 7        # запрос № 7
python run_sparql.py 1 3 7    # запросы № 1, 3 и 7
python run_sparql.py --list   # список запросов
python run_sparql.py 1 --all-results  # все результаты, по одному на строку
```

Скрипт загружает полный `cs2_knowledge_graph.ttl`, скрывает URI, когда рядом есть название, и печатает каждую строку результата отдельно. По умолчанию выводятся первые 25 строк и их общее число; `--all-results` показывает все строки. Полное OWL 2 RL/RDFS-замыкание доступно с флагом `--full-reasoning`; оно может занять заметное время.
