#!/usr/bin/env python3
"""
Выполняет SPARQL-запросы (queries.sparql) над заполненной онтологией
(Tank_Blitz_Ontology_filled.ttl) с помощью rdflib и сохраняет результаты в results.md.
"""

import os
import re
from rdflib import Graph, Namespace

BASE = "http://www.semanticweb.org/hp/ontologies/2026/10/Tank_Blitz_Ontology#"
TB = Namespace(BASE)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FILLED = os.path.join(BASE_DIR, "ontology", "Tank_Blitz_Ontology_filled.ttl")
QUERIES_FILE = os.path.join(BASE_DIR, "queries.sparql")
RESULTS_FILE = os.path.join(BASE_DIR, "output", "results.md")

# Примерные танки для параметризованных запросов (из TanksData/tanks.json)
TANK_A = "china-Ch44_114_SP2"   # «114 SP2», schwere, 10 ур.
TANK_B = "china-Ch52_WZ_122_6_F3"  # «116-F3», schwere, 10 ур.
MY_TANK = TANK_A  # «мой любимый танк» для Q10


PREFIXES = (
    "PREFIX tb: <http://www.semanticweb.org/hp/ontologies/2026/10/Tank_Blitz_Ontology#> "
    "PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> "
    "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> "
)


def load_queries(path):
    """Разбивает queries.sparql на именованные блоки, начинающиеся с '-- Qn. <заголовок>'.
    Строки-комментарии '-- ...' внутри блоков удаляются (не являются валидным SPARQL)."""
    text = open(path, encoding="utf-8").read()
    blocks = re.split(r"\n(?=-- Q\d+\.)", text)
    queries = {}
    for block in blocks[1:]:
        lines = block.split("\n")
        m = re.match(r"-- (Q\d+)\.\s*(.*)", lines[0])
        if not m:
            continue  # не запросы Qn (разделители блоков, вспомогательный запрос и т. п.)
        num, title = m.group(1), m.group(2).strip()
        # тело запроса — строки между заголовочными комментариями "-- ..." и первой
        # строкой-разделителем ("====="), следующим "-- Qn." или любым "-- " комментарием.
        body_lines = []
        started = False
        for ln in lines[1:]:
            if not started:
                if ln.strip() == "" or ln.lstrip().startswith("--"):
                    continue
                started = True
            if (
                ln.lstrip().startswith("=")
                or re.match(r"-- Q\d+\.", ln)
                or ln.lstrip().startswith("--")
            ):
                break
            body_lines.append(ln)
        body = "\n".join(body_lines).strip()
        queries[num] = (title, PREFIXES + body)
    return queries


def ask(g, query, bindings):
    res = g.query(query, initBindings=bindings)
    return bool(res)


def select(g, query, bindings):
    res = g.query(query, initBindings=bindings)
    return [tuple(str(x) for x in row) for row in res]


def frag(iri):
    """Последняя часть IRI для компактного вывода."""
    return iri.rsplit("#", 1)[-1] if "#" in iri else iri


def main():
    g = Graph()
    g.parse(FILLED, format="turtle")
    print(f"Загружена заполненная онтология: {len(g)} триплет")

    queries = load_queries(QUERIES_FILE)
    lines = [
        "# Результаты выполнения SPARQL-запросов",
        "",
        f"Источник данных: `TanksData/tanks.json` (720 танков).",
        f"Онтология: `Tank_Blitz_Ontology_filled.ttl` ({len(g)} триплет).",
        f"Примерные танки: A = {frag(TB[TANK_A])}, B = {frag(TB[TANK_B])}.",
        "",
    ]

    # ---------- Блок 1 ----------
    bindings_ab = {"tankA": TB[TANK_A], "tankB": TB[TANK_B]}

    q1 = ask(g, queries["Q1"][1], bindings_ab)
    lines.append(f"## Q1: Может ли {frag(TB[TANK_A])} пробить уязвимую точку {frag(TB[TANK_B])}?")
    lines.append("")
    lines.append(f"**Ответ: {'Да' if q1 else 'Нет'}**")
    lines.append("")

    q2 = select(g, queries["Q2"][1], bindings_ab)
    lines.append(f"## Q2: Урон {frag(TB[TANK_A])} по {frag(TB[TANK_B])} за один выстрел")
    lines.append("")
    if q2:
        dmg, pen, thick = q2[0]
        lines.append(f"- damageAP (урон выстрела): **{dmg}**")
        lines.append(f"- penetrationAP орудия А: {pen} мм")
        lines.append(f"- броня уязвимой зоны Б: {thick} мм")
    else:
        lines.append("Пробития нет — урон за выстрел равен 0.")
    lines.append("")

    q3 = None
    try:
        q3 = select(g, queries["Q3"][1], bindings_ab)
    except Exception:
        # SPARQL 1.1 ceil() может не поддерживаться этой версией rdflib — считаем в Python
        raw = select(
            g,
            PREFIXES
            + """
            SELECT ?hp ?damageAP ?reloadTime WHERE {
              ?tankA tb:hasGun ?gunA . ?gunA tb:damageAP ?damageAP ;
                     tb:reloadTime ?reloadTime .
              ?tankB tb:hitPoints ?hp .
              ?gunA tb:penetrationAP ?penA .
              ?tankB tb:hasArmor ?armorB . ?armorB tb:thickness ?thickB .
              FILTER (?penA >= ?thickB)
            }
            """,
            bindings_ab,
        )
        if raw:
            hp, dmg, rld = map(float, raw[0])
            import math
            shots = math.ceil(hp / dmg)
            q3 = [(str(hp), str(dmg), str(rld), str(shots), str(shots * rld))]
    lines.append(f"## Q3: Время уничтожения {frag(TB[TANK_B])} танком {frag(TB[TANK_A])}")
    lines.append("")
    if q3:
        hp, dmg, rld, shots, tsec = q3[0]
        lines.append(f"- hitPoints жертвы: {hp} HP")
        lines.append(f"- damageAP атакующего: {dmg} урона/выстрел")
        lines.append(f"- reloadTime атакующего: {rld} с")
        lines.append(f"- требуется выстрелов: {shots}")
        lines.append(f"- время до уничтожения: **{tsec} секунд** (shots × reload, первый выстрел через перезарядку)")
    else:
        lines.append("Пробития нет —坦к не сможет уничтожить противника.")
    lines.append("")

    # ---------- Блок 2 ----------
    q4 = ask(g, queries["Q4"][1], bindings_ab)
    lines.append(f"## Q4: Сможет ли {frag(TB[TANK_A])} закрутить {frag(TB[TANK_B])}?")
    lines.append("")
    lines.append(f"**Ответ: {'Да' if q4 else 'Нет'}** (hullTraverseSpeed А > hullTraverseSpeed Б + turretTraverseSpeed Б)")
    lines.append("")

    q5 = select(g, queries["Q5"][1], {})
    lines.append("## Q5: Танк с самой высокой скоростью поворота башни")
    lines.append("")
    if q5:
        iri, name, speed = q5[0]
        lines.append(f"- **{name}** (`{frag(iri)}`): {speed} град/с")
    lines.append("")

    q6 = ask(g, queries["Q6"][1], bindings_ab)
    lines.append(f"## Q6: Сможет ли {frag(TB[TANK_A])} догнать отступающего {frag(TB[TANK_B])}?")
    lines.append("")
    lines.append(f"**Ответ: {'Да' if q6 else 'Нет'}** (topSpeedForward А > topSpeedBackward Б)")
    lines.append("")

    # ---------- Блок 3 ----------
    q7 = select(g, queries["Q7"][1], {"victim": TB[TANK_B]})
    lines.append(f"## Q7: «Хищники» {frag(TB[TANK_B])} (могут пробить его уязвимую точку)")
    lines.append("")
    if q7:
        for iri, name in q7:
            lines.append(f"- {name} (`{frag(iri)}`)")
        lines.append(f"\nВсего хищников: {len(q7)}")
    else:
        lines.append("(нет)")
    lines.append("")

    q8 = select(g, queries["Q8"][1], {})
    lines.append("## Q8: Топ-10 танков по исходящей степени (canPenetrate + canOutturn)")
    lines.append("")
    if q8:
        lines.append("| Танк | Ключ | Исходящих связей |")
        lines.append("|------|------|------------------|")
        for iri, name, deg in q8:
            lines.append(f"| {name} | `{frag(iri)}` | {deg} |")
    lines.append("")

    q9 = select(g, queries["Q9"][1], {})
    lines.append("## Q9: «Самый крутой танк» (топ-10 по количеству танков, которым он угрожает — isThreatTo)")
    lines.append("")
    if q9:
        lines.append("| Танк | Ключ | Превосходит танков |")
        lines.append("|------|------|--------------------|")
        for iri, name, cnt in q9:
            lines.append(f"| {name} | `{frag(iri)}` | {cnt} |")
    lines.append("")

    q10 = select(g, queries["Q10"][1], {"me": TB[MY_TANK]})
    lines.append(f"## Q10: Кого стоит бояться {frag(TB[MY_TANK])} (танки, превосходящие его по характеристикам)")
    lines.append("")
    if q10:
        lines.append("| Угрожающий танк | Пробитие (угроза/мой) | Урон (угроза/мой) | HP (угроза/мой) | Скорость вперёд (угроза/мой) |")
        lines.append("|-----------------|-----------------------|-------------------|-----------------|------------------------------|")
        for t_iri, t_name, t_pen, t_dmg, t_hp, t_spd, m_pen, m_dmg, m_hp, m_spd in q10:
            lines.append(
                f"| {t_name} (`{frag(t_iri)}`) | {t_pen}/{m_pen} мм | {t_dmg}/{m_dmg} | {t_hp}/{m_hp} | {t_spd}/{m_spd} км/ч |"
            )
    else:
        lines.append("(нет танков, которые строго доминируют по трём критериям)")
    lines.append("")

    # Карточка любимого tanques
    card = PREFIXES + """
SELECT ?name ?nation ?tier ?hp ?dmg ?pen ?penAPCR ?reload ?spdFwd ?spdBwd
       ?hullRot ?turretSpeed ?armorMin WHERE {
    ?tank rdfs:label ?name ;
          tb:hasNation ?nation ; tb:hasTier ?tier ; tb:hitPoints ?hp ;
          tb:hasGun ?gun ; tb:hasChassis ?ch ; tb:hasArmor ?arm .
    ?gun tb:damageAP ?dmg ; tb:penetrationAP ?pen ; tb:penetrationAPCR ?penAPCR ;
         tb:reloadTime ?reload .
    ?ch tb:topSpeedForward ?spdFwd ; tb:topSpeedBackward ?spdBwd ;
        tb:hullTraverseSpeed ?hullRot .
    ?arm tb:thickness ?armorMin .
    OPTIONAL { ?tank tb:hasTurret ?tur . ?tur tb:turretTraverseSpeed ?turretSpeed . }
    FILTER(?tank = ?tankFilter)
}
"""
    card_rows = select(g, card, {"tankFilter": TB[MY_TANK]})
    lines.append(f"## Карточка «моего танка»: {frag(TB[MY_TANK])}")
    lines.append("")
    if card_rows:
        (name, nation, tier, hp, dmg, pen, pen_apcr, rld, spd_fwd, spd_bwd,
         hull_rot, tur_spd, arm_min) = card_rows[0]
        lines.append(f"- Название: {name}")
        lines.append(f"- Нация: {nation}, уровень: {tier}")
        lines.append(f"- Прочность: {hp} HP")
        lines.append(f"- Урон (AP): {dmg}, пробитие AP: {pen} мм, APCR: {pen_apcr} мм")
        lines.append(f"- Перезарядка: {rld} с")
        lines.append(f"- Скорость вперёд/назад: {spd_fwd}/{spd_bwd} км/ч")
        lines.append(f"- Поворот корпуса/башни: {hull_rot}" +
                     (f"/{tur_spd} град/с" if tur_spd else "/— град/с"))
        lines.append(f"- Минимальная броня (уязвимая точка): {arm_min} мм")
    lines.append("")

    open(RESULTS_FILE, "w", encoding="utf-8").write("\n".join(lines))
    print(f"Результаты записаны в {RESULTS_FILE}")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
