# Прогрессия и крафт в Valheim
  
## Описание проекта
Граф знаний для видеоигры **Valheim**. Цель - создание графа знаний, который поможет связать различные области, механики и содержимое игры и объяснить эти связи

## Что реализовано

### 1. Онтология
- **Классы:** `Item`, `Weapon`, `Armor`, `Material` (`RawMaterial`, `RefinedMaterial`), `Boss`, `Biome`, `CraftingStation`, `KeyItem`.
- **Свойства:** `requiresMaterial`, `isSmeltedFrom`, `isCraftedFrom`, `craftedAt`, `foundInBiome`, `requiresKeyItem`, `dropsItem` и обратные.
- **Логические правила (Equivalent To):**
  - `ProgressLockedItem` — предметы, требующие ресурс, который добывается с помощью ключа от босса.
  - `EndgameItem` — предметы, требующие ресурсов из биома Равнин и не требуют предварительного убийства босса.
  - `StationLockedItem` — предметы, крафтящиеся на станции, требующей ключевой предмет от босса.

### 2. RDFLib + SPARQL
- Загрузка онтологии в Python через `rdflib`.
- Выполнение 8 компетентностных вопросов и двух дополнительных с помощью SPARQL

### 3. KG-эмбеддинги (PyKEEN)
- Извлечение троек из онтологии, фильтрация.
- Разбиение на train/val/test (80/20/20).
- Обучение модели с помощью метода **TransE** 
- Оценка: MR, MRR, Hits@N.

### 4. Кластеризация и классификация
- **Кластеризация:** KMeans на эмбеддингах Weapon, визуализация через PCA, оценка ARI.
- **Классификация:** XGBoost на эмбеддингах Weapon, сравнение с majority и one-hot baseline.
![](Кластеризация.png)
### 5. Link Prediction
- Предсказание связи `requiresMaterial` для оружия.
- Метрики: MR, MRR, Hits@1/3/10.

## 📊 Результаты

| Задача | Метрика | Значение |
|---|---|---|
| Оценка эмбеддингов (TransE) | MRR | 0.038 |
| Кластеризация (Weapon) | ARI | 0.088 |
| Классификация (Weapon) | Accuracy (XGBoost) | 0.333 |
| Классификация (baseline majority) | Accuracy | 0.111 |
| Link Prediction (`requiresMaterial`) | Hits@10 | 0.906 |
| Link Prediction (`requiresMaterial`) | MRR | 0.278 |
