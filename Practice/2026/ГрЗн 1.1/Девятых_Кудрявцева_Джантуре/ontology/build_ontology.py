#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_ontology.py — собирает OWL-онтологию My Hero Academia из JSON-выгрузки Fandom-вики.

Запуск:
    pip install rdflib
    python build_ontology.py --data ./data --out ./mha.owl

Результат: mha.owl (RDF/XML, открывается в Protégé) и mha.ttl (Turtle, то же самое).
Данные: Fandom «My Hero Academia Wiki», лицензия CC BY-SA 3.0.
"""
import argparse, json, re, unicodedata, hashlib, collections
from pathlib import Path
from rdflib import Graph, Namespace, URIRef, BNode, Literal, RDF, RDFS, OWL, XSD
from rdflib.collection import Collection

BASE = "http://example.org/mha"
MHA = Namespace(BASE + "#")
SWRL = Namespace("http://www.w3.org/2003/11/swrl#")
SWRLA = Namespace("http://swrl.stanford.edu/ontologies/3.3/swrla.owl#")
DCT = Namespace("http://purl.org/dc/terms/")

# ----------------------------------------------------------------- утилиты
TR = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
              ["a","b","v","g","d","e","e","zh","z","i","y","k","l","m","n","o","p","r","s","t","u","f","kh","ts","ch","sh","shch","","y","","e","yu","ya"]))
def translit(s):
    return "".join(TR.get(ch, TR.get(ch.lower(), ch) if ch.isupper() and ch.lower() in TR else ch) if ch.lower() in TR else ch for ch in s)
def slug(s, maxlen=70):
    s = translit(s)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = re.sub(r"[^0-9A-Za-z]+", "_", s).strip("_")
    return s[:maxlen] or "x"

def lj(path):
    return json.load(open(path, encoding="utf-8"))
def first_text(rec, key):
    v = rec["fields"].get(key) or []
    return v[0]["text"] if v else None
def clip(t, n=700):
    t = re.sub(r"\s+", " ", (t or "")).strip()
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"
def section(rec, titles):
    out = [s["text"] for s in rec.get("sections", []) if s["title"] in titles and s["text"].strip()]
    return "\n\n".join(out) or None
FORMER_RE = re.compile(r"\((?:former(?:ly)?|ранее|бывш\w*)\)|\bformer\b", re.I)
def strip_paren_former(t):
    return re.sub(r"\s+", " ", FORMER_RE.sub("", t)).strip(" ,;")

# ----------------------------------------------------------------- нормализация значений
STATUS_RULES = [("Deceased", r"deceased|dead|мёртв|мертв"), ("Arrested", r"arrest|apprehend|арестов"),
                ("Imprisoned", r"imprison|заключ"), ("Alive", r"alive|\bжив"), ("Unknown", r"unknown|неизвест")]
def norm_status(t):
    t = t.lower()
    return [n for n, rx in STATUS_RULES if re.search(rx, t)]
OCC_RULES = [("ProHero", r"^(pro hero|pro-hero|профессиональн\w+ геро\w+|про[- ]геро\w+)$"),
             ("Villain", r"^(villains?|злодей\w*)(\b.*)?$"), ("Student", r"^(student|студент\w*)\b.*$"),
             ("Teacher", r"^(teacher|учитель\w*)\b.*$"), ("Sidekick", r"^sidekick\b.*$"),
             ("Vigilante", r"^(vigilante|линчеватель\w*)\b.*$"), ("Yakuza", r"^(yakuza|mafioso|якудза)\b.*$"),
             ("Hero", r"^(hero|герой|героиня)\b.*$")]
def norm_occ(t):
    c = strip_paren_former(t).lower().strip()
    c = re.sub(r"\(.*?\)", "", c).strip()
    for name, rx in OCC_RULES:
        if re.match(rx, c): return name, None
    return None, strip_paren_former(t)
QTYPE = [("Emitter", r"emitter|излучение"), ("Mutant", r"mutant|мутаци|мутауци"),
         ("Transformation", r"transformation|трансформаци"), ("Support", r"вспомогат"),
         ("Destructive", r"разрушени"), ("Influence", r"воздействи"), ("Control", r"управлени")]
QRANGE = [("Contact", r"contact|контакт"), ("Medium", r"medium|средн"), ("Long", r"long|дальн"),
          ("Close", r"close|ближн|близк"), ("Varies", r"varies|varying")]
def norm_first(rules, text):
    t = (text or "").lower()
    return [n for n, rx in rules if re.search(rx, t)]
ORG_RU2EN = {"Юэй": "U.A. High School", "Лига Злодеев": "League of Villains",
             "Паранормальный Фронт Освобождения": "Paranormal Liberation Front",
             "Восемь заветов Смерти": "Eight Precepts of Death", "Восемь заветов смерти": "Eight Precepts of Death",
             "Академия Кецубуцу": "Ketsubutsu Academy"}
SKIP_TEXT = {"", "—", "-", "unknown", "неизвестно", "n/a", "none", "нет"}

# ----------------------------------------------------------------- основной билд
def build(data_dir, out_owl, out_ttl):
    D = Path(data_dir)
    g = Graph()
    for p, ns in [("mha", MHA), ("owl", OWL), ("rdfs", RDFS), ("xsd", XSD), ("swrl", SWRL), ("swrla", SWRLA), ("dcterms", DCT)]:
        g.bind(p, ns)
    ONT = URIRef(BASE)
    g.add((ONT, RDF.type, OWL.Ontology))
    g.add((ONT, RDFS.label, Literal("My Hero Academia ontology", "en")))
    g.add((ONT, RDFS.label, Literal("Онтология My Hero Academia", "ru")))
    g.add((ONT, DCT.license, URIRef("https://creativecommons.org/licenses/by-sa/3.0/")))
    g.add((ONT, DCT.source, URIRef("https://myheroacademia.fandom.com/wiki/")))
    g.add((ONT, DCT.rights, Literal("Данные: Fandom «My Hero Academia Wiki» (CC BY-SA 3.0), авторы статей указаны в истории правок на вики. "
                                    "Производная онтология распространяется на тех же условиях.", "ru")))

    # --- helpers для аксиом
    def cls(name, parent=None, label=None, ru=None, comment=None):
        c = MHA[name]; g.add((c, RDF.type, OWL.Class))
        if parent: g.add((c, RDFS.subClassOf, MHA[parent] if isinstance(parent, str) else parent))
        if label: g.add((c, RDFS.label, Literal(label, "en")))
        if ru: g.add((c, RDFS.label, Literal(ru, "ru")))
        if comment: g.add((c, RDFS.comment, Literal(comment, "ru")))
        return c
    def oprop(name, dom=None, rng=None, inv=None, sub=None, char=(), label=None, ru=None, comment=None):
        p = MHA[name]; g.add((p, RDF.type, OWL.ObjectProperty))
        if dom: g.add((p, RDFS.domain, MHA[dom]))
        if rng: g.add((p, RDFS.range, MHA[rng]))
        if inv:
            g.add((p, OWL.inverseOf, MHA[inv]))
        if sub: g.add((p, RDFS.subPropertyOf, MHA[sub]))
        for ch in char: g.add((p, RDF.type, getattr(OWL, ch)))
        g.add((p, RDFS.label, Literal(label or name, "en")))
        if ru: g.add((p, RDFS.label, Literal(ru, "ru")))
        if comment: g.add((p, RDFS.comment, Literal(comment, "ru")))
        return p
    def dprop(name, dom=None, rng=RDFS.Literal, label=None, ru=None):
        p = MHA[name]; g.add((p, RDF.type, OWL.DatatypeProperty))
        if dom: g.add((p, RDFS.domain, MHA[dom]))
        g.add((p, RDFS.range, rng))
        g.add((p, RDFS.label, Literal(label or name, "en")))
        if ru: g.add((p, RDFS.label, Literal(ru, "ru")))
        return p
    def chain(target, props):
        b = BNode(); Collection(g, b, [MHA[x] for x in props])
        g.add((MHA[target], OWL.propertyChainAxiom, b))
    def restr_value(prop, val):
        r = BNode(); g.add((r, RDF.type, OWL.Restriction)); g.add((r, OWL.onProperty, MHA[prop])); g.add((r, OWL.hasValue, val)); return r
    def restr_some(prop, rng):
        r = BNode(); g.add((r, RDF.type, OWL.Restriction)); g.add((r, OWL.onProperty, MHA[prop])); g.add((r, OWL.someValuesFrom, rng)); return r
    def restr_min(prop, n, rng):
        r = BNode(); g.add((r, RDF.type, OWL.Restriction)); g.add((r, OWL.onProperty, MHA[prop]))
        g.add((r, OWL.minQualifiedCardinality, Literal(n, datatype=XSD.nonNegativeInteger))); g.add((r, OWL.onClass, rng)); return r
    def defined(name, base, restriction, ru=None, comment=None):
        c = cls(name, base, name, ru, comment)
        i = BNode(); Collection(g, i, [MHA[base], restriction]); eq = BNode()
        g.add((eq, RDF.type, OWL.Class)); g.add((eq, OWL.intersectionOf, i)); g.add((c, OWL.equivalentClass, eq))
        return c

    # --- классы
    cls("Character", label="Character", ru="Персонаж")
    cls("Quirk", label="Quirk", ru="Причуда")
    cls("QuirkType", label="Quirk type", ru="Тип причуды")
    cls("QuirkRange", label="Quirk range", ru="Дальность причуды")
    cls("Battle", label="Battle", ru="Сражение")
    cls("StoryUnit", label="Story unit", ru="Сюжетная единица")
    cls("StoryArc", "StoryUnit", "Story arc", "Сюжетная арка")
    cls("Saga", "StoryUnit", "Saga", "Сага")
    cls("Organization", label="Organization", ru="Организация / группа")
    cls("Team", "Organization", "Team", "Команда")
    cls("Occupation", label="Occupation", ru="Род занятий")
    cls("Status", label="Status", ru="Статус (жив/мёртв…)")
    ab = BNode(); Collection(g, ab, [MHA[x] for x in ["Character","Quirk","QuirkType","QuirkRange","Battle","StoryUnit","Organization","Occupation","Status"]])
    dj = BNode(); g.add((dj, RDF.type, OWL.AllDisjointClasses)); g.add((dj, OWL.members, ab))
    g.add((MHA.StoryArc, OWL.disjointWith, MHA.Saga))
    g.add((MHA.Team, RDFS.comment, Literal("Команда внутри организации (поле teams в инфобоксе).", "ru")))

    # --- объектные свойства
    oprop("possessesQuirk", "Character", "Quirk", inv="quirkPossessedBy", ru="обладает причудой")
    oprop("quirkPossessedBy", "Quirk", "Character", ru="принадлежит персонажу")
    oprop("formerlyPossessedQuirk", "Character", "Quirk", ru="ранее обладал причудой")
    oprop("hasQuirkType", "Quirk", "QuirkType", ru="тип причуды")
    oprop("hasQuirkRange", "Quirk", "QuirkRange", ru="дальность причуды")
    oprop("usesQuirkType", "Character", "QuirkType", ru="использует тип причуды", comment="Выводится цепочкой possessesQuirk ∘ hasQuirkType.")
    chain("usesQuirkType", ["possessesQuirk", "hasQuirkType"])
    oprop("memberOf", "Character", "Organization", inv="hasMember", ru="состоит в")
    oprop("hasMember", "Organization", "Character", ru="имеет члена")
    oprop("wasMemberOf", "Character", "Organization", ru="ранее состоял в")
    oprop("memberOfTeam", "Character", "Team", sub="memberOf", ru="состоит в команде")
    oprop("hasOccupation", "Character", "Occupation", ru="занятие")
    oprop("hadOccupation", "Character", "Occupation", ru="прежнее занятие")
    oprop("hasStatus", "Character", "Status", ru="статус")
    oprop("hasRelative", "Character", "Character", char=("SymmetricProperty",), ru="родственник")
    oprop("participatesIn", "Character", "Battle", inv="hasParticipant", ru="участвует в сражении")
    oprop("hasParticipant", "Battle", "Character", ru="участник")
    oprop("participatesOnSide1", "Character", "Battle", sub="participatesIn", ru="участвует на стороне 1")
    oprop("participatesOnSide2", "Character", "Battle", sub="participatesIn", ru="участвует на стороне 2")
    oprop("wonBattle", "Character", "Battle", sub="participatesIn", ru="победил в сражении",
          comment="Эвристика: разбирается из текста поля outcome («X is victorious»).")
    oprop("opponentOf", "Character", "Character", char=("SymmetricProperty",), ru="противник", comment="Выводится правилом R1.")
    oprop("allyInBattle", "Character", "Character", char=("SymmetricProperty",), ru="союзник по сражению", comment="Выводится правилами R2/R3.")
    oprop("defeated", "Character", "Character", ru="победил (персонажа)", comment="Выводится правилом R4.")
    oprop("hostileTo", "Organization", "Organization", char=("SymmetricProperty",), ru="враждебна к", comment="Выводится правилом R5.")
    oprop("occursInArc", "Battle", "StoryArc", inv="hasBattle", ru="происходит в арке")
    oprop("hasBattle", "StoryArc", "Battle", ru="содержит сражение")
    oprop("partOfSaga", "StoryArc", "Saga", inv="hasArc", ru="входит в сагу")
    oprop("hasArc", "Saga", "StoryArc", ru="содержит арку")
    oprop("nextStoryUnit", "StoryUnit", "StoryUnit", inv="previousStoryUnit", sub="precedesStoryUnit_", ru="следующая")
    oprop("precedesStoryUnit_", "StoryUnit", "StoryUnit", ru="(служебное) предшествует")
    # nextStoryUnit ⊑ precedesStoryUnit (транзитивное)
    g.remove((MHA.nextStoryUnit, RDFS.subPropertyOf, MHA.precedesStoryUnit_))
    oprop("precedesStoryUnit", "StoryUnit", "StoryUnit", char=("TransitiveProperty",), ru="предшествует (транзитивно)")
    g.remove((MHA.precedesStoryUnit_, None, None))
    g.add((MHA.nextStoryUnit, RDFS.subPropertyOf, MHA.precedesStoryUnit))
    oprop("previousStoryUnit", "StoryUnit", "StoryUnit", ru="предыдущая")
    oprop("nextBattle", "Battle", "Battle", inv="previousBattle", ru="следующее сражение")
    oprop("previousBattle", "Battle", "Battle", ru="предыдущее сражение")
    oprop("concurrentWith", "Battle", "Battle", char=("SymmetricProperty",), ru="одновременно с")
    oprop("battleInSaga", "Battle", "Saga", ru="сражение в саге", comment="Выводится: occursInArc ∘ partOfSaga.")
    chain("battleInSaga", ["occursInArc", "partOfSaga"])
    oprop("appearsInArc", "Character", "StoryArc", ru="появляется в арке", comment="Выводится: participatesIn ∘ occursInArc.")
    chain("appearsInArc", ["participatesIn", "occursInArc"])
    oprop("debutArc", "Character", "StoryArc", ru="дебютирует в арке", comment="Считается скриптом по номеру главы дебюта и диапазону глав арки.")

    # --- свойства данных
    dprop("alias", "Character", RDFS.Literal, ru="псевдоним")
    dprop("fightingStyle", "Character", RDFS.Literal, ru="стиль боя")
    dprop("birthplace", "Character", RDFS.Literal, ru="место рождения")
    dprop("debutChapter", None, XSD.integer, ru="глава дебюта")
    dprop("debutEpisode", None, XSD.integer, ru="эпизод дебюта")
    dprop("weaknessText", "Quirk", RDFS.Literal, ru="слабости (текст)")
    dprop("battleOutcome", "Battle", RDFS.Literal, ru="исход (текст)")
    dprop("battlePlace", "Battle", RDFS.Literal, ru="место сражения")
    for n, r_ in [("firstChapter", "первая глава"), ("lastChapter", "последняя глава"), ("firstEpisode", "первый эпизод"), ("lastEpisode", "последний эпизод")]:
        dprop(n, "StoryArc", XSD.integer, ru=r_)
    dprop("wikiUrlEn", None, XSD.anyURI, ru="ссылка на EN-вики"); dprop("wikiUrlRu", None, XSD.anyURI, ru="ссылка на RU-вики")

    # ------------------------------------------------------------- чтение данных
    ents = lj(D / "entities.json")
    recs = {k: lj(D / f"{k}.json") for k in
            ["en_characters", "ru_characters", "en_quirks", "ru_quirks", "en_battles", "ru_battles", "en_arcs", "ru_arcs"]}
    KIND_CLS = {"characters": "Character", "quirks": "Quirk", "battles": "Battle", "arcs": "StoryArc"}
    PREFIX = {"characters": "Char", "quirks": "Quirk", "battles": "Battle", "arcs": "Arc"}
    used = set(); iri_of = {}   # (kind, lang, title) -> IRI
    def mk_iri(prefix, text, ru_only=False):
        base = f"{prefix}_{'ru_' if ru_only else ''}{slug(text)}"; n = base; i = 2
        while n in used: n = f"{base}_{i}"; i += 1
        used.add(n); return MHA[n]
    ent_iri = {}
    en_saga_titles = {r["title"] for r in recs["en_arcs"] if r.get("infobox_template") == "saga infobox"}
    for e in ents:
        k = e["kind"]
        title = e["en"] or e["ru"]
        iri = mk_iri(PREFIX[k], title, ru_only=not e["en"])
        klass = KIND_CLS[k]
        if k == "arcs" and e["en"] in en_saga_titles: klass = "Saga"
        g.add((iri, RDF.type, MHA[klass]))
        if e["en"]: g.add((iri, RDFS.label, Literal(e["en"], "en"))); iri_of[(k, "en", e["en"])] = iri
        if e["ru"]: g.add((iri, RDFS.label, Literal(e["ru"], "ru")));  iri_of[(k, "ru", e["ru"])] = iri
        ent_iri[e["uid"]] = iri
    def res(kind, lang, target):
        return iri_of.get((kind, lang, target))
    def rec_iri(kind, lang, rec):
        return iri_of.get((kind, lang, rec["title"]))

    # справочные индивиды
    def named_ind(prefix, name, klass, label_en=None, label_ru=None):
        iri = MHA[f"{prefix}_{name}"]; g.add((iri, RDF.type, MHA[klass])); g.add((iri, RDFS.label, Literal(label_en or name, "en")))
        if label_ru: g.add((iri, RDFS.label, Literal(label_ru, "ru")))
        return iri
    S = {n: named_ind("Status", n, "Status", n, r_) for n, r_ in [("Alive", "Жив"), ("Deceased", "Мёртв"), ("Imprisoned", "Заключён"), ("Arrested", "Арестован"), ("Unknown", "Неизвестно")]}
    OCC = {n: named_ind("Occ", n, "Occupation", n, r_) for n, r_ in
           [("ProHero", "Профессиональный герой"), ("Villain", "Злодей"), ("Student", "Студент"), ("Teacher", "Учитель"),
            ("Sidekick", "Сайдкик"), ("Vigilante", "Линчеватель"), ("Yakuza", "Якудза / мафиози"), ("Hero", "Герой")]}
    QT = {n: named_ind("QType", n, "QuirkType", n, r_) for n, r_ in
          [("Emitter", "Излучение"), ("Mutant", "Мутация"), ("Transformation", "Трансформация"), ("Support", "Вспомогательный"),
           ("Destructive", "Разрушение"), ("Influence", "Воздействие"), ("Control", "Управление")]}
    QR = {n: named_ind("QRange", n, "QuirkRange", n) for n in ["Contact", "Close", "Medium", "Long", "Varies"]}
    org_iri = {}; occ_extra = {}
    en_org_names = set()
    for r in recs["en_characters"]:
        for key in ("affiliation", "teams"):
            for v in r["fields"].get(key, []):
                for l in v["links"]:
                    if l["kind"] is None: en_org_names.add(l["target"])
    def get_org(name_text, lang, klass="Organization"):
        name = strip_paren_former(name_text)
        if name.lower() in SKIP_TEXT: return None
        key = (klass, lang, name)
        if lang == "ru" and name in ORG_RU2EN and ORG_RU2EN[name] in en_org_names:
            key = (klass, "en", ORG_RU2EN[name])
            if key not in org_iri:
                org_iri[key] = mk_iri("Org" if klass == "Organization" else "Team", key[2]); g.add((org_iri[key], RDF.type, MHA[klass])); g.add((org_iri[key], RDFS.label, Literal(key[2], "en")))
            g.add((org_iri[key], RDFS.label, Literal(name, "ru"))); return org_iri[key]
        if key not in org_iri:
            org_iri[key] = mk_iri("Org" if klass == "Organization" else "Team", name, ru_only=(lang == "ru"))
            g.add((org_iri[key], RDF.type, MHA[klass])); g.add((org_iri[key], RDFS.label, Literal(name, lang)))
        return org_iri[key]
    def get_occ(text, lang, former):
        canon, extra = norm_occ(text)
        if canon: return OCC[canon]
        if not extra or extra.lower() in SKIP_TEXT: return None
        k = (lang, extra.lower())
        if k not in occ_extra:
            occ_extra[k] = mk_iri("Occ", extra, ru_only=(lang == "ru")); g.add((occ_extra[k], RDF.type, MHA.Occupation)); g.add((occ_extra[k], RDFS.label, Literal(extra, lang)))
        return occ_extra[k]

    def common(rec, lang, iri):
        g.add((iri, MHA["wikiUrlEn" if lang == "en" else "wikiUrlRu"], Literal(rec["url"], datatype=XSD.anyURI)))
        lead = section(rec, {"_lead"})
        if lead: g.add((iri, RDFS.comment, Literal(clip(lead), lang)))
    def debut(rec, iri):
        for key, prop in (("debut", "debutChapter"), ("debut_anime", "debutEpisode")):
            for m in rec.get("media", {}).get(key, []):
                if m.get("series") is None and m.get("number") is not None:
                    g.add((iri, MHA[prop], Literal(int(m["number"]), datatype=XSD.integer))); break

    stats = collections.Counter()
    # ---------------------------------------------------------- персонажи
    for lang in ("en", "ru"):
        for r in recs[f"{lang}_characters"]:
            iri = rec_iri("characters", lang, r)
            if iri is None: continue
            common(r, lang, iri); debut(r, iri)
            f = r["fields"]
            for v in f.get("alias", []):
                if v["text"].lower() not in SKIP_TEXT: g.add((iri, MHA.alias, Literal(v["text"], lang)))
            for key, prop in (("fighting_style", "fightingStyle"), ("birthplace", "birthplace")):
                for v in f.get(key, []):
                    if v["text"].lower() not in SKIP_TEXT: g.add((iri, MHA[prop], Literal(v["text"], lang)))
            for v in f.get("status", []):
                for n in norm_status(v["text"]): g.add((iri, MHA.hasStatus, S[n])); stats["status"] += 1
            for v in f.get("occupation", []):
                former = v["former"] or bool(FORMER_RE.search(v["text"]))
                o = get_occ(v["text"], lang, former)
                if o: g.add((iri, MHA["hadOccupation" if former else "hasOccupation"], o)); stats["occupation"] += 1
            for key, klass in (("affiliation", "Organization"), ("teams", "Team")):
                for v in f.get(key, []):
                    links = [l for l in v["links"] if l["kind"] is None]
                    names = [l["target"] for l in links] or ([] if v["links"] else [v["text"]])
                    for nm in names:
                        o = get_org(nm, lang, klass)
                        if not o: continue
                        if v["former"] or FORMER_RE.search(v["text"]): g.add((iri, MHA.wasMemberOf, o))
                        else: g.add((iri, MHA["memberOfTeam" if klass == "Team" else "memberOf"], o))
                        stats[key] += 1
            for v in f.get("quirks", []):
                for l in v["links"]:
                    if l["kind"] == "quirks":
                        q = res("quirks", lang, l["target"])
                        if q:
                            g.add((iri, MHA["formerlyPossessedQuirk" if v["former"] else "possessesQuirk"], q)); stats["char_quirk"] += 1
            for v in f.get("family", []):
                for l in v["links"]:
                    if l["kind"] == "characters":
                        o = res("characters", lang, l["target"])
                        if o and o != iri: g.add((iri, MHA.hasRelative, o)); stats["family"] += 1

    # ---------------------------------------------------------- причуды
    for lang in ("en", "ru"):
        for r in recs[f"{lang}_quirks"]:
            iri = rec_iri("quirks", lang, r)
            if iri is None: continue
            common(r, lang, iri); debut(r, iri)
            desc = section(r, {"Description", "Описание"})
            if desc and not any(g.objects(iri, RDFS.comment)): g.add((iri, RDFS.comment, Literal(clip(desc), lang)))
            for v in r["fields"].get("quirk_type", []):
                for n in norm_first(QTYPE, v["text"]): g.add((iri, MHA.hasQuirkType, QT[n])); stats["qtype"] += 1
            for v in r["fields"].get("range", []):
                for n in norm_first(QRANGE, v["text"])[:1]: g.add((iri, MHA.hasQuirkRange, QR[n])); stats["qrange"] += 1
            for v in r["fields"].get("users", []):
                for l in v["links"]:
                    if l["kind"] == "characters":
                        u = res("characters", lang, l["target"])
                        if u: g.add((u, MHA["formerlyPossessedQuirk" if v["former"] else "possessesQuirk"], iri)); stats["quirk_user"] += 1
            w = section(r, {"Weaknesses", "Weaknessess", "Weakness", "Слабые стороны", "Недостатки", "Слабости"})
            if w: g.add((iri, MHA.weaknessText, Literal(clip(w, 1500), lang))); stats["weakness"] += 1

    # ---------------------------------------------------------- арки/саги
    arc_ranges = collections.defaultdict(lambda: {"ch": [], "ep": []})
    for lang in ("en", "ru"):
        for r in recs[f"{lang}_arcs"]:
            iri = rec_iri("arcs", lang, r)
            if iri is None: continue
            common(r, lang, iri)
            for key, tgt in (("chapters", "ch"), ("episodes", "ep")):
                arc_ranges[iri][tgt] += [int(m["number"]) for m in r.get("media", {}).get(key, []) if m.get("series") is None and m.get("number") is not None]
            if lang == "en":
                for v in r["fields"].get("saga", []):
                    for l in v["links"]:
                        s = res("arcs", "en", l["target"])
                        if s: g.add((iri, MHA.partOfSaga, s))
            for key, prop in (("next", "nextStoryUnit"), ("previous", "previousStoryUnit")):
                for v in r["fields"].get(key, []):
                    for l in v["links"]:
                        o = res("arcs", lang, l["target"])
                        if o: g.add((iri, MHA[prop], o))
    for iri, rg in arc_ranges.items():
        if (iri, RDF.type, MHA.StoryArc) not in g: continue
        if rg["ch"]: g.add((iri, MHA.firstChapter, Literal(min(rg["ch"]), datatype=XSD.integer))); g.add((iri, MHA.lastChapter, Literal(max(rg["ch"]), datatype=XSD.integer)))
        if rg["ep"]: g.add((iri, MHA.firstEpisode, Literal(min(rg["ep"]), datatype=XSD.integer))); g.add((iri, MHA.lastEpisode, Literal(max(rg["ep"]), datatype=XSD.integer)))
    for ch in set(g.subjects(RDF.type, MHA.Character)):
        for n in g.objects(ch, MHA.debutChapter):
            for arc, rg in arc_ranges.items():
                if rg["ch"] and min(rg["ch"]) <= int(n) <= max(rg["ch"]) and (arc, RDF.type, MHA.StoryArc) in g:
                    g.add((ch, MHA.debutArc, arc)); stats["debutArc"] += 1; break

    # ---------------------------------------------------------- сражения
    def winners(r, sides):
        txt = " ".join(v["text"] for v in r["fields"].get("outcome", [])).strip()
        if not txt: return set()
        m = re.match(r"(?P<who>.+?)\s+(?:is|are|was|were)?\s*(?:victori\w*|wins?|won)\b", txt, re.I)
        m2 = re.match(r"(?P<who>.+?)\s+(?:is|are|was|were)\s+defeated", txt, re.I)
        who = (m or m2)
        if not who: return set()
        w = who.group("who").lower()
        hit = None
        for side, names in sides.items():
            if any(n and (n.lower() in w or w in n.lower()) for n in names): hit = side
        if hit is None: return set()
        side_w = hit if m else (2 if hit == 1 else 1)
        return {side_w}
    for lang in ("en", "ru"):
        for r in recs[f"{lang}_battles"]:
            iri = rec_iri("battles", lang, r)
            if iri is None: continue
            common(r, lang, iri)
            f = r["fields"]
            for key, prop in (("outcome", "battleOutcome"), ("place", "battlePlace")):
                for v in f.get(key, []): g.add((iri, MHA[prop], Literal(v["text"], lang)))
            sides = {1: set(), 2: set()}; members = {1: set(), 2: set()}
            for s in (1, 2):
                for v in f.get(f"side{s}", []):
                    sides[s].add(v["text"])
                    for l in v["links"]:
                        if l["kind"] == "characters":
                            c = res("characters", lang, l["target"]);
                            if c: members[s].add(c)
            for p in r.get("participants", []) or []:
                sides[p["side"]].add(p["text"])
                for l in p["links"]:
                    if l["kind"] == "characters":
                        c = res("characters", lang, l["target"])
                        if c: members[p["side"]].add(c)
            for s in (1, 2):
                for c in members[s]:
                    g.add((c, MHA[f"participatesOnSide{s}"], iri)); stats["participation"] += 1
            for s in winners(r, sides):
                for c in members[s]: g.add((c, MHA.wonBattle, iri)); stats["won"] += 1
            for v in f.get("arc", []):
                for l in v["links"]:
                    a = res("arcs", lang, l["target"])
                    if a and (a, RDF.type, MHA.StoryArc) in g: g.add((iri, MHA.occursInArc, a)); stats["battle_arc"] += 1
            for key, prop in (("next", "nextBattle"), ("previous", "previousBattle"), ("concurrent", "concurrentWith")):
                for v in f.get(key, []):
                    for l in v["links"]:
                        b = res("battles", lang, l["target"])
                        if b and b != iri: g.add((iri, MHA[prop], b))

    # ---------------------------------------------------------- определяемые классы (иерархию выводит рассуждатель)
    def definedm(name, parents, restrictions, ru=None, comment=None):
        parents = [parents] if isinstance(parents, str) else parents
        restrictions = restrictions if isinstance(restrictions, list) else [restrictions]
        c = cls(name, None, name, ru, comment)
        for pn in parents: g.add((c, RDFS.subClassOf, MHA[pn]))
        i = BNode(); Collection(g, i, [MHA[x] for x in parents] + restrictions); eq = BNode()
        g.add((eq, RDF.type, OWL.Class)); g.add((eq, OWL.intersectionOf, i)); g.add((c, OWL.equivalentClass, eq))
    q_less = iri_of.get(("quirks", "en", "Quirkless"))
    for nm, occ, ru in [("ProHero","ProHero","Профессиональный герой"),("VillainCharacter","Villain","Злодей"),("StudentCharacter","Student","Студент"),
                        ("TeacherCharacter","Teacher","Учитель"),("VigilanteCharacter","Vigilante","Линчеватель")]:
        definedm(nm, "Character", restr_value("hasOccupation", OCC[occ]), ru)
    definedm("FormerVillain", "Character", restr_value("hadOccupation", OCC["Villain"]), "Бывший злодей")
    definedm("AliveCharacter", "Character", restr_value("hasStatus", S["Alive"]), "Живой персонаж")
    definedm("DeceasedCharacter", "Character", restr_value("hasStatus", S["Deceased"]), "Погибший персонаж")
    if q_less: definedm("QuirklessCharacter", "Character", restr_value("possessesQuirk", q_less), "Безпричудный")
    definedm("QuirkUser", "Character", restr_some("possessesQuirk", MHA.Quirk), "Обладатель причуды")
    definedm("MultiQuirkCharacter", "QuirkUser", restr_min("possessesQuirk", 2, MHA.Quirk), "Обладатель нескольких причуд")
    for t, ru in [("Emitter", "Эмиссии"), ("Mutant", "Мутации"), ("Transformation", "Трансформации")]:
        definedm(f"{t}User", "QuirkUser", restr_value("usesQuirkType", QT[t]), f"Пользователь причуды типа {ru}")
    definedm("EmitterProHero", ["ProHero", "EmitterUser"], [], "Про-герой с причудой-эмиссией")
    definedm("MutantVillain", ["VillainCharacter", "MutantUser"], [], "Злодей-мутант")
    definedm("TransformationVillain", ["VillainCharacter", "TransformationUser"], [], "Злодей-трансформер")
    definedm("BattleParticipant", "Character", restr_some("participatesIn", MHA.Battle), "Участник сражений")
    definedm("BattleWinner", "BattleParticipant", restr_some("wonBattle", MHA.Battle), "Победитель сражений")
    definedm("DecidedBattle", "Battle", restr_some("hasParticipant", MHA.BattleWinner), "Сражение с известным победителем")
    for t in ["Emitter", "Mutant", "Transformation"]:
        definedm(f"{t}Quirk", "Quirk", restr_value("hasQuirkType", QT[t]), f"Причуда типа {t}")
    for rn in ["Contact", "Close", "Medium", "Long"]:
        definedm(f"{rn}RangeEmitterQuirk", "EmitterQuirk", restr_value("hasQuirkRange", QR[rn]), f"Эмиссия, дальность {rn}")
    definedm("QuirkWithWeakness", "Quirk", restr_some("weaknessText", RDFS.Literal), "Причуда с описанными слабостями")
    cls("Defector", "Character", "Defector", "Перебежчик", "Заполняется правилом R6.")
    cls("RelativeOfVillain", "Character", "Relative of a villain", "Родственник злодея", "Заполняется правилом R7.")

    # ---------------------------------------------------------- SWRL-правила
    def var(n):
        v = URIRef("urn:swrl#" + n); g.add((v, RDF.type, SWRL.Variable)); return v
    def atoms(lst):
        head = RDF.nil
        for a in reversed(lst):
            n = BNode(); g.add((n, RDF.type, SWRL.AtomList)); g.add((n, RDF.first, a)); g.add((n, RDF.rest, head)); head = n
        return head
    def C(c, x):
        a = BNode(); g.add((a, RDF.type, SWRL.ClassAtom)); g.add((a, SWRL.classPredicate, MHA[c])); g.add((a, SWRL.argument1, x)); return a
    def P(p, x, y):
        a = BNode(); g.add((a, RDF.type, SWRL.IndividualPropertyAtom)); g.add((a, SWRL.propertyPredicate, MHA[p]))
        g.add((a, SWRL.argument1, x)); g.add((a, SWRL.argument2, y)); return a
    def DIFF(x, y):
        a = BNode(); g.add((a, RDF.type, SWRL.DifferentIndividualsAtom)); g.add((a, SWRL.argument1, x)); g.add((a, SWRL.argument2, y)); return a
    def rule(name, comment, body, head):
        r = BNode(); g.add((r, RDF.type, SWRL.Imp)); g.add((r, RDFS.label, Literal(name))); g.add((r, RDFS.comment, Literal(comment, "ru")))
        g.add((r, SWRLA.isRuleEnabled, Literal(True))); g.add((r, SWRL.body, atoms(body))); g.add((r, SWRL.head, atoms(head)))
    a, b, c, o1, o2, x, y, w, l = [var(n) for n in "a b c o1 o2 x y w l".split()]
    rule("R1_opponentOf", "Участники противоположных сторон одного сражения — противники.",
         [P("participatesOnSide1", a, b), P("participatesOnSide2", c, b)], [P("opponentOf", a, c)])
    rule("R4_defeated", "Победитель сражения победил каждого своего противника из этого сражения.",
         [P("wonBattle", w, b), P("participatesIn", l, b), P("opponentOf", w, l)], [P("defeated", w, l)])
    rule("R5_hostileOrgs", "Организации, члены которых сражались друг против друга, враждебны.",
         [P("memberOf", x, o1), P("memberOf", y, o2), P("opponentOf", x, y), DIFF(o1, o2)], [P("hostileTo", o1, o2)])
    rule("R6_defector", "Состоял в организации, а теперь состоит в организации, враждебной прежней — перебежчик.",
         [P("wasMemberOf", x, o1), P("memberOf", x, o2), P("hostileTo", o1, o2)], [C("Defector", x)])
    rule("R7_relativeOfVillain", "Родственник персонажа-злодея.",
         [P("hasRelative", a, b), C("VillainCharacter", b)], [C("RelativeOfVillain", a)])

    # ---------------------------------------------------------- UNA: AllDifferent (нужен для min-кардинальности и DIFF-атомов)
    for klass in ["Quirk", "Organization"]:
        members = sorted(set(g.subjects(RDF.type, MHA[klass])) | (set(g.subjects(RDF.type, MHA.Team)) if klass == "Organization" else set())
                         | (set(g.subjects(RDF.type, MHA.StoryArc)) | set(g.subjects(RDF.type, MHA.Saga)) if klass == "StoryUnit" else set()))
        members = [m for m in members if isinstance(m, URIRef)]
        ad = BNode(); lst = BNode(); Collection(g, lst, members)
        g.add((ad, RDF.type, OWL.AllDifferent)); g.add((ad, OWL.distinctMembers, lst))

    class_set = set(g.subjects(RDF.type, OWL.Class))
    for sub in set(g.subjects(RDF.type, None)):
        if isinstance(sub, URIRef) and str(sub).startswith(BASE + "#") and sub not in class_set \
           and (sub, RDF.type, OWL.ObjectProperty) not in g and (sub, RDF.type, OWL.DatatypeProperty) not in g:
            g.add((sub, RDF.type, OWL.NamedIndividual))
    g.serialize(out_owl, format="xml"); g.serialize(out_ttl, format="turtle")
    print("triples:", len(g))
    for k in ["Character", "Quirk", "Battle", "StoryArc", "Saga", "Organization", "Team", "Occupation"]:
        print(f"  {k:13s}", len(set(g.subjects(RDF.type, MHA[k]))))
    print("  stats:", dict(stats))

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="./data", help="папка с *.json")
    ap.add_argument("--out", default="./mha.owl")
    a = ap.parse_args()
    build(a.data, a.out, str(Path(a.out).with_suffix(".ttl")))