"""Шаг 4. Загрузка графа в rdflib и выполнение SPARQL-запросов к 7 компетентностным вопросам.

Граф (output/graph.ttl) и онтология (ontology/transfer-kg.ttl) один раз загружаются в rdflib.Graph,
затем в консоли вводится номер вопроса — выполняется его запрос из списка QUERIES и печатается ответ
(полный ответ — в output/results/*.csv). Ключ --all выполняет все запросы и пишет summary.txt.
    python scripts/run_queries.py        python scripts/run_queries.py --all
"""
import csv
import re
import sys
import time

from rdflib import Graph, URIRef

from common import GRAPH_FILE, ONTOLOGY_FILE, OUTPUT_DIR

TOP_ROWS = 10

# Префиксы, общие для всех запросов
PREFIXES = """
PREFIX tkg:  <http://example.org/transfer-kg/ontology#>
PREFIX data: <http://example.org/transfer-kg/data#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
"""

# (имя файла с ответом, компетентностный вопрос, SPARQL-запрос)
QUERIES = [
    (
        "cq1_steady_sellers",
        "1. Какие клубы устойчиво продают игроков конкретной команде?",
        # «Устойчиво»: не меньше 3 переходов в эту команду минимум в 2 разных сезонах.
        # Возвраты из аренды не считаются, аренды показаны отдельной колонкой. Пример: Chelsea.
        """
SELECT ?seller (SAMPLE(?sellerName) AS ?club)
       (COUNT(DISTINCT ?move) AS ?transfers)
       (COUNT(DISTINCT ?season) AS ?seasons)
       (COUNT(DISTINCT ?loan) AS ?loans)
       (SUM(?fee) AS ?totalFeeEur)
WHERE {
  VALUES ?buyer { data:Chelsea_FC_631 }
  VALUES ?type  { tkg:ПлатныйПереход tkg:БесплатныйПереход tkg:ПереходБезСуммы tkg:Аренда }
  ?move a ?type ;
        tkg:вКлуб   ?buyer ;
        tkg:изКлуба ?seller ;
        tkg:вСезоне ?season .
  ?seller rdfs:label ?sellerName .
  FILTER NOT EXISTS { ?seller a tkg:РезервнаяКоманда }
  OPTIONAL { ?move tkg:суммаЕвро ?f }
  BIND (COALESCE(?f, 0) AS ?fee)
  BIND (IF(?type = tkg:Аренда, ?move, ?unbound) AS ?loan)
}
GROUP BY ?seller
HAVING (COUNT(DISTINCT ?move) >= 3 && COUNT(DISTINCT ?season) >= 2)
ORDER BY DESC(?transfers) DESC(?totalFeeEur)
""",
    ),
    (
        "cq2_donor_clubs",
        "2. Какие клубы выступают донорами для ведущих клубов Европы?",
        # Донор: клуб, который продал (постоянный переход, без аренд) не меньше 5 разных игроков
        # в клубы, игравшие в сезоне перехода в лиге топ-5, и сам в том сезоне в топ-5 не играл.
        """
SELECT ?donor (SAMPLE(?donorName) AS ?club) (SAMPLE(?leagueName) AS ?league)
       (COUNT(DISTINCT ?player) AS ?players)
       (COUNT(DISTINCT ?buyer) AS ?topClubs)
       (SUM(?fee) AS ?incomeEur)
WHERE {
  VALUES ?type { tkg:ПлатныйПереход tkg:БесплатныйПереход tkg:ПереходБезСуммы }
  ?move a ?type ;
        tkg:игрокПерехода ?player ;
        tkg:изКлуба       ?donor ;
        tkg:вКлуб         ?buyer ;
        tkg:лигаПолучателя/a tkg:ЛигаТоп5 .
  FILTER NOT EXISTS { ?move tkg:лигаИсточника/a tkg:ЛигаТоп5 }
  FILTER NOT EXISTS { ?donor a tkg:РезервнаяКоманда }
  ?donor rdfs:label ?donorName .
  OPTIONAL { ?move tkg:лигаИсточника/rdfs:label ?leagueName }
  OPTIONAL { ?move tkg:суммаЕвро ?f }
  BIND (COALESCE(?f, 0) AS ?fee)
}
GROUP BY ?donor
HAVING (COUNT(DISTINCT ?player) >= 5)
ORDER BY DESC(?players) DESC(?incomeEur)
LIMIT 25
""",
    ),
    (
        "cq3_player_chain",
        "3. Как выглядит цепочка переходов (перепродаж) одного игрока?",
        # Цепочка обходится путём tkg:следующийПереход* от первого перехода игрока — длина пути
        # заранее неизвестна. Пример: Ромелу Лукаку.
        """
SELECT ?date ?from ?to ?kind ?feeEur
WHERE {
  VALUES ?player { data:Romelu_Lukaku_96341 }
  ?first tkg:игрокПерехода ?player .
  FILTER NOT EXISTS { ?earlier tkg:следующийПереход ?first }
  ?first tkg:следующийПереход* ?move .
  ?move tkg:датаПерехода ?date ; a ?type .
  ?type rdfs:label ?kind .
  OPTIONAL { ?move tkg:изКлуба/rdfs:label ?fromClub }
  ?move tkg:вКлуб/rdfs:label ?to .
  OPTIONAL { ?move tkg:суммаЕвро ?feeEur }
  BIND (COALESCE(?fromClub, "без клуба") AS ?from)
}
ORDER BY ?date
""",
    ),
    (
        "cq4_transit_clubs",
        "4. Через какие клубы идёт путь игрока из периферийной лиги в топ-5?",
        # Периферия — клуб, который в сезоне перехода не играл в высшем дивизионе (tkg:ВысшийДивизион)
        # или про лигу которого ничего не известно. Транзитный клуб — клуб вне топ-5, из которого игрок
        # перешёл в клуб топ-5, а раньше (через любое число шагов, следующийПереход+) пришёл в него из периферии.
        """
SELECT ?transit (SAMPLE(?transitName) AS ?club) (SAMPLE(?leagueName) AS ?league)
       (COUNT(DISTINCT ?player) AS ?players)
       (SAMPLE(?playerName) AS ?example)
WHERE {
  VALUES ?type { tkg:ПлатныйПереход tkg:БесплатныйПереход tkg:ПереходБезСуммы tkg:Аренда }
  ?toTop a ?type ;
         tkg:игрокПерехода ?player ;
         tkg:изКлуба       ?transit ;
         tkg:лигаПолучателя/a tkg:ЛигаТоп5 .
  FILTER NOT EXISTS { ?toTop tkg:лигаИсточника/a tkg:ЛигаТоп5 }
  FILTER NOT EXISTS { ?transit a tkg:РезервнаяКоманда }

  ?arrival tkg:следующийПереход+ ?toTop ;
           tkg:вКлуб   ?transit ;
           tkg:изКлуба ?origin .
  FILTER NOT EXISTS { ?arrival tkg:лигаИсточника/a tkg:ВысшийДивизион }
  FILTER NOT EXISTS { ?origin a tkg:РезервнаяКоманда }

  ?transit rdfs:label ?transitName .
  ?player rdfs:label ?playerName .
  OPTIONAL { ?toTop tkg:лигаИсточника/rdfs:label ?leagueName }
}
GROUP BY ?transit
ORDER BY DESC(?players)
LIMIT 25
""",
    ),
    (
        "cq5_resale_profit",
        "5. Какие клубы больше всего зарабатывают на перепродаже игроков?",
        # Перепродажа: клуб купил игрока (платный переход в клуб), и следующим переходом этого игрока
        # стала платная продажа из этого же клуба. Прибыль = сумма продажи − сумма покупки
        # (убыточные перепродажи тоже считаются). Показываем клубы с тремя и более перепродажами.
        """
SELECT ?club (SAMPLE(?clubName) AS ?name)
       (COUNT(?buy) AS ?resales)
       (SUM(?sellFee - ?buyFee) AS ?profitEur)
       (MAX(?sellFee - ?buyFee) AS ?bestDealEur)
WHERE {
  ?buy a tkg:ПлатныйПереход ;
       tkg:вКлуб ?club ;
       tkg:суммаЕвро ?buyFee ;
       tkg:следующийПереход ?sell .
  ?sell tkg:изКлуба ?club ;
        tkg:суммаЕвро ?sellFee .
  # тип продажи проверяем через FILTER: если написать «?sell a tkg:ПлатныйПереход» рядом с
  # «?buy a tkg:ПлатныйПереход», rdflib переберёт все пары покупок и продаж (~63 млн) и зависнет
  FILTER EXISTS { ?sell a tkg:ПлатныйПереход }
  FILTER NOT EXISTS { ?club a tkg:РезервнаяКоманда }
  ?club rdfs:label ?clubName .
}
GROUP BY ?club
HAVING (COUNT(?buy) >= 3)
ORDER BY DESC(?profitEur)
LIMIT 20
""",
    ),
    (
        "cq6_top5_spending_by_country",
        "6. Из каких стран клубы топ-5 покупают больше всего игроков и сколько на это тратят?",
        # Постоянные переходы (без аренд и возвратов) в клуб, игравший в сезоне перехода в лиге топ-5,
        # из клуба, который в этом сезоне в топ-5 не играл. Страна — страна лиги продавца.
        """
SELECT ?country (SAMPLE(?countryName) AS ?name)
       (COUNT(DISTINCT ?player) AS ?players)
       (SUM(?fee) AS ?spentEur)
       (MAX(?fee) AS ?maxFeeEur)
WHERE {
  {
    # DISTINCT: у клуба в сезоне бывает два турнира одной страны — переход считаем один раз
    SELECT DISTINCT ?move ?country ?countryName ?player ?fee WHERE {
      VALUES ?type { tkg:ПлатныйПереход tkg:БесплатныйПереход tkg:ПереходБезСуммы }
      ?move a ?type ;
            tkg:игрокПерехода ?player ;
            tkg:лигаПолучателя/a tkg:ЛигаТоп5 ;
            tkg:лигаИсточника/tkg:вСтране ?country .
      FILTER NOT EXISTS { ?move tkg:лигаИсточника/a tkg:ЛигаТоп5 }
      FILTER NOT EXISTS { ?move tkg:изКлуба/a tkg:РезервнаяКоманда }
      ?country rdfs:label ?countryName .
      OPTIONAL { ?move tkg:суммаЕвро ?f }
      BIND (COALESCE(?f, 0) AS ?fee)
    }
  }
}
GROUP BY ?country
ORDER BY DESC(?spentEur)
LIMIT 20
""",
    ),
    (
        "cq7_loan_clubs",
        "7. Какие клубы топ-5 чаще всего отдают игроков в аренду и куда — в топ-5 или ниже?",
        # Аренда — не продажа: игрок потом возвращается. Считаются аренды из клуба, который в сезоне
        # аренды играл в лиге топ-5; «внутри топ-5» — если клуб-получатель в этом сезоне тоже в топ-5.
        """
SELECT ?club (SAMPLE(?clubName) AS ?name)
       (COUNT(DISTINCT ?loan) AS ?loans)
       (COUNT(DISTINCT ?player) AS ?players)
       (COUNT(DISTINCT ?insideTop5) AS ?loansInsideTop5)
       (COUNT(DISTINCT ?loan) - COUNT(DISTINCT ?insideTop5) AS ?loansOutsideTop5)
       (COUNT(DISTINCT ?returned) AS ?returnedBack)
WHERE {
  ?loan a tkg:Аренда ;
        tkg:изКлуба ?club ;
        tkg:игрокПерехода ?player ;
        tkg:лигаИсточника/a tkg:ЛигаТоп5 .
  OPTIONAL { ?loan tkg:лигаПолучателя/a tkg:ЛигаТоп5 . BIND (?loan AS ?insideTop5) }
  # следующий переход игрока — возврат в этот же клуб
  # (тип проверяем через FILTER, иначе rdflib для каждой аренды перебирает все возвраты в графе)
  OPTIONAL { ?loan tkg:следующийПереход ?next . ?next tkg:вКлуб ?club .
             FILTER EXISTS { ?next a tkg:ВозвратИзАренды }
             BIND (?loan AS ?returned) }
  ?club rdfs:label ?clubName .
}
GROUP BY ?club
ORDER BY DESC(?loans)
LIMIT 20
""",
    ),
]


def short(value):
    """Для читаемости обрезаем URI до имени: ...data#Chelsea_FC_631 -> Chelsea_FC_631."""
    if value is None:
        return ""
    text = str(value)
    return re.split(r"[#/]", text)[-1] if text.startswith("http") else text


RESULTS_DIR = OUTPUT_DIR / "results"
MAX_WIDTH = 30                          # длиннее — обрезаем при выводе в консоль
NUMBER = re.compile(r"-?\d[\d ]*")      # так выглядит число после pretty()


def pretty(text):
    """Для консоли: 268000000.000 -> 268 000 000, 2017-07-10T00:00:00 -> 2017-07-10."""
    if re.fullmatch(r"-?\d+(\.\d+)?", text):
        return f"{float(text):,.0f}".replace(",", " ")
    if re.match(r"\d{4}-\d\d-\d\dT", text):
        return text[:10]
    if len(text) > MAX_WIDTH:
        return text[:MAX_WIDTH - 1] + "…"
    return text


def load_graph():
    start = time.time()
    g = Graph()
    g.parse(ONTOLOGY_FILE, format="turtle")
    g.parse(GRAPH_FILE, format="turtle")
    message = f"Загружено {len(g)} триплетов за {time.time() - start:.0f} с"
    print(message)
    return g, message


def run_query(g, number):
    """Выполняет запрос с номером number (1–7) и сохраняет полный ответ в CSV."""
    name, question, query = QUERIES[number - 1]
    start = time.time()
    result = g.query(PREFIXES + query)
    raw = list(result)
    header = [str(v) for v in result.vars]
    rows = [[short(v) for v in row] for row in raw]
    # колонки с URI (Chelsea_FC_631) — технические: рядом всегда есть колонка с названием
    uri_columns = {i for i in range(len(header)) if any(isinstance(row[i], URIRef) for row in raw)}

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(RESULTS_DIR / f"{name}.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)
    return header, rows, uri_columns, time.time() - start


def print_table(header, rows, uri_columns):
    """Печатает ответ таблицей: колонки выровнены, числа — по правому краю."""
    keep = [i for i in range(len(header)) if i not in uri_columns]
    head = [header[i] for i in keep]
    table = [[pretty(row[i]) for i in keep] for row in rows]
    if not table:
        print("(пустой ответ)")
        return
    widths = [max(len(text) for text in column) for column in zip(head, *table)]
    numeric = [all(NUMBER.fullmatch(row[j]) or not row[j] for row in table) for j in range(len(head))]

    def line(cells):
        return "  ".join(c.rjust(w) if num else c.ljust(w) for c, w, num in zip(cells, widths, numeric)).rstrip()

    print(line(head))
    print("  ".join("-" * w for w in widths))
    for row in table:
        print(line(row))


def ask_question(g, number):
    """Один вопрос: выполнить запрос и показать ответ в консоли."""
    name, question, _ = QUERIES[number - 1]
    print(f"\n== {question}\n")
    header, rows, uri_columns, seconds = run_query(g, number)
    print_table(header, rows, uri_columns)
    print(f"\n{len(rows)} строк, {seconds:.1f} с. Полный ответ: output/results/{name}.csv")


def run_all(g, message):
    """Все запросы подряд; первые строки каждого ответа — в summary.txt."""
    lines = [message, ""]
    for number, (name, question, _) in enumerate(QUERIES, start=1):
        header, rows, _, seconds = run_query(g, number)
        title = f"== {question} ({len(rows)} строк, {seconds:.1f} с)"
        print(title)
        lines += [title, " | ".join(header)]
        lines += [" | ".join(row) for row in rows[:TOP_ROWS]]
        lines.append("")
    (RESULTS_DIR / "summary.txt").write_text("\n".join(lines), encoding="utf-8")
    print(f"-> {RESULTS_DIR}")


def show_menu():
    print("\nКомпетентностные вопросы:")
    for _, question, _ in QUERIES:
        print("  " + question)
    print("Введите номер вопроса (1–7); «м» — показать список; «все» — все запросы сразу; «0» — выход.")


def main():
    g, message = load_graph()
    if "--all" in sys.argv:
        run_all(g, message)
        return

    show_menu()
    while True:
        try:
            choice = input("\nНомер вопроса> ").strip("\ufeff \t").lower()
            if choice in ("0", "q", "выход", "exit"):
                break
            elif choice in ("", "м", "m", "меню"):
                show_menu()
            elif choice in ("все", "all"):
                run_all(g, message)
            elif choice.isdigit() and 1 <= int(choice) <= len(QUERIES):
                ask_question(g, int(choice))
            else:
                print(f"Нет такого вопроса: введите число от 1 до {len(QUERIES)}")
        except KeyboardInterrupt:      # Ctrl+C прерывает текущий запрос, а не всю программу
            print("\nПрервано. Для выхода введите 0")
        except EOFError:               # ввод закончился (Ctrl+Z или вход из файла)
            break


if __name__ == "__main__":
    main()
