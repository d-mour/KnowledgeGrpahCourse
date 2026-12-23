# Knowledge Graph: The Witcher 3 (Бестиарий, Уязвимости и Крафт)

**Автор:** Николенко М.В.  
**Группа:** ГрЗн 1.1  
**Дисциплина:** Графы знаний (Университет ИТМО, 2026)  
**Преподаватель:** Муромцев Д.Е.  

Курсовой проект по построению графа знаний боевой механики и алхимических зависимостей в игре **The Witcher 3: Wild Hunt**.

В проекте реализован полный семантический конвейер:  
**Онтологическое моделирование (OWL) → Программное наполнение (rdflib) → Компетентностные вопросы на SPARQL → Векторные представления (KG Embeddings: TransE) с кластеризацией, классификацией и предсказанием связей.**

---

## 1. Исходные данные
Данные извлечены из официальной базы знаний *Witcher 3 Fandom Wiki*:
* **Бестиарий:** 16 репрезентативных чудовищ, охватывающих все 11 биологических классов игры (`Vampire`, `Relict`, `Necrophage`, `Ogroid`, `Draconid`, `Hybrid`, `Specter`, `Elementa`, `Insectoid`, `CursedOne`, `Beast`), с указанием их уровней (`hasLevel`), рангов опасности (`dangerRank`) и локаций обитания (`foundInLocation`).
* **Алхимия и лут:** 150+ рецептов и компонентов, включая травы, трофеи с туш монстров (`MonsterLoot`) и алхимические базы (`AlchemicalBase`).

---

## 2. Онтология (TBox & ABox)
* **Файл схемы (TBox):** `witcher.rdf` (RDF/XML из Protégé 5.5).
* **Заполненный граф знаний:** `witcher_knowledge_graph.ttl` (Turtle, 329 триплетов).
* **Скрипт сборки:** `build_graph_and_query.py`.

### Особенности онтологии:
* Соблюден **принцип строгой однородности** классификации: 11 классов монстров являются прямыми подклассами `Monster`.
* Объектные свойства имеют строгую типизацию `Domain` и `Range` (`hasVulnerability`, `craftedByRecipe`, `requiresIngredient`, `droppedBy`, `foundInLocation`).
* Реализовано **рекурсивное свойство `upgradesRecipe`** (Domain: `Recipe`, Range: `Recipe`), моделирующее ориентированный ациклический граф улучшений крафта (*Standard → Enhanced → Superior*).
* Внедрены логические аксиомы квантора существования:
  * `Recipe subClassOf (requiresIngredient some Ingredient)`
  * `Oil subClassOf (craftedByRecipe some Recipe)`
* Онтология верифицирована ризонером **HermiT** (логических противоречий нет).

---

## 3. Компетентностные вопросы (CQ) и результаты SPARQL

### Блок 1: Боевые уязвимости
* **CQ1. Какие алхимические средства (масла и бомбы) эффективны против Катакана?**  
  *Ответ:* `Масло против вампиров` (Oil), `Лунная пыль` (Bomb). Реализовано через семантическую фильтрацию `a/rdfs:subClassOf* witcher:AlchemicalProduct` без использования костыльного `FILTER`.
* **CQ2. Какие монстры класса Relict уязвимы к знаку Igni?**  
  *Ответ:* `Леший` (22 уровень).

### Блок 2: Рецепты и многоуровневый крафт
* **CQ3. Из каких ингредиентов состоит рецепт Отличного масла против трупоедов?**  
  *Ответ:* `Корень мандрагоры` (трава), `Глаз накера` (трофей чудовища).
* **CQ6. Какие рецепты улучшают другие рецепты (проверка цепочки рекурсии)?**  
  *Ответ:*  
  * `Recipe_Necrophage_Oil_Enhanced → Recipe_Necrophage_Oil_Standard`  
  * `Recipe_Necrophage_Oil_Superior → Recipe_Necrophage_Oil_Enhanced`  
  * `Recipe_Vampire_Oil_Enhanced → Recipe_Vampire_Oil_Standard`
* **CQ7. Какие рецепты являются базовыми (начального уровня Standard)?**  
  *Ответ:* `Recipe_Necrophage_Oil_Standard`, `Recipe_Vampire_Oil_Standard`, `Recipe_Grapeshot_Standard`.

### Блок 3: Логистика и источники фарма
* **CQ4. С каких монстров выбивается Кровь гуля и в каких локациях они обитают?**  
  *Ответ:* с `Гуля` в локации *White Orchard* и с `Альгуля` в локации *Velen*.
* **CQ5. В каких игровых локациях произрастают необходимые травы?**  
  *Ответ:* `Аренария` (White Orchard, Velen), `Корень мандрагоры` (Velen), `Волчий корень` (Skellige), `Одуванчик` (White Orchard).

### Блок 4: Экспертная задача (Сквозной маршрут)
* **CQ8. Каков сквозной маршрут подготовки: какие первичные ресурсы собрать для победы над Королевским грифоном?**  
  *Ответ:* Грифон уязвим к бомбе `Картечь` → рецепт `Recipe_Grapeshot_Standard` → базовые ингредиенты: `Одуванчик` (трава) и `Алхимический порошок` (база).

---

## 4. Эмбеддинги графа знаний (KG Embeddings)
* **Ноутбук проекта:** `kg_witcher_embeddings.ipynb` (Google Colab / Jupyter).
* **Модель:** **TransE** (библиотека `PyKEEN`, размерность векторов $d=50$, 100 эпох, CPU).
* **Разбиение датасета:** 80% Train (263 триплета), 20% Test (66 триплетов).

### Результаты прикладных задач:

| Задача | Метод / Модель | Метрики и результат |
| :--- | :--- | :--- |
| **Оценка качества эмбеддингов** | TransE Evaluation | **MR = 66.98**, **MRR = 0.0617**, **Hits@10 = 0.1288** |
| **Кластеризация** | K-Means ($k=3$) + PCA 2D | **Adjusted Rand Score = 1.0000**. Модель без учителя разделила боссов (`Ice_Giant`, `Katakan`, `Leshen`), ранних мобов (`Wolf`, `Drowner`, `Ghoul`) и специфических тварей (`Werewolf`, `Noonwraith`). |
| **Классификация** | Random Forest vs Dummy | **Accuracy = 90.5%** против **60.0%** у Dummy Baseline (+30.5% прирост). Задача: определение класса сущности (существо vs предмет). |
| **Предсказание связей (Link Prediction)** | Tail Prediction $(\mathbf{h} + \mathbf{r} \approx \mathbf{t})$ | Для триплета `(Katakan, hasVulnerability, ?)` модель отранжировала пространство, подняв в топ боевые бомбы (`Northern_Wind`, `Samum`). |

### Графические результаты:
* `clustering_monsters.png` — проекция кластеров монстров на 2D-плоскость через PCA.
* `link_prediction_top.png` — ранжирование скоров кандидатов в задаче предсказания уязвимости.

---

## 5. Быстрый старт

### Требования
Python 3.10+, библиотеки: `rdflib`, `pandas`, `pykeen`, `scikit-learn`, `matplotlib`, `seaborn`.

```bash
# 1. Установка зависимостей
pip install rdflib pandas pykeen scikit-learn matplotlib seaborn

# 2. Сборка графа и запуск SPARQL-запросов (CQ1-CQ8)
python build_graph_and_query.py

# 3. Запуск ноутбука с эмбеддингами
jupyter notebook kg_witcher_embeddings.ipynb
```

## 6. Состав репозитория

| Файл | Описание |
| :--- | :--- |
| `witcher.rdf` | Онтология предметной области (TBox) в формате RDF/XML (Protégé) |
| `witcher_knowledge_graph.ttl` | Заполненный граф знаний (ABox + TBox, 329 триплетов) |
| `build_graph_and_query.py` | Скрипт наполнения графа на rdflib и выполнения SPARQL-запросов |
| `kg_witcher_embeddings.ipynb` | Ноутбук с обучением модели TransE, кластеризацией и Link Prediction |
| `clustering_monsters.png` | График семантической кластеризации монстров |
| `link_prediction_top.png` | График ранжирования уязвимостей в Link Prediction |
| `Презентация.pdf` | Презентация защиты концепта и онтологии проекта |
