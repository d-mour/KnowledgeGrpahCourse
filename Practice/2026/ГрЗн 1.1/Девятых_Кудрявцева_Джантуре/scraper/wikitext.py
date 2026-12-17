"""Разбор вики-разметки: чистый текст, ссылки на статьи, источники (главы манги и эпизоды аниме)."""

from __future__ import annotations

import re

import mwparserfromhell as mwp
from mwparserfromhell.nodes import (
    Comment, ExternalLink, Heading, HTMLEntity, Tag, Template, Text, Wikilink,
)
from mwparserfromhell.wikicode import Wikicode

# Ссылки на файлы, категории и другие языковые разделы не являются ссылками на сущности.
NON_ENTITY_LINK = re.compile(
    r"^(file|image|файл|изображение|category|категория|[a-z]{2}|[a-z]{2}-[a-z]+|zh-[a-z]+)\s*:", re.I)

# Шаблоны, вместо которых в тексте оставляем один аргумент: номер позиционного аргумента или "last".
VALUE_TEMPLATES = {"nihongo": 1, "ruby": 1, "wikipedia": 1, "w": "last", "color": "last", "colour": "last"}
FORMER_TEMPLATES = {"former"}
# Шаблоны сносок. Значение — серия глав: None для основной манги.
REF_TEMPLATES = {"ref": None, "ref/vigilantes": "Vigilantes", "ref/tums": "Team-Up Missions", "сноска": None}
SKIP_TAGS = {"gallery", "references", "ref", "math", "imagemap", "tabber", "choose", "mainpage-leftcolumn-start"}

FORMER_TEXT = re.compile(r"\((?:ранее|бывш\w*|former\w*)[^)]*\)|\{\{\s*former\s*\}\}", re.I)
NUMBER = r"\d+(?:\.\d+)?"  # бывают главы и эпизоды с дробным номером: 9.2, 138.1
MEDIA_MENTION = re.compile(
    rf"(?P<word>Chapter|Episode|Глава|Главы|Эпизод|Эпизоды|Серия)\s*(?P<num>{NUMBER})"
    r"(?:\s*\((?P<series>Vigilantes|Вне закона)\))?", re.I)
RANGE_GAP = re.compile(r"^\s*[-–—]\s*$")
MEDIA_KIND = {"chapter": "chapter", "глава": "chapter", "главы": "chapter",
              "episode": "episode", "эпизод": "episode", "эпизоды": "episode", "серия": "episode"}
MAX_RANGE = 200  # диапазоны длиннее считаем ошибкой разметки и берём только концы

# Метка места сноски в тексте: \x01<начало>:<конец>\x01 — срез списка источников.
# Нужна, чтобы привязать источники к предложению, а не только к разделу.
REF_MARK = re.compile(r"\x01(\d+):(\d+)\x01")
SENTENCE_END = re.compile(r"[.!?…]+[»\"')]*((?:\x01\d+:\d+\x01)*)(?=\s|$)")


def parse(text: str | Wikicode) -> Wikicode:
    # Жирный и курсив не разбираем: незакрытое '' внутри инфобокса ломает разбор всего шаблона.
    # Оставшиеся кавычки убирает tidy().
    return text if isinstance(text, Wikicode) else mwp.parse(text or "", skip_style_tags=True)


def template_name(tpl: Template) -> str:
    name = str(tpl.name).strip().replace("_", " ")
    name = re.sub(r"^(template|шаблон)\s*:", "", name, flags=re.I)
    return re.sub(r"\s+", " ", name).strip().lower()


def normalize_title(title: str) -> str:
    """Приводит цель ссылки к виду заголовка статьи: пробелы вместо '_', без якоря, заглавная первая буква."""
    title = title.strip().lstrip(":").replace("_", " ")
    title = title.split("#", 1)[0]
    title = re.sub(r"\s+", " ", title).strip()
    return title[:1].upper() + title[1:] if title else title


def _number(value: str) -> int | float:
    return float(value) if "." in value else int(value)


def _ints(value: str) -> list[int | float]:
    """'16' -> [16]; '16-18' -> [16, 17, 18]; '3, 5' -> [3, 5]; '9.2' -> [9.2]."""
    numbers: list[int | float] = []
    for a, b in re.findall(rf"({NUMBER})(?:\s*[-–]\s*({NUMBER}))?", value):
        start = _number(a)
        end = _number(b) if b else start
        if isinstance(start, int) and isinstance(end, int) and 0 <= end - start <= MAX_RANGE:
            numbers.extend(range(start, end + 1))
        else:
            numbers.extend([start] if end == start else [start, end])
    return numbers


def _source(kind: str, number: int | float, series: str | None) -> dict:
    return {"kind": kind, "number": number, "series": series}


def _sources_from_ref_template(tpl: Template) -> list[dict]:
    name = template_name(tpl)
    series = REF_TEMPLATES[name]
    if name == "сноска":
        # {{Сноска|м|16}}: м — манга (глава), а — аниме (эпизод).
        positional = [str(p.value).strip() for p in tpl.params if not p.showkey]
        kind = {"м": "chapter", "а": "episode"}.get(positional[0].lower()) if positional else None
        if kind and len(positional) > 1:
            return [_source(kind, n, series) for n in _ints(positional[1])]
        return []
    sources = []
    for param in tpl.params:
        kind = {"chap": "chapter", "chapter": "chapter", "ep": "episode", "episode": "episode",
                "vol": "volume"}.get(str(param.name).strip().lower())
        if kind:
            sources.extend(_source(kind, n, series) for n in _ints(str(param.value)))
    return sources


def dedupe_sources(sources: list[dict]) -> list[dict]:
    seen = {(s["kind"], s["series"] or "", float(s["number"])): s for s in sources}
    return [seen[k] for k in sorted(seen)]


def _positional(tpl: Template) -> list:
    return [p for p in tpl.params if not p.showkey]


def _cite(out: list[str], sources: list[dict], found: list[dict]) -> None:
    """Добавляет найденные источники и ставит в текст метку места сноски."""
    if found:
        start = len(sources)
        sources.extend(found)
        out.append(f"\x01{start}:{len(sources)}\x01")


def _render_nodes(nodes, sources: list[dict]) -> str:
    out: list[str] = []
    for node in nodes:
        if isinstance(node, Text):
            out.append(str(node))
        elif isinstance(node, Wikilink):
            title = str(node.title).strip()
            if NON_ENTITY_LINK.match(title):
                continue  # картинки, категории, интервики
            if node.text is not None:
                out.append(_render_nodes(node.text.nodes, sources))
            else:
                out.append(normalize_title(title) if title.startswith(":") else title)
        elif isinstance(node, ExternalLink):
            if node.title is not None:
                out.append(_render_nodes(node.title.nodes, sources))
        elif isinstance(node, Template):
            name = template_name(node)
            if name in REF_TEMPLATES:
                _cite(out, sources, _sources_from_ref_template(node))
            elif name in FORMER_TEMPLATES:
                out.append(" (former)")
            elif name in VALUE_TEMPLATES:
                params = _positional(node)
                index = VALUE_TEMPLATES[name]
                if params:
                    chosen = params[-1] if index == "last" else params[min(index, len(params)) - 1]
                    out.append(_render_nodes(chosen.value.nodes, sources))
            # остальные шаблоны (цитаты, навигация, вкладки, инфобоксы) в текст не попадают
        elif isinstance(node, Tag):
            tag = str(node.tag).strip().lower()
            if tag == "ref":
                # Сноска бывает шаблоном ({{Ref|chap=16}}) или обычным текстом
                # («Манга: [[Глава 81]], Страница 11»): media_refs понимает оба вида.
                if node.contents is not None:
                    _cite(out, sources, media_refs(str(node.contents)))
            elif tag == "br":
                out.append("\n")
            elif tag not in SKIP_TAGS and node.contents is not None:
                text = _render_nodes(node.contents.nodes, sources)
                out.append(text + "\n" if tag in {"tr", "li", "p", "div"} else text + " " if tag in {"td", "th"} else text)
        elif isinstance(node, Heading):
            out.append("\n" + _render_nodes(node.title.nodes, sources).strip() + "\n")
        elif isinstance(node, HTMLEntity):
            out.append(node.normalize())
        elif isinstance(node, Comment):
            continue
    return "".join(out)


def tidy(text: str) -> str:
    text = text.replace("\xa0", " ").replace("​", "")
    text = re.sub(r"'{2,}", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r" +([,.;:!?)])", r"\1", text)
    text = re.sub(r"\( +", "(", text)
    return text.strip()


def _render_marked(text: str | Wikicode) -> tuple[str, list[dict]]:
    sources: list[dict] = []
    return _render_nodes(parse(text).nodes, sources), sources


def render(text: str | Wikicode) -> tuple[str, list[dict]]:
    """Вики-разметка -> (чистый текст, список источников из сносок)."""
    marked, sources = _render_marked(text)
    return tidy(REF_MARK.sub("", marked)), dedupe_sources(sources)


def plain(text: str | Wikicode) -> str:
    return render(text)[0]


def cited_sentences(marked: str, sources: list[dict]) -> list[dict]:
    """Предложения, после которых стоит сноска, вместе с источниками этой сноски."""
    result = []
    start = 0
    for match in SENTENCE_END.finditer(marked):
        chunk = marked[start:match.end()]
        start = match.end()
        found = [s for a, b in REF_MARK.findall(chunk) for s in sources[int(a):int(b)]]
        sentence = tidy(REF_MARK.sub("", chunk))
        if found and sentence:
            result.append({"text": sentence, "sources": dedupe_sources(found)})
    return result


def wikilinks(text: str | Wikicode) -> list[dict]:
    """Ссылки на статьи вики (без картинок и категорий): цель и подпись."""
    links = []
    for link in parse(text).filter_wikilinks(recursive=True):
        raw_title = str(link.title).strip()
        if not raw_title or raw_title.startswith(":") or NON_ENTITY_LINK.match(raw_title):
            continue
        target = normalize_title(raw_title)
        if not target:
            continue
        label = plain(link.text) if link.text is not None else target
        links.append({"target": target, "text": label or target})
    return links


def find_template(code: Wikicode, names: set[str]) -> Template | None:
    """Первый шаблон верхнего уровня с одним из имён (имена в нижнем регистре, без пространства имён)."""
    for tpl in code.filter_templates(recursive=False):
        if template_name(tpl) in names:
            return tpl
    return None


def template_params(tpl: Template) -> dict[str, str]:
    return {str(p.name).strip(): str(p.value) for p in tpl.params}


def split_items(raw: str) -> list[dict]:
    """Значение поля инфобокса -> список элементов.

    Элементы разделены <br> или переводом строки; звёздочки в начале задают вложенность
    (в инфобоксе сражения: участник, под ним его причуды, под ними приёмы).
    """
    items = []
    for piece in re.split(r"<br\s*/?>|\n", raw, flags=re.I):
        stripped = piece.strip()
        level = len(stripped) - len(stripped.lstrip("*"))
        stripped = stripped.lstrip("*").strip()
        if not stripped:
            continue
        text, sources = render(stripped)
        links = wikilinks(stripped)
        if not text and not links:
            continue
        item = {"text": text, "links": links, "former": bool(FORMER_TEXT.search(stripped)), "level": level}
        if sources:
            item["sources"] = sources
        items.append(item)
    return items


def media_refs(raw: str) -> list[dict]:
    """Главы и эпизоды, упомянутые в поле или сноске.

    '[[Chapter 369|369]] - [[Chapter 374|374]]' -> главы 369..374; 'Глава 33(силуэт)' -> глава 33;
    шаблоны {{Ref|chap=..}} внутри тоже учитываются.
    """
    code = parse(raw)
    sources: list[dict] = []
    parts: list[str] = []
    for node in code.nodes:
        if isinstance(node, Wikilink):
            target = normalize_title(str(node.title))
            parts.append(target if MEDIA_MENTION.fullmatch(target) else plain(node.text or node.title))
        elif isinstance(node, Template):
            if template_name(node) in REF_TEMPLATES:
                sources.extend(_sources_from_ref_template(node))
            else:
                parts.append(plain(str(node)))
        else:
            parts.append(str(node))
    text = "".join(parts)
    previous = None
    for match in MEDIA_MENTION.finditer(text):
        kind = MEDIA_KIND[match["word"].lower()]
        series = "Vigilantes" if match["series"] else None
        number = _number(match["num"])
        if (previous and previous[0] == kind and RANGE_GAP.match(text[previous[2]:match.start()])
                and isinstance(number, int) and isinstance(previous[1], int)
                and 0 < number - previous[1] <= MAX_RANGE):
            sources.extend(_source(kind, n, series) for n in range(previous[1] + 1, number))
        sources.append(_source(kind, number, series))
        previous = (kind, number, match.end())
    return dedupe_sources(sources)


def sections(code: Wikicode, skip_titles: set[str]) -> list[dict]:
    """Разделы статьи: заголовок, путь от раздела верхнего уровня, текст без подразделов, источники.

    cited — предложения раздела, после которых стоит сноска, с источниками именно этой сноски.
    """
    result = []
    path: list[tuple[int, str]] = []
    for section in code.get_sections(flat=True, include_lead=True):
        headings = section.filter_headings(recursive=False)
        if headings and section.nodes and section.nodes[0] is headings[0]:
            heading = headings[0]
            title = plain(heading.title)
            level = heading.level
            body = Wikicode(section.nodes[1:])
        else:
            title, level, body = "", 1, section
        while path and path[-1][0] >= level:
            path.pop()
        path.append((level, title))
        if any(t.lower() in skip_titles for _, t in path):
            continue
        marked, sources = _render_marked(body)
        text = tidy(REF_MARK.sub("", marked))
        if not text:
            continue
        result.append({"title": title or "_lead", "path": " > ".join(t for _, t in path if t) or "_lead",
                       "level": level, "text": text, "sources": dedupe_sources(sources),
                       "cited": cited_sentences(marked, sources)})
    return result
