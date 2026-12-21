"""Сверка выгрузки UFCStats (GitHub-зеркало) с независимым источником — Википедией.

1) Список турниров: название и дата из data/processed/events.csv
   против таблицы «Past events» статьи «List of UFC events».
2) Результаты боёв: для случайной выборки турниров победитель и проигравший из
   data/processed/fights.csv против таблицы {{MMAevent bout}} в статье о турнире.

Результат пишется в data/verification/.
    python scripts/verify_sources.py [число_турниров_в_выборке]
"""

import difflib
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "verification"
API = "https://en.wikipedia.org/w/api.php"
HEADERS = {"User-Agent": "ufc-kg-student-project/0.1 (ITMO coursework)"}
MONTHS = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}


def wikitext(title):
    """Викитекст статьи; ответы кэшируются в data/verification/wiki_cache, чтобы перезапуск не качал заново."""
    cache = OUT / "wiki_cache" / (re.sub(r"[^\w.-]", "_", title) + ".json")
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf8"))["text"]
    for attempt in range(6):
        try:
            r = requests.get(API, params={"action": "parse", "page": title, "prop": "wikitext",
                                          "redirects": 1, "format": "json"}, headers=HEADERS, timeout=30)
            if r.ok and r.headers.get("content-type", "").startswith("application/json"):
                d = r.json()
                text = d["parse"]["wikitext"]["*"] if "parse" in d else None
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_text(json.dumps({"title": title, "text": text}, ensure_ascii=False), encoding="utf8")
                return text
        except requests.RequestException:
            pass  # обрыв соединения или таймаут — повторяем
        time.sleep(5 * (attempt + 1))  # ограничение частоты запросов Википедии
    raise RuntimeError(f"Википедия не ответила для {title}")


def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(jr|sr|ii|iii)\b", " ", re.sub(r"[^a-z ]", " ", s))
    return " ".join(s.split())


def unlink(s):
    """[[A|B]] -> B, [[A]] -> A, убрать шаблоны и сноски."""
    s = re.sub(r"<ref[^>]*/>|<ref.*?</ref>", "", s, flags=re.S)
    s = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    return s.strip(" '\"")


def wiki_events():
    w = wikitext("List_of_UFC_events")
    past = w[w.find("==Past events=="):]
    past = past[: past.find("\n|}")]
    rows = []
    for row in past.split("\n|-")[1:]:
        cells = [re.sub(r"^\s*rowspan=\d+\s*\|?", "", c).strip() for c in row.split("\n|")[1:]]
        if len(cells) < 3 or not cells[0].isdigit():
            continue
        link = re.search(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]", cells[1])
        date = re.search(r"\{\{dts\|(\d{4})\|(\w+)\|(\d+)", cells[2])
        if not link or not date:
            continue
        y, mon, d = date.groups()
        mon_i = MONTHS.get(mon[:3]) if not mon.isdigit() else int(mon)
        rows.append({"wiki_num": int(cells[0]), "wiki_page": link[1], "wiki_name": link[2] or link[1],
                     "wiki_date": f"{y}-{mon_i:02d}-{int(d):02d}"})
    return pd.DataFrame(rows)


def event_number(name):
    m = re.match(r"UFC (\d+(?:\.\d)?)\b", name)
    return m[1] if m else None


def tokens(name):
    return set(norm(re.sub(r"\bvs\b\.?", " ", name)).split()) - {"ufc", "fight", "night", "on", "the"}


def check_events(events, wiki):
    """Сопоставление турниров: дата ±1 день (Википедия даёт местную дату, UFCStats — американскую)
    и совпадение номера («UFC 2» = «UFC 2: No Way Out») или большинства слов названия."""
    ev = events.dropna(subset=["date"]).copy()
    ev["d"] = pd.to_datetime(ev.date)
    wiki = wiki.copy()
    wiki["d"] = pd.to_datetime(wiki.wiki_date)
    used, rows = set(), []
    for _, e in ev.iterrows():
        best, best_score = None, 0
        for i, w in wiki[(wiki.d - e.d).abs() <= pd.Timedelta(days=1)].iterrows():
            if i in used:
                continue
            ne, nw = event_number(e["name"]), event_number(w.wiki_name)
            a, b = tokens(e["name"]), tokens(w.wiki_name)
            score = 1.0 if ne and ne == nw else len(a & b) / max(1, len(a | b))
            if score > best_score:
                best, best_score = i, score
        if best is not None and best_score >= 0.5:
            used.add(best)
            w = wiki.loc[best]
            rows.append({**e.drop("d").to_dict(), "wiki_name": w.wiki_name, "wiki_page": w.wiki_page,
                         "wiki_date": w.wiki_date, "date_shift_days": int((w.d - e.d).days),
                         "same_name": norm(e["name"]) == norm(w.wiki_name)})
        else:
            rows.append({**e.drop("d").to_dict(), "wiki_name": None})
    m = pd.DataFrame(rows)
    only_wiki = wiki.drop(index=list(used))[["wiki_name", "wiki_date"]]
    return m, only_wiki


def template_params(body):
    """Разбить параметры шаблона по «|» верхнего уровня (не внутри [[...]] и {{...}})."""
    out, depth, cur, i = [], 0, "", 0
    while i < len(body):
        two = body[i:i + 2]
        if two in ("[[", "{{"):
            depth += 1; cur += two; i += 2; continue
        if two in ("]]", "}}"):
            depth -= 1; cur += two; i += 2; continue
        if body[i] == "|" and depth == 0:
            out.append(cur); cur = ""
        else:
            cur += body[i]
        i += 1
    out.append(cur)
    return out


def wiki_bouts(page):
    """Бои из шаблонов {{MMAevent bout|вес|победитель|def.|проигравший|метод|...}}."""
    w = wikitext(page)
    if not w:
        return None
    bouts = []
    for body in re.findall(r"\{\{MMAevent bout\s*((?:[^{}]|\{\{[^{}]*\}\})*)\}\}", w):
        # «(c)», «(UFC champion)» и т.п. после имени не нужны
        cells = [unlink(re.sub(r"\([^()]*\)", "", c)) for c in template_params(body)[1:]]
        if len(cells) >= 4:
            verdict = cells[2].strip().lower().rstrip(".") + "."  # бывает «def» без точки
            bouts.append((norm(cells[1]), verdict, norm(cells[3])))
    return bouts


def same_name(a, b):
    """Строгое совпадение: одинаково без пробелов или тот же набор слов («Choi Doo Ho» = «Dooho Choi»)."""
    na, nb = a.replace(" ", ""), b.replace(" ", "")
    return na == nb or sorted(a.split()) == sorted(b.split()) or sorted(na) == sorted(nb)


def similar_name(a, b):
    """Нестрогое совпадение: общая фамилия или похожее написание («Ozzy Diaz» ~ «Osman Diaz»)."""
    if same_name(a, b):
        return True
    ta, tb = a.split(), b.split()
    if ta and tb and (ta[-1] == tb[-1] or ta[0] == tb[0] and len(ta[0]) > 3):
        return True
    return difflib.SequenceMatcher(None, a.replace(" ", ""), b.replace(" ", "")).ratio() >= 0.75


def check_fights(fights, sample):
    rows = []
    for _, e in sample.iterrows():
        bouts = wiki_bouts(e.wiki_page)
        time.sleep(0.5)
        if bouts is None:
            rows.append({"event": e["name"], "status": "нет статьи"})
            continue
        f = fights[fights.event_id == e.event_id]
        for _, x in f.iterrows():
            a, b = norm(x.fighter_a), norm(x.fighter_b)
            if x.outcome == "Win":
                win = a if x.winner_id == x.fighter_a_id else b
                lose = b if win == a else a
            status = "бой не найден в Википедии"
            for eq, tag in ((same_name, ""), (similar_name, " (имя записано иначе)")):
                match = [t for t in bouts if eq(t[0], a) and eq(t[2], b) or eq(t[0], b) and eq(t[2], a)]
                if not match:
                    continue
                # одна и та же пара могла драться дважды за вечер (ранние турниры) — достаточно одного совпадения
                if x.outcome == "Win":
                    ok = any(v == "def." and eq(w, win) and eq(l, lose) for w, v, l in match)
                else:
                    ok = any(v != "def." for _, v, _ in match)
                status = ("совпадает" if ok else "расхождение") + tag
                break
            rows.append({"event": e["name"], "date": e.date, "bout": f"{x.fighter_a} vs. {x.fighter_b}",
                         "outcome": x.outcome, "status": status})
    return pd.DataFrame(rows)


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    OUT.mkdir(parents=True, exist_ok=True)
    events = pd.read_csv(ROOT / "data" / "processed" / "events.csv")
    fights = pd.read_csv(ROOT / "data" / "processed" / "fights.csv")

    wiki = wiki_events()
    m, only_wiki = check_events(events, wiki)
    matched = m[m.wiki_name.notna()]
    print(f"Турниры: UFCStats {len(m)}, Википедия {len(wiki)}")
    print(f"  сопоставлено: {len(matched)}  (дата совпала: {(matched.date_shift_days == 0).sum()}, "
          f"сдвиг на 1 день: {(matched.date_shift_days != 0).sum()}; название дословно совпало: {matched.same_name.sum()})")
    print(f"  только в UFCStats: {m.wiki_name.isna().sum()}, только в Википедии: {len(only_wiki)}")
    m.to_csv(OUT / "events_check.csv", index=False)
    only_wiki.to_csv(OUT / "events_only_wikipedia.csv", index=False)

    sample = matched.sample(n=min(n, len(matched)), random_state=42)
    res = check_fights(fights, sample)
    res.to_csv(OUT / "fights_sample_check.csv", index=False)
    print(f"\nБои: выборка {len(sample)} турниров (random_state=42), {len(res)} боёв")
    print(res.status.value_counts().to_string())
    summary = {"events_ufcstats": len(m), "events_wikipedia": len(wiki), "events_matched": len(matched),
               "events_date_shift_1_day": int((matched.date_shift_days != 0).sum()),
               "events_only_ufcstats": int(m.wiki_name.isna().sum()), "events_only_wikipedia": len(only_wiki),
               "fight_sample_events": len(sample), "fight_checks": res.status.value_counts().to_dict()}
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
