"""Проверка демо-онтологии резонером HermiT (через owlready2, нужна Java).

В ontology/ufc-ontology-demo.owl записаны только факты о боях (победитель, проигравший,
тип боя). Проверяем, что
  1) онтология непротиворечива;
  2) резонер сам выводит «победил» и класс «Чемпион», и они совпадают с датасетом;
  3) по выведенным фактам отвечаются три вопроса из презентации.
"""

from pathlib import Path

import pandas as pd
from owlready2 import World, sync_reasoner

ROOT = Path(__file__).resolve().parent.parent
UFC = "http://ufc-kg.org/ontology#"


def main():
    world = World()
    world.get_ontology((ROOT / "ontology" / "ufc-ontology-demo.owl").as_uri()).load()
    U = lambda name: world[UFC + name]
    ru = lambda x: str(next(l for l in x.label if getattr(l, "lang", None) == "ru"))
    names = lambda xs: sorted(ru(x) for x in xs)

    fighters = list(U("Боец").instances())
    asserted_defeated = sum(len(getattr(f, "победил")) for f in fighters)
    with world:
        sync_reasoner(world, infer_property_values=True, debug=0)
    print(f"1) онтология непротиворечива ✔  (бойцов {len(fighters)}, "
          f"утверждений «победил» до вывода: {asserted_defeated})")

    # --- сверка выводов резонера с датасетом
    en = {str(next(l for l in f.label if getattr(l, "lang", None) == "en")): f for f in fighters}
    df = pd.read_csv(ROOT / "data" / "processed" / "fighters.csv", dtype=str)
    ids = dict(zip(df.name, df.fighter_id))
    by_id = {ids[n]: f for n, f in en.items()}
    en_of = {f: n for n, f in en.items()}
    fights = pd.read_csv(ROOT / "data" / "processed" / "fights.csv", dtype=str)
    sub = fights[fights.winner_id.isin(by_id) & fights.loser_id.isin(by_id)]
    expected = {(by_id[w], by_id[l]) for w, l in zip(sub.winner_id, sub.loser_id)}
    inferred = {(a, b) for a in fighters for b in getattr(a, "победил")}
    print(f"2) «победил» выведено резонером: {len(inferred)} пар, по датасету: {len(expected)}, "
          f"совпадают: {inferred == expected}")
    champs = set(U("Чемпион").instances())
    exp_champs = {by_id[w] for w in sub[sub.title_fight == "undisputed"].winner_id}
    print(f"   «Чемпион» выведено: {len(champs)}, по датасету: {len(exp_champs)}, совпадают: {champs == exp_champs}")
    print("   Чемпионы:", ", ".join(names(champs)))
    print("   Временные чемпионы:", ", ".join(names(U("ВременныйЧемпион").instances())))
    beat_champ = list(U("ПобедительЧемпиона").instances())
    print("   Победители чемпиона:", ", ".join(names(beat_champ)))

    # --- вопросы из презентации
    print("\nВопрос 1. Кого победили те, кто победил чемпиона?")
    victims = {v for w in beat_champ for v in getattr(w, "победил")}
    print("  ", ", ".join(names(victims)))

    print("\nВопрос 2. Как связаны бойцы, которые никогда не дрались?")
    for a, b in (("Хабиб_Нурмагомедов", "Нейт_Диас"), ("Ислам_Махачев", "Конор_Макгрегор")):
        A, B = U(a), U(b)
        met = ((fights.fighter_a_id == ids[en_of[A]]) & (fights.fighter_b_id == ids[en_of[B]])
               | (fights.fighter_a_id == ids[en_of[B]]) & (fights.fighter_b_id == ids[en_of[A]])).any()
        chain = B in getattr(A, "INDIRECT_цепочкаПобедДо")
        print(f"   {ru(A)} → {ru(B)}: дрались — {'да' if met else 'нет'}, цепочка побед — {'есть' if chain else 'нет'}")

    print("\nВопрос 3. Есть ли круги побед (боец достижим из самого себя по цепочке)?")
    in_cycle = [f for f in fighters if f in getattr(f, "INDIRECT_цепочкаПобедДо")]
    print(f"   в круге побед {len(in_cycle)} из {len(fighters)}:", ", ".join(names(in_cycle)))

    ev = U("Турнир_UFC_229")
    print(f"\nДоп.: страна проведения UFC 229 выведена по цепочке местоПроведения ∘ вСтране: "
          f"{names(getattr(ev, 'странаПроведения'))}")
    assert inferred == expected and champs == exp_champs


if __name__ == "__main__":
    main()
