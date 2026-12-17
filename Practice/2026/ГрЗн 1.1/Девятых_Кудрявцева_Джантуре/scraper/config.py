"""Что и откуда выгружаем: адреса вики, шаблоны-инфобоксы, категории, соответствие полей инфобоксов."""

from __future__ import annotations

from dataclasses import dataclass

KINDS = ("characters", "quirks", "battles", "arcs")


@dataclass(frozen=True)
class Wiki:
    lang: str
    api_url: str
    page_url: str
    other_lang: str
    # Вид сущности -> шаблоны-инфобоксы, по которым ищем страницы.
    templates: dict[str, tuple[str, ...]]
    # Вид сущности -> категории. Из них добираем статьи без инфобокса (заготовки, нестандартная вёрстка).
    categories: dict[str, tuple[str, ...]]
    role_categories: dict[str, tuple[str, ...]]  # роль персонажа -> категории (без пространства имён)


WIKIS = {
    "ru": Wiki(
        lang="ru",
        api_url="https://myheroacademia.fandom.com/ru/api.php",
        page_url="https://myheroacademia.fandom.com/ru/wiki/",
        other_lang="en",
        templates={
            "characters": ("Шаблон:Character Infobox", "Шаблон:Character Infobox/Villain",
                           "Шаблон:Character Infobox/Pro", "Шаблон:Character Infobox/Civilian",
                           "Шаблон:Character Infobox/Ketsubutsu", "Шаблон:Персонаж/Злодей"),
            "quirks": ("Шаблон:Quirks Infobox", "Шаблон:Quirk Infobox", "Шаблон:Инфобокс/Причуда",
                       "Шаблон:Причуда"),
            "battles": ("Шаблон:Fight Infobox",),
            "arcs": ("Шаблон:Сюжетная арка",),
        },
        categories={
            "characters": ("Категория:Персонажи", "Категория:Герои", "Категория:Злодеи"),
            "quirks": ("Категория:Причуды",),
            "battles": ("Категория:Битвы",),
            "arcs": ("Категория:Сюжетные арки",),
        },
        role_categories={
            "hero": ("Герои", "Профессиональные герои"),
            "villain": ("Злодеи", "Лига Злодеев"),
        },
    ),
    "en": Wiki(
        lang="en",
        api_url="https://myheroacademia.fandom.com/api.php",
        page_url="https://myheroacademia.fandom.com/wiki/",
        other_lang="ru",
        templates={
            "characters": ("Template:Character Infobox",),
            "quirks": ("Template:Quirk Infobox",),
            "battles": ("Template:Fight Infobox",),
            "arcs": ("Template:Story Arcs Infobox", "Template:Saga Infobox"),
        },
        categories={
            "characters": ("Category:Characters",),
            "quirks": ("Category:Quirks",),
            "battles": ("Category:Battles",),
            "arcs": ("Category:Story Arcs",),
        },
        role_categories={
            "hero": ("Heroes", "Pro Heroes"),
            "villain": ("Villains", "League of Villains"),
        },
    ),
}

# Статьи из категорий, которые не являются сущностями своего вида: обзорные статьи, списки, понятия.
# Подстраницы («Эйджиро Киришима/Отношения») отсекаются отдельно, по символу «/».
EXCLUDE_TITLES = {
    "ru": {"Персонажи", "Герои", "Злодеи", "Боевые приёмы", "Геройский костюм", "Чарт Билборд японских героев",
           "Причуда", "Браки ради причуд"},
    "en": {"List of Characters", "Quirk", "Quirk Singularity"},
}

# Имена шаблонов-инфобоксов на странице (нижний регистр, без "Шаблон:"/"Template:").
INFOBOX_NAMES = {
    "characters": {"character infobox", "character infobox/villain", "character infobox/pro",
                   "character infobox/civilian", "character infobox/ketsubutsu", "персонаж/злодей"},
    "quirks": {"quirks infobox", "quirk infobox", "инфобокс/причуда", "причуда"},
    "battles": {"fight infobox"},
    "arcs": {"story arcs infobox", "saga infobox", "сюжетная арка"},
}

# Нормализованное поле -> возможные имена параметра в инфобоксе (русская и английская вики).
LIST_FIELDS = {
    "characters": {
        "name": ("name", "имя"),
        "alias": ("alias", "epithet", "rename", "прозвище", "прозвища"),
        "gender": ("gender", "пол"),
        "status": ("status", "статус"),
        "quirks": ("quirk", "quirks", "причуда"),
        "affiliation": ("affiliation", "принадлежность", "организация"),
        "occupation": ("occupation", "профессия"),
        "teams": ("teams", "команды", "команда"),
        "family": ("family", "семья"),
        "fighting_style": ("fightingstyle", "fighting style", "стиль боя"),
        "villain_rank": ("villainousrank", "villain rank", "злодейский_ранг"),
        "birthplace": ("birthplace", "место рождения"),
    },
    "quirks": {
        "name": ("name", "название", "title1"),
        "users": ("user", "users", "обладатель", "обладатели"),
        "quirk_type": ("quirk type", "type", "тип_причуды", "тип причуды", "тип"),
        "range": ("quirk range", "range", "радиус"),
    },
    "battles": {
        "name": ("name",),
        "arc": ("arc",),
        "event": ("event",),
        "place": ("place",),
        "outcome": ("outcome",),
        "side1": ("side1",),
        "side2": ("side2",),
        "status1": ("status1",),
        "status2": ("status2",),
        "previous": ("prev",),
        "concurrent": ("conc",),
        "next": ("next",),
    },
    "arcs": {
        "name": ("name",),
        "saga": ("saga", "сага"),
        "previous": ("previous", "предыдущая"),
        "next": ("next", "следующая"),
        "volumes": ("volumes", "тома"),
    },
}

# Поля с главами и эпизодами: нормализованное имя -> имена параметров.
MEDIA_FIELDS = {
    "characters": {"debut": ("debut", "debutm", "дебют", "манга"),
                   "debut_anime": ("debutanime", "debuta", "дебют в аниме", "аниме")},
    "quirks": {"debut": ("debut", "дебют_в_манге", "манга"),
               "debut_anime": ("anime debut", "дебют_в_аниме", "аниме")},
    "battles": {"chapters": ("chapters",), "episodes": ("episodes",)},
    "arcs": {"chapters": ("chapters", "манга"), "episodes": ("episodes", "аниме")},
}

# Параметры инфобокса, которые не несут фактов о сущности.
SKIP_PARAMS = {"image", "изображение", "image1", "image gallery", "kanji", "кандзи", "japanese",
               "voice", "eng voice", "сейю", "англ_озвучка"}

# Разделы статей, которые не выгружаем: галереи, сноски, навигация, списки появлений.
SKIP_SECTIONS = {
    "gallery", "галерея", "references", "примечания", "site navigation", "навигация по сайту",
    "external links", "внешние ссылки", "quotes", "цитаты", "chapter appearances", "anime appearances",
    "vigilantes chapter appearances", "vigilantes anime appearances", "navigation", "навигация",
}

# Заголовки разделов о слабостях (для статистики и для следующего этапа — извлечения слабостей).
# На вики встречаются «Weaknesses», «Weakness», опечатка «Weaknessess», «Слабости», «Слабые стороны», «Недостатки».
WEAKNESS_SECTION = r"weakness|слабост|слабые стороны|недостат"

LICENSE_NOTE = ("Тексты Fandom-вики «My Hero Academia Wiki» распространяются по лицензии CC BY-SA 3.0; "
                "при использовании данных нужно указать источник и ссылку на статью.")
