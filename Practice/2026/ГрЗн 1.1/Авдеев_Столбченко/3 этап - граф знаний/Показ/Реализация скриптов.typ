#set document(title: "Реализация скриптов download.py и build_graph.py", author: ("Столбченко И. В.", "Авдеев В. А."))
#set page(paper: "a4", margin: (x: 2cm, y: 2cm), numbering: "1")
#set text(font: ("Libertinus Serif", "Times New Roman"), size: 11pt, lang: "ru")
#set par(justify: true, leading: 0.6em)
#set heading(numbering: "1.1.")
#show heading.where(level: 1): it => { v(0.6em); it; v(0.2em) }
#show raw: set text(font: ("DejaVu Sans Mono", "Consolas"), size: 0.84em)
#show raw.where(block: true): it => block(fill: luma(244), inset: 8pt, radius: 3pt, width: 100%, it)
#set table(stroke: 0.5pt + luma(170), inset: 5pt)
#show table.cell.where(y: 0): set text(weight: "bold")
#show table: set par(justify: false)

#align(center)[
  #text(size: 17pt, weight: "bold")[Реализация скриптов\ `download.py` и `build_graph.py`]
  #v(0.4em)
  Столбченко Илья Викторович (467604, P3316) · Авдеев Владислав Александрович (464917, P3314)
  #v(0.2em)
  Проект «Граф знаний футбольного трансферного рынка», 3 этап
]

#v(0.8em)
#outline(title: "Содержание", depth: 2)

= Общая схема

Сбор графа разбит на шаги, каждый шаг — отдельный скрипт в папке `scripts`:

```
download.py ──▶ check_data.py ──▶ build_graph.py ──▶ run_queries.py
 скачать          найти проблемы     собрать граф       SPARQL-запросы
 данные           в данных           в rdflib           к 7 вопросам
```

В этом документе разобраны два главных:

- `download.py` (43 строки) — *выгружает* исходные таблицы;
- `build_graph.py` (339 строк) — *превращает* таблицы в граф знаний по нашей онтологии.

Оба используют общий модуль `common.py`: в нём пути к папкам (`TM_DIR`, `KAGGLE_DIR`, `GRAPH_FILE`),
функции чтения таблиц `read_tm()` и `read_kaggle()` (возвращают строки CSV как словари, пустые значения — `None`),
функция `season_start("23/24") → 2023` и константы: коды лиг топ-5 и ID псевдоклубов.

= `download.py` — выгрузка данных

== Константы (строки 16–18)

```python
BASE_URL = "https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data"
TM_TABLES = ["transfers", "players", "clubs", "competitions", "countries"]
KAGGLE_FILES = ["transfers.csv", "club_league.csv", "leagues.csv"]
```

- `BASE_URL` — адрес хранилища, где автор transfermarkt-datasets выкладывает готовые таблицы (ссылка взята из README проекта на GitHub);
- `TM_TABLES` — пять таблиц, которые нам нужны (всего в датасете их 12);
- `KAGGLE_FILES` — три файла Kaggle, которые мы скачиваем вручную.

== Скачивание таблиц (строки 22–33)

```python
TM_DIR.mkdir(parents=True, exist_ok=True)
for table in TM_TABLES:
    path = TM_DIR / f"{table}.csv.gz"
    if path.exists():
        print(f"{path.name}: уже скачан")
        continue
    print(f"{path.name}: скачиваю...")
    # Без своего User-Agent сервер отвечает 403 Forbidden на стандартный «Python-urllib»
    request = urllib.request.Request(f"{BASE_URL}/{table}.csv.gz", headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=120) as response:
        path.write_bytes(response.read())
    print(f"{path.name}: {path.stat().st_size // 1024} КБ")
```

Что здесь происходит:

+ создаём папку `data/transfermarkt`, если её нет;
+ для каждой таблицы проверяем, не скачана ли она раньше — повторный запуск ничего не перекачивает;
+ создаём запрос `Request` с заголовком `User-Agent`. Без него сервер Cloudflare отвечает `403 Forbidden`:
  стандартный заголовок `Python-urllib` он не пропускает. Это была первая проблема при сборе;
+ скачиваем файл стандартной библиотекой `urllib` (никаких сторонних пакетов не нужно) и сохраняем как есть,
  в сжатом виде `.csv.gz`: `common.py` читает такие файлы напрямую через модуль `gzip`.

== Проверка файлов Kaggle (строки 35–39)

```python
missing = [name for name in KAGGLE_FILES if not (KAGGLE_DIR / name).exists()]
if missing:
    print(f"Нет файлов Kaggle: {', '.join(missing)} — скачайте их вручную в {KAGGLE_DIR}")
else:
    print("Файлы Kaggle на месте")
```

Kaggle скачиваем вручную через сайт (для скачивания скриптом нужен личный ключ Kaggle API).
Скрипт только проверяет, что файлы лежат в `data/kaggle`, и подсказывает, каких не хватает.

== Что выводит скрипт

```
transfers.csv.gz: скачиваю...
transfers.csv.gz: 5673 КБ
players.csv.gz: скачиваю...
players.csv.gz: 4287 КБ
clubs.csv.gz: скачиваю...
clubs.csv.gz: 50 КБ
competitions.csv.gz: скачиваю...
competitions.csv.gz: 2 КБ
countries.csv.gz: скачиваю...
countries.csv.gz: 2 КБ
Файлы Kaggle на месте
```

= `build_graph.py` — сборка графа

Скрипт состоит из пяти частей:

#table(
  columns: (13%, 37%, 50%),
  [Строки], [Часть], [Что делает],
  [16–57], [импорты и вспомогательные функции], [пространства имён, распознавание резервных команд, имена объектов, работа с суммой],
  [62–105], [загрузка данных], [лиги клубов по сезонам, отбор переходов, сопоставление с Kaggle],
  [110–144], [`transfer_types`], [определение типа каждого перехода],
  [149–284], [класс `GraphBuilder`], [добавление в граф стран, лиг, сезонов, клубов, игроков и переходов],
  [287–335], [`main`], [запускает всё по порядку и сохраняет граф],
)

== Импорты и пространства имён (строки 16–28)

```python
from rdflib import Graph, Literal, Namespace
from rdflib.namespace import RDF, RDFS, XSD

TKG = Namespace("http://example.org/transfer-kg/ontology#")
DATA = Namespace("http://example.org/transfer-kg/data#")

FIRST_SEASON, LAST_SEASON = 2015, 2025
```

Из rdflib нужно немного:

- `Graph` — сам граф, в который добавляются триплеты;
- `Literal` — значение (строка, число, дата) с типом данных;
- `Namespace` — пространство имён: `TKG.Переход` превращается в URI `http://example.org/transfer-kg/ontology#Переход`;
- `RDF`, `RDFS`, `XSD` — стандартные словари: `RDF.type`, `RDFS.label`, `XSD.decimal`.

`TKG` — классы и свойства онтологии, `DATA` — объекты (игроки, клубы, переходы).
`FIRST_SEASON` и `LAST_SEASON` задают окно сезонов, о котором договорились на 1 этапе.

== Вспомогательные функции (строки 30–57)

```python
RESERVE_TEAM = re.compile(r"\bU-?\d{2}\b|\bB$|\bII$|\bYouth\b|...", re.IGNORECASE)

def name_for_uri(*parts):
    """'Chelsea FC', 631 -> 'Chelsea_FC_631' (читаемое имя индивида)."""
    return "_".join(re.sub(r"\W+", "_", str(p)).strip("_") for p in parts if p)

def is_paid(fee):
    return fee is not None and float(fee) > 0

def move_fee(move, kaggle_row):
    if not is_paid(move["transfer_fee"]) and kaggle_row and is_paid(kaggle_row["transfer_fee"]):
        return kaggle_row["transfer_fee"]
    return move["transfer_fee"]

def type_by_fee(fee):
    if fee is None:
        return TKG.ПереходБезСуммы
    return TKG.ПлатныйПереход if is_paid(fee) else TKG.БесплатныйПереход
```

- `RESERVE_TEAM` — регулярное выражение: по названию узнаём молодёжные и вторые команды (Benfica B, Ajax U21, Genk Youth);
- `name_for_uri` — делает читаемое имя объекта: заменяет пробелы и знаки на `_` и добавляет ID.
  ID нужен для уникальности: у разных объектов бывают одинаковые названия;
- `is_paid` — была ли сумма больше нуля;
- `move_fee` — сумма перехода: из основного датасета, а если там 0 или пусто — из Kaggle (там есть плата за аренду);
- `type_by_fee` — тип перехода по сумме: больше 0 — платный, 0 — бесплатный, пусто — без суммы.

== Загрузка данных (строки 62–105)

=== Лига клуба по сезонам — `load_club_leagues`

```python
def load_club_leagues(clubs):
    club_leagues = defaultdict(list)
    for row in read_kaggle("club_league"):
        club_leagues[(row["club_id"], int(row["season"]))].append(row["league_id"])
    for club in clubs.values():
        if club["last_season"] and int(club["last_season"]) > 2024:
            club_leagues[(club["club_id"], int(club["last_season"]))].append(club["domestic_competition_id"])
    return club_leagues
```

Строим словарь «(клуб, год начала сезона) → список лиг». Основа — таблица Kaggle `club_league`
(есть до сезона 2024/25). Для последнего сезона 2025/26 берём лигу из таблицы `clubs` основного датасета.
Список, а не одна лига, потому что у клуба в сезоне бывает несколько турниров.

=== Отбор переходов — `select_transfers`

```python
def select_transfers(transfers, club_leagues):
    def in_top5(club_id, season):
        return any(code in TOP5_LEAGUES for code in club_leagues.get((club_id, season), []))

    window = [t for t in transfers if FIRST_SEASON <= season_start(t["transfer_season"]) <= LAST_SEASON]
    players = {t["player_id"] for t in window
               if in_top5(t["to_club_id"], season_start(t["transfer_season"]))
               or in_top5(t["from_club_id"], season_start(t["transfer_season"]))}
    return [t for t in window if t["player_id"] in players]
```

+ `window` — переходы сезонов 2015–2025;
+ `players` — игроки, у которых хотя бы один переход в этом окне был в клуб топ-5 или из него.
  Важно: проверяется лига клуба *в сезоне перехода* (`in_top5`), а не текущая;
+ возвращаем *все* переходы окна этих игроков — чтобы видеть всю их карьеру, включая клубы вне топ-5.

Из 175 165 переходов остаётся 42 183.

=== Сопоставление с Kaggle — `load_kaggle_transfers`

```python
keys_count = Counter(transfer_key(t["player_id"], season_start(t["transfer_season"]),
                                  t["from_club_id"], t["to_club_id"]) for t in selected)
kaggle = {}
for row in read_kaggle("transfers"):
    if row["player_id"] not in players:
        continue
    # в Kaggle у «Retired» ID -5, а в transfermarkt-datasets — 123
    left = "123" if row["left_club_id"] == "-5" else row["left_club_id"]
    joined = "123" if row["joined_club_id"] == "-5" else row["joined_club_id"]
    key = transfer_key(row["player_id"], int(row["year"]), left, joined)
    # если у игрока два перехода X→Y в одном сезоне, нельзя понять, к какому относится строка
    if keys_count.get(key) == 1:
        kaggle[key] = row
```

В Kaggle нет даты перехода, только год, поэтому переходы двух датасетов связываем по ключу
«игрок + сезон + откуда + куда». Три детали:

- читаем 3,47 млн строк Kaggle, но оставляем только строки наших игроков;
- заменяем ID псевдоклуба «Retired» (в Kaggle −5, у нас 123), иначе такие ключи не совпадут;
- если в нашей выборке такой ключ встречается дважды (продажа и возврат из аренды в одном сезоне),
  строку Kaggle не используем — нельзя понять, к какому из двух переходов она относится.

== Определение типа перехода — `transfer_types` (строки 110–144)

Функция получает переходы одного игрока по порядку и совпавшие строки Kaggle и проходит по ним три раза.

*Проход 1 — тип из Kaggle:*

```python
for i, row in enumerate(kaggle_rows):
    kaggle_type = row["transfer_type"] if row else None
    if kaggle_type == "Loan":
        types[i] = TKG.Аренда
    elif kaggle_type == "End of loan":
        types[i] = TKG.ВозвратИзАренды
    elif kaggle_type == "Not loan":
        types[i] = type_by_fee(move_fee(moves[i], row))
    if types[i]:
        source[i] = "Kaggle"
```

*Проход 2 — правило «бумеранг»:* если игрок ушёл X → Y, а следующим переходом вернулся Y → X, и оба раза
без денег, то это аренда и возврат из аренды.

```python
for i in range(len(moves) - 1):
    a, b = moves[i], moves[i + 1]
    boomerang = a["to_club_id"] == b["from_club_id"] and b["to_club_id"] == a["from_club_id"]
    a_ok = types[i] in (None, TKG.Аренда) and (types[i] or not is_paid(a["transfer_fee"]))
    b_ok = types[i + 1] in (None, TKG.ВозвратИзАренды) and (types[i + 1] or not is_paid(b["transfer_fee"]))
    if boomerang and a_ok and b_ok and not (types[i] and types[i + 1]):
        for j, cls in ((i, TKG.Аренда), (i + 1, TKG.ВозвратИзАренды)):
            if types[j] is None:
                types[j], source[j] = cls, "правило «бумеранг»"
```

`a_ok` и `b_ok` разрешают правилу заполнить пару, если половина пары ещё не размечена или уже размечена
Kaggle «как надо» (например, Kaggle знает аренду, но не знает возврат). Платный переход
«бумерангом» не считается: это продажа, а не аренда.

*Проход 3 — по сумме:* всё, что осталось без типа, делим по сумме функцией `type_by_fee`.

Функция возвращает два списка: тип каждого перехода и откуда этот тип взят (`"Kaggle"`,
`"правило «бумеранг»"`, `"правило по сумме"`). Второй список записывается в граф в свойство `источникТипа`.

*Пример — Лукаку (так в итоговом графе):*

#table(
  columns: (48%, 26%, 26%),
  [Переход], [Тип], [Источник типа],
  [Inter → Chelsea, 2021, €113 млн], [платный], [Kaggle],
  [Chelsea → Inter, 2022, €7,86 млн за аренду], [аренда], [Kaggle],
  [Inter → Chelsea, 2023], [возврат из аренды], [правило «бумеранг»],
  [Chelsea → Roma, 2023, €5,8 млн за аренду], [аренда], [Kaggle],
  [Roma → Chelsea, 2024], [возврат из аренды], [правило «бумеранг»],
  [Chelsea → Napoli, 2024, €30,7 млн], [платный], [правило по сумме],
)

Kaggle знает аренды, но не знает возвраты — их достраивает «бумеранг». Переход в Napoli (август 2024)
в Kaggle не попал, его тип определён по сумме.

== Класс `GraphBuilder` (строки 149–284)

Класс хранит граф и словари уже созданных объектов, чтобы каждая страна, лига, сезон и клуб
попали в граф один раз.

```python
class GraphBuilder:
    def __init__(self, competitions, kaggle_leagues, club_leagues):
        self.g = Graph()
        self.g.bind("tkg", TKG)
        self.g.bind("data", DATA)
        ...
        self.clubs, self.leagues, self.countries, self.seasons = {}, {}, {}, {}

    def add(self, s, p, o):
        if o is not None:
            self.g.add((s, p, o))
```

`g.bind` задаёт короткие префиксы для файла Turtle. Метод `add` — обёртка над `g.add`: пропускает
пустые значения. В OWL действует открытый мир, поэтому неизвестное значение просто не записываем.

=== Справочные объекты: `country`, `league`, `season`

```python
def league(self, code):
    if code in self.leagues:
        return self.leagues[code]
    tm, kg = self.competitions.get(code), self.kaggle_leagues.get(code)
    if tm:
        name, country = tm["name"].replace("-", " ").title(), tm["country_name"]
    elif kg:
        name, country = kg["league_name"], kg["country"]
    else:
        name, country = code, None
    uri = DATA[name_for_uri(name, code)]  # код в имени: две разные «Bundesliga» — L1 и A1
    self.add(uri, RDF.type, TKG.Турнир)
    if tm and tm["type"] == "domestic_league" and tm["sub_type"] == "first_tier":
        self.add(uri, RDF.type, TKG.ВысшийДивизион)
    if code in TOP5_LEAGUES:
        self.add(uri, RDF.type, TKG.ЛигаТоп5)
    ...
```

Все три метода работают одинаково: если объект уже создан — вернуть его URI, иначе создать
(тип, название, свойства) и запомнить. У лиги название ищется сначала в справочнике основного датасета,
потом в Kaggle `leagues`. Класс `ВысшийДивизион` ставится по полю `sub_type = first_tier`,
`ЛигаТоп5` — по списку кодов. Метод `country` вдобавок заменяет «Turkey» на «Türkiye».

=== Клубы и игроки: `add_club`, `add_player`

```python
def add_club(self, club_id, name, profile):
    uri = DATA[name_for_uri(name, club_id)]
    self.add(uri, RDF.type, TKG.Клуб)
    if RESERVE_TEAM.search(name):
        self.add(uri, RDF.type, TKG.РезервнаяКоманда)
    self.add(uri, RDFS.label, Literal(name))
    self.add(uri, TKG.идентификаторTransfermarkt, Literal(club_id))
    if profile:  # клуб есть в таблице clubs — знаем лигу и стадион
        self.add(uri, TKG.выступаетВ, self.league(profile["domestic_competition_id"]))
        ...
```

Клуб получает тип `Клуб`, а если название похоже на молодёжную команду — ещё и `РезервнаяКоманда`.
Лигу и стадион знаем только для 796 клубов из справочника `clubs` (`profile`), у остальных — только название и ID.

`add_player` устроен так же: тип `Игрок`, название, дата рождения (как `xsd:dateTime`), рост, рабочая нога,
позиция, стоимость, гражданство.

=== Переходы: `add_career` — главный метод

Метод добавляет все переходы одного игрока по порядку. Сначала находит строки Kaggle и определяет типы:

```python
rows = [kaggle.get(transfer_key(m["player_id"], season_start(m["transfer_season"]),
                                m["from_club_id"], m["to_club_id"])) for m in moves]
types, sources = transfer_types(moves, rows)
```

Затем для каждого перехода:

```python
if src == dst or dst in PSEUDO_CLUBS:  # «переход» в тот же клуб или уход без клуба
    self.stats["пропущено переходов"] += 1
    continue
name = name_for_uri("Переход", move["player_name"], move["transfer_date"])
...
self.add(uri, RDF.type, cls)
self.add(uri, TKG.игрокПерехода, player_uri)
if src not in PSEUDO_CLUBS:  # пришёл из клуба, а не «без клуба»
    self.add(uri, TKG.изКлуба, self.clubs[src])
    for code in self.club_leagues.get((src, season), []):
        self.add(uri, TKG.лигаИсточника, self.league(code))
self.add(uri, TKG.вКлуб, self.clubs[dst])
for code in self.club_leagues.get((dst, season), []):
    self.add(uri, TKG.лигаПолучателя, self.league(code))
self.add(uri, TKG.вСезоне, self.season(season))
...
if previous is not None:
    self.add(previous, TKG.следующийПереход, uri)
previous = uri
```

+ пропускаем мусор: «переход» в тот же клуб и уход в псевдоклуб (Without Club, Retired) — это не переход;
+ создаём объект перехода с читаемым именем `Переход_Romelu_Lukaku_2022_07_01`
  (если у игрока два перехода в один день — добавляем ID клубов);
+ добавляем тип и связи по онтологии: игрок, клуб-источник, клуб-получатель, сезон;
+ *лиги клубов на сезон перехода* (`лигаИсточника`, `лигаПолучателя`) берём из словаря `club_leagues` —
  именно они нужны для вопросов про топ-5;
+ сумма — через `move_fee` (с платой за аренду из Kaggle), стоимость игрока, источник типа;
+ связываем с предыдущим переходом игрока свойством `следующийПереход` — так получается цепочка карьеры
  для вопроса 3.

== Функция `main` (строки 287–335)

```python
transfers = list(read_tm("transfers"))
players = {p["player_id"]: p for p in read_tm("players")}
clubs = {c["club_id"]: c for c in read_tm("clubs")}
competitions = {c["competition_id"]: c for c in read_tm("competitions")}
kaggle_leagues = {row["id"]: row for row in read_kaggle("leagues")}
club_leagues = load_club_leagues(clubs)

selected = select_transfers(transfers, club_leagues)
kaggle = load_kaggle_transfers(selected)
...
builder = GraphBuilder(competitions, kaggle_leagues, club_leagues)
for club_id, names in club_names.items():
    if club_id not in PSEUDO_CLUBS:
        profile = clubs.get(club_id)
        builder.add_club(club_id, profile["name"] if profile else names.most_common(1)[0][0], profile)

for player_id, moves in careers.items():
    moves.sort(key=lambda m: m["transfer_date"])
    builder.add_career(builder.add_player(players[player_id]), moves, kaggle)
...
builder.g.serialize(GRAPH_FILE, format="turtle", encoding="utf-8")
```

Порядок работы:

+ читаем таблицы в словари по ID (так быстро находить игрока или клуб);
+ отбираем переходы и сопоставляем их с Kaggle;
+ группируем переходы по игрокам (`careers`);
+ создаём клубы. Название — из справочника `clubs`, а если клуба там нет — самое частое название в `transfers`
  (у одного клуба в разных строках бывают разные названия);
+ для каждого игрока сортируем переходы по дате и добавляем игрока и его переходы;
+ сохраняем граф в Turtle (`g.serialize`) и статистику — в `output/graph_stats.txt`.

== Что получается

Один переход в итоговом файле `output/graph.ttl`:

```
data:Переход_Romelu_Lukaku_2022_07_01 a tkg:Аренда ;
    rdfs:label "Romelu Lukaku: Chelsea → Inter (2022-07-01)" ;
    tkg:вКлуб data:Inter_Milan_46 ;
    tkg:вСезоне data:Сезон_2022_23 ;
    tkg:датаПерехода "2022-07-01T00:00:00"^^xsd:dateTime ;
    tkg:игрокПерехода data:Romelu_Lukaku_96341 ;
    tkg:изКлуба data:Chelsea_FC_631 ;
    tkg:источникТипа "Kaggle" ;
    tkg:лигаИсточника data:Premier_League_GB1 ;
    tkg:лигаПолучателя data:Serie_A_IT1 ;
    tkg:следующийПереход data:Переход_Romelu_Lukaku_2023_06_30 ;
    tkg:стоимостьИгрокаЕвро 70000000.000 ;
    tkg:суммаЕвро 7860000.0 .
```

Итог работы скрипта (около 40 секунд):

#table(
  columns: (60%, 40%),
  [Показатель], [Значение],
  [Триплетов], [568 001],
  [Игроков], [5 578],
  [Переходов (из 42 183 отобранных, 842 пропущено)], [41 341],
  [— тип из Kaggle / «бумеранг» / по сумме], [19 193 / 8 808 / 13 340],
  [Клубов / турниров / стран / сезонов], [4 741 / 313 / 139 / 11],
  [Сумма взята из Kaggle], [941 переход],
)

= Как запустить

```
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python scripts/download.py
.venv/Scripts/python scripts/build_graph.py
```

Нужны Python 3 и библиотека `rdflib` (есть в `requirements.txt`). Перед сборкой графа файлы Kaggle
должны лежать в `data/kaggle`.
