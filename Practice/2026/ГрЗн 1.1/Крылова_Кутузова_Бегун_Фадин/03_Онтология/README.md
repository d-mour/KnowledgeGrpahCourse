# 03. Онтология

Описана версия рабочего RDF-графа с 9 207 триплетами. Схема для открытия в Protégé — [ontology.ttl](ontology.ttl).

## Формирование рабочего графа

До расширений полный граф содержал 6 895 триплетов. Текущий воспроизводимый
промежуточный файл `combined_readable_protege_2026_development.ttl` содержит
8 580 триплетов KYM-данных; поверх него создаётся отдельный производный файл
`combined_readable_protege_2026_enriched.ttl` с онтологическим обогащением.

В расширенном графе 9 207 триплетов. Расширение выполняется повторяемым
скриптом [`enrich_rdf_graph_instances.py`](../05_RDFLib/enrich_rdf_graph_instances.py).

При расширении выполнены три изменения.

1. Логически следующие из исходной онтологии факты: родительские типы по
   `rdfs:subClassOf` и обратное свойство `authorCreatedVideo` для уже
   существующих связей `videoCreatedBy`.
2. Экземпляры и связи, подтверждённые указанными в самих ресурсах источниками.
   В частности, добавлены The Big 5 как сообщество, One Piece fandom, Hype House
   как TikTok-хаус, Bicep Heart Trend и Turn It Off TikTok Challenge, а также
   уточнены типы некоторых уже собранных трендов и видео.
3. Исправлена одна техническая ошибка исходного Turtle: объектная связь
   `hashtagAssociatedWithTrend` у `#sigmaboy` была записана строкой с IRI, а не
   IRI-ресурсом. Теперь это корректная RDF-ссылка на `trend_sigma_sigma_boy`.

## Наполнение классов

Проверялись только именованные предметные классы. Анонимные blank node-классы
в Turtle не являются «пустыми сущностями»: это OWL-ограничения, их заполнять
экземплярами не нужно.

| Класс | Число экземпляров |
|---|---:|
| Trend | 71 |
| Meme | 53 |
| Video | 278 |
| Author | 232 |
| Hashtag | 297 |
| Sound | 29 |
| MetricObservation | 186 |
| ChallengeTrend | 15 |
| ActingChallengeTrend | 3 |
| DanceChallengeTrend | 4 |
| FitnessChallengeTrend | 2 |
| GestureChallengeTrend | 2 |
| LipSyncChallengeTrend | 4 |
| TransformationChallengeTrend | 2 |
| TrendParticipationVideo | 62 |
| TrendCommentaryVideo | 3 |
| Community | 4 |
| Fandom | 2 |
| TikTokHouse | 2 |

Таким образом, после расширения у всех 19 именованных классов есть хотя бы
один экземпляр.

## Проверка свойств

У всех 23 объектных свойств заданы `rdfs:domain` и `rdfs:range`; у всех классов
есть метка. После исправления ни одно объектное свойство не имеет строкового
значения вместо ресурса, а проверка доменов и диапазонов не обнаружила
нарушений. Из объектных свойств без экземпляров сознательно оставлены только:

- `authorMemberOfHouse` — данных о текущем членстве авторов в TikTok-хаусах
  нет. Для Чарли Д'Амелио добавлена только историческая, а не текущая связь
  `authorPreviouslyMemberOfHouse` с Hype House.
- `hashtagRelatedToHashtag` — нельзя выводить связь двух хэштегов лишь из их
  совместного появления у тренда. Для этого нужен отдельный критерий или
  источник.

Нулевые datatype-свойства `views`, `likes`, `commentsCount`, `shares` и часть
служебных полей не означают пустые классы. Показатели популярности в этой
модели хранятся нормализованно в `MetricObservation`: имя метрики, значение,
дата/контекст и ссылка на источник. Дублировать те же значения на видео не
стоит, иначе появятся две конкурирующие модели метрик.

## Источники добавленных фактов

- [Know Your Meme: The Big 5](https://knowyourmeme.com/memes/the-big-5-tiktok):
  состав группы, совместное видео, lip dub и звук.
- [Know Your Meme: Buss It Challenge](https://knowyourmeme.com/memes/buss-it-challenge):
  трансформационный характер челленджа и исходное видео.
- [Know Your Meme: Bicep Heart Trend](https://knowyourmeme.com/memes/bicep-heart-trend):
  фитнес-/жестовый тренд, три TikTok-видео и исторические значения просмотров.
- [Know Your Meme: Turn It Off TikTok Challenge](https://knowyourmeme.com/memes/turn-it-off-tiktok-challenge):
  актёрский челлендж, первое известное видео формата и число просмотров.
- [Know Your Meme: Yohohoho / Binkusuno Sake](https://knowyourmeme.com/memes/yohohoho-binkusuno-sake-by-ado):
  отнесение записи к серии One Piece.
- [The Atlantic: Charli D'Amelio and Hype House](https://www.theatlantic.com/magazine/archive/2020/12/charli-damelio-tiktok-teens/616929/):
  историческая связь Charli D'Amelio с Hype House.
- [Know Your Meme: Remember November 2026 Is Coming](https://knowyourmeme.com/memes/remember-november-2026-is-coming),
  [I'm Feeling Tremendous](https://knowyourmeme.com/memes/im-feeling-tremendous),
  [Babydoll Dance Trend](https://knowyourmeme.com/memes/babydoll-dance-trend),
  [Celebrity Lookalike Trend](https://knowyourmeme.com/memes/celebrity-lookalike-trend-star-by-face) и
  [Lunch In My City Trend](https://knowyourmeme.com/memes/lunch-in-my-city-trend):
  дополнительный пакет из пяти записей, их TikTok-примеров и исторических метрик.
- [Bicep Trend](https://knowyourmeme.com/memes/bicep-trend),
  [Universal Language / United By 67](https://knowyourmeme.com/memes/universal-language-united-by-67),
  [Everybody Hit the Sea Lion](https://knowyourmeme.com/memes/everybody-hit-the-sea-lion),
  [BFF4L](https://knowyourmeme.com/memes/bff4l-by-holottacheese-put-his-body-in-that-attic),
  [Cause We're Playing Bendy](https://knowyourmeme.com/memes/cause-were-playing-bendy) и
  [More Like a Quesadilla Guy](https://knowyourmeme.com/memes/more-like-a-quesadilla-guy):
  второй пакет для реального наполнения редких подтипов челленджей.
- [KYM: Bicep Trend](https://knowyourmeme.com/memes/bicep-trend): GymTok связан
  с Bicep Trend на уровне сообщества и тренда; связи «автор — участник GymTok»
  не добавлялись, так как источник их не подтверждает.
- [KYM: Cause We're Playing Bendy](https://knowyourmeme.com/memes/cause-were-playing-bendy):
  Bendy and the Ink Machine fandom связан с трендом, но не с авторами роликов.
- [The Atlantic: TikTok creator houses](https://www.theatlantic.com/magazine/archive/2020/12/charli-damelio-tiktok-teens/616929/):
  добавлен Sway House и только историческая связь Bryce Hall с ним.

Для каждого добавленного ресурса записаны `sourceUrl`, `provenanceMethod` и
`checkedAt`; для новых метрик также записано, что значение является нижней
границей (`isLowerBound = true`), когда источник пишет «over … views».

## Границы данных

Зафиксированные просмотры и реакции относятся к моменту, описанному в источнике. Данные не позволяют восстановить непрерывную динамику популярности без новых измерений. Примеры ответов и параметры проверки приведены в [отчёте по SPARQL](../06_SPARQL/README.md).
