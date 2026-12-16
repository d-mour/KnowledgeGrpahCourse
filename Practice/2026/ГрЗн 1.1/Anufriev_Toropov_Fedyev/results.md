# Результаты выполнения SPARQL-запросов

Источник данных: `TanksData/tanks.json` (720 танков).
Онтология: `Tank_Blitz_Ontology_filled.ttl` (24318 триплет).
Примерные танки: A = china-Ch44_114_SP2, B = china-Ch52_WZ_122_6_F3.

## Q1: Может ли china-Ch44_114_SP2 пробить уязвимую точку china-Ch52_WZ_122_6_F3?

**Ответ: Да**

## Q2: Урон china-Ch44_114_SP2 по china-Ch52_WZ_122_6_F3 за один выстрел

- damageAP (урон выстрела): **620**
- penetrationAP орудия А: 255.0 мм
- броня уязвимой зоны Б: 180 мм

## Q3: Время уничтожения china-Ch52_WZ_122_6_F3 танком china-Ch44_114_SP2

- hitPoints жертвы: 2700 HP
- damageAP атакующего: 620 урона/выстрел
- reloadTime атакующего: 14.860977948226271 с
- требуется выстрелов: 5
- время до уничтожения: **74.304889741131355 секунд** (shots × reload, первый выстрел через перезарядку)

## Q4: Сможет ли china-Ch44_114_SP2 закрутить china-Ch52_WZ_122_6_F3?

**Ответ: Нет** (hullTraverseSpeed А > hullTraverseSpeed Б + turretTraverseSpeed Б)

## Q5: Танк с самой высокой скоростью поворота башни

- **Объект 907** (`ussr-Object_907`): 50.06399999999999 град/с

## Q6: Сможет ли china-Ch44_114_SP2 догнать отступающего china-Ch52_WZ_122_6_F3?

**Ответ: Да** (topSpeedForward А > topSpeedBackward Б)

## Q7: «Хищники» china-Ch52_WZ_122_6_F3 (могут пробить его уязвимую точку)

- 114 SP2 (`china-Ch44_114_SP2`)
- 121B (`china-Ch25_121_mod_1971B`)
- 60TP Lewandowskiego (`european-Pl15_60TP`)
- AAT60 (`usa-A155_AAT60`)
- AMX 30 B (`france-F72_AMX_30`)
- AMX 50 B (`france-AMX_50B`)
- AMX 50 Foch (155) (`france-AMX_50Fosh_155`)
- AMX M4 mle. 54 (`france-F82_AMX_M4_Mle1949_Ter`)
- BZ-74-1 (`china-Ch56_BZ_74_1`)
- BZ-75 (`china-Ch48_BZ_75`)
- Bat.-Châtillon 25 t (`france-Bat_Chatillon25t`)
- CS-63 (`european-Pl21_CS_63`)
- Carro da Combattimento 45t (`european-It20_Car_Comb_45t`)
- Chieftain Mk. 6 (`uk-GB84_Chieftain_Mk6`)
- Concept 1B (`usa-A128_Concept_1b`)
- Controcarro 3 Minotauro (`european-It21_Controcarro3_Minotauro`)
- Czołg Pancernik Wz.46 (`european-Pl26_Czolg_P_Wz_46`)
- E 100 (`germany-E-100`)
- E 50 Ausf. M (`germany-E50_Ausf_M`)
- Erich Konzept I (`germany-G_Erich_K_I`)
- FV205b Alligator (`uk-GB129_FV205b_Alligator`)
- FV215b (`uk-GB13_FV215b`)
- FV215b (183) (`uk-GB48_FV215b_183`)
- FV217 Badger (`uk-GB92_FV217`)
- FV4005 (`uk-GB83_4005`)
- FV4202 (`uk-GB70_FV4202_105`)
- Grille 15 (`germany-G121_Grille_15_L63`)
- Ho-Ri Type III (`japan-J20_Ho_Ri_type3`)
- Jagdpanzer E 100 (`germany-JagdPz_E100`)
- Jagdpanzer E 100 Gold (`germany-JagdPz_E100_Gold`)
- Kampfpanzer 07 P(E) (`germany-G162_Project_Kpz_07P_E`)
- Kampfpanzer 50 t (`germany-G144_Kpz_50t`)
- Kranvagn (`european-S16_Kranvagn`)
- Leopard 1 (`germany-Leopard1`)
- Lion (`european-It23_Lion`)
- M-VI-Yoh (`usa-M-6-Y`)
- M48 Patton (`usa-M48A1`)
- M60 (`usa-M60`)
- MBT-B (`usa-A150_MBT_B`)
- Maus (`germany-Maus`)
- Orso (`european-It33_Orso`)
- Progetto M40 mod. 65 (`european-It08_Progetto_M40_mod65`)
- Projet Murat (`france-F119_Projet_Murat`)
- STB-1 (`japan-ST_B1`)
- Strv K (`european-S31_Strv_K`)
- StuG Maus (`germany-G181_StuG_Maus`)
- Super Conqueror (`uk-GB91_Super_Conqueror`)
- T110E3 (`usa-T110E3`)
- T110E4 (`usa-T110E4`)
- T110E5 (`usa-T110`)
- T57 Heavy Tank (`usa-T57_58`)
- T95E6 (`usa-A95_T95E6`)
- TVP T 50/51 (`european-Cz04_T50_51`)
- Type 63 (`japan-J36_Type_63_HT`)
- Type 71 (`japan-J25_Type71`)
- VK 120.03 (H) Tiger-Maus (`germany-G167_Tiger_Maus`)
- VK 72.01 (K) (`germany-VK7201`)
- VK 90.01 (P) (`germany-G_VK9001P`)
- Vickers Light 105 (`uk-GB_Vickers_Light_105`)
- Vickers Mk. 3 (`uk-GB114_Vickers_MBT_Mk3`)
- Vz. 55 (`european-Cz17_Vz_55`)
- WZ-111 model 5A (`china-Ch41_WZ_111_5A`)
- WZ-113 (`china-Ch22_113`)
- WZ-113G FT (`china-CH38_WZ113G-FT`)
- WZ-121 (`china-Ch19_121`)
- WZ-132-1 (`china-Ch29_Type_62C_prot`)
- Wz.70 (`european-Pl29_NC_Wz_70T`)
- XM551 Sheridan (`usa-A116_XM551`)
- XM551 Sheridan Ракетный (`usa-A116_XM551_Exp`)
- XM57 (`usa-A165_XM57`)
- XM66F (`usa-A153_XM66F`)
- ИС-4 (`ussr-IS-4`)
- ИС-7 (`ussr-IS-7`)
- ИС-7 Стриж (`ussr-IS-7CL`)
- КС-5642 Обсидиан (`other-Oth71_DS5642_Obsidian`)
- ЛВ-1300 Уран (`other-Oth46_LV1300`)
- МБ-64 Галилей (`other-Oth55_MB64`)
- МБ-85 Бор (`other-Oth68_MB85`)
- МС-11 (`ussr-MS-11`)
- Объект 140 (`ussr-Object_140`)
- Объект 260 (`ussr-R110_Object_260`)
- Объект 263 (`ussr-Object263`)
- Объект 268 (`ussr-Object268`)
- Объект 268 Вариант 4 (`ussr-R149_Object_268_4`)
- Объект 430Б (`ussr-R96_Object430B`)
- Объект 705А (`ussr-R145_Object_705A`)
- Объект 777 Вариант II (`ussr-R119_Object_777`)
- Объект 780 (`ussr-R178_Object_780`)
- Объект 907 (`ussr-Object_907`)
- Протей (`other-Oth001_Protheus`)
- СТ-II (`ussr-R169_ST_II`)
- Т-100 ЛТ (`ussr-R132_T100LT`)
- Т-22 ср. (`ussr-R120_T22SR`)
- Т-62А (`ussr-T62A`)

Всего хищников: 94

## Q8: Топ-10 танков по исходящей степени (canPenetrate + canOutturn)

| Танк | Ключ | Исходящих связей |
|------|------|------------------|
| Wz.70 | `european-Pl29_NC_Wz_70T` | 93 |
| Ho-Ri Type III | `japan-J20_Ho_Ri_type3` | 93 |
| Erich Konzept I | `germany-G_Erich_K_I` | 93 |
| Протей | `other-Oth001_Protheus` | 93 |
| XM551 Sheridan Ракетный | `usa-A116_XM551_Exp` | 93 |
| XM551 Sheridan | `usa-A116_XM551` | 93 |
| WZ-121 | `china-Ch19_121` | 93 |
| Объект 263 | `ussr-Object263` | 93 |
| Projet Murat | `france-F119_Projet_Murat` | 93 |
| Vickers Mk. 3 | `uk-GB114_Vickers_MBT_Mk3` | 93 |

## Q9: «Самый крутой танк» (топ-10 по количеству танков, которым он угрожает — isThreatTo)

| Танк | Ключ | Превосходит танков |
|------|------|--------------------|
| E 100 | `germany-E-100` | 76 |
| 60TP Lewandowskiego | `european-Pl15_60TP` | 71 |
| VK 72.01 (K) | `germany-VK7201` | 70 |
| 114 SP2 | `china-Ch44_114_SP2` | 68 |
| Объект 705А | `ussr-R145_Object_705A` | 67 |
| BZ-74-1 | `china-Ch56_BZ_74_1` | 65 |
| BZ-75 | `china-Ch48_BZ_75` | 64 |
| 116-F3 | `china-Ch52_WZ_122_6_F3` | 63 |
| Maus | `germany-Maus` | 61 |
| Czołg Pancernik Wz.46 | `european-Pl26_Czolg_P_Wz_46` | 60 |

## Q10: Кого стоит бояться china-Ch44_114_SP2 (танки, превосходящие его по характеристикам)

| Угрожающий танк | Пробитие (угроза/мой) | Урон (угроза/мой) | HP (угроза/мой) | Скорость вперёд (угроза/мой) |
|-----------------|-----------------------|-------------------|-----------------|------------------------------|
| 60TP Lewandowskiego (`european-Pl15_60TP`) | 260.0/255.0 мм | 630/620 | 2600/2600 | 35.0/32.0 км/ч |
| E 100 (`germany-E-100`) | 258.0/255.0 мм | 680/620 | 2750/2600 | 32.0/32.0 км/ч |

## Карточка «моего танка»: china-Ch44_114_SP2

- Название: 114 SP2
- Нация: china, уровень: 10
- Прочность: 2600 HP
- Урон (AP): 620, пробитие AP: 255.0 мм, APCR: 325.0 мм
- Перезарядка: 14.860977948226271 с
- Скорость вперёд/назад: 32.0/13.0 км/ч
- Поворот корпуса/башни: 27.118/18.773999999999997 град/с
- Минимальная броня (уязвимая точка): 143 мм
