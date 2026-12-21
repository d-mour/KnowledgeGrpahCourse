"""Следующий этап: пересобрать семь SPARQL-запросов и ответы на КВ."""

import html
import os
import sys
from pathlib import Path

import nbformat as nb
from nbclient import NotebookClient
from jupyter_client import KernelManager

from competency import QUESTIONS, QUERIES

ROOT = Path(__file__).resolve().parent.parent
NOTEBOOK = ROOT / "notebooks" / "sparql_competency_questions.ipynb"

NOTES = {
    1: "Пример: Хабиб Нурмагомедов и Чарльз Оливейра. Один и тот же запрос выполняется для каждого из двух бойцов. `EXISTS` проверяет, встречался ли второй боец с тем же соперником. В таблицу попадают все реальные встречи, включая реванши.",
    2: "Считаем разных побеждённых чемпионов. Повторная победа над одним человеком не увеличивает число соперников. В таблице — первые 10 бойцов; полный ответ сохранён в CSV.",
    3: "Проверяем отсутствие побед за основной титул только в имеющемся датасете. Обладатель временного титула может попасть в ответ. В таблице — первые 10 строк.",
    4: "Сначала находим круги по рёбрам `победил`. Из боя А → Б берём категорию. Один `EXISTS` проверяет, что в ней также были победы Б → В и В → А. Один и тот же направленный круг в каждой категории учитывается один раз. Ниже показаны бои для первого круга.",
    5: "Пример: Дастин Порье. SPARQL выбирает бои, исходы и стойки соперников. Python группирует эти строки и делит победы на (все бои − NC). Ничьи входят в знаменатель. Для неизвестной стойки выводятся числа боёв и исходов.",
    6: "Считаем все бои UFC до первой победы за основной титул включительно, независимо от исхода. В таблице — первые 10 бойцов. Основной и временный титулы различаются.",
    7: "Пример: Дастин Порье. SPARQL выбирает бои, даты и исходы. Python рассчитывает возраст на момент каждого боя, группирует строки и считает доли побед и досрочных побед. Обе возрастные группы отображаются даже при отсутствии боёв.",
}

SETUP = '''from pathlib import Path
import sys
import pandas as pd
from IPython.display import display

# Работает при запуске из корня проекта и из папки notebooks.
ROOT = next(p for p in [Path.cwd(), *Path.cwd().parents]
            if (p / "ontology" / "ufc-ontology.ttl").exists())
sys.path.insert(0, str(ROOT / "scripts"))
from ufc_graph import UFC, load_schema, add_data
from competency import RULES, answer_question, cycle_bouts, labels, present, check_fighter

g = load_schema()                   # принятая онтология
узлы = add_data(g)                   # весь датасет CSV → RDF
for правило in RULES.values():       # только три нужных правила вывода
    g.update(правило, initNs={"ufc": UFC})
подписи = labels(g)
результаты = {}
папка_ответов = ROOT / "data" / "sparql_results"
папка_ответов.mkdir(parents=True, exist_ok=True)
pd.set_option("display.max_colwidth", 150)
pd.set_option("display.max_columns", None)
pd.set_option("display.float_format", lambda x: f"{x:.1f}")
print(f"Бойцов: {len(узлы):,} | Боёв: {len(set(g.subjects(UFC['частьТурнира'], None))):,} | RDF-триплетов: {len(g):,}")
'''

HELPERS = '''def показать(номер, запрос, параметры=None, первые=None):
    ответ = answer_question(g, номер, параметры, query=запрос, names=подписи)
    результаты[номер] = ответ
    таблица = present(ответ, подписи)
    таблица.to_csv(папка_ответов / f"cq{номер}.csv", index=False, encoding="utf-8-sig")
    if первые and len(таблица) > первые:
        print(f"Найдено строк: {len(таблица)}. Показаны первые {первые}.")
    elif таблица.empty:
        print("По заданным условиям совпадений в датасете нет.")
    display(таблица.head(первые) if первые else таблица)
    return таблица
'''

EVIDENCE = '''if not результаты[4].empty:
    print("Бои, подтверждающие первый круг:")
    display(present(cycle_bouts(g, результаты[4].iloc[0]), подписи))
'''


def make_notebook():
    book = nb.v4.new_notebook()
    book.metadata.kernelspec = {"display_name": "Python 3 (UFC rdflib)",
                                "language": "python", "name": "python3"}
    book.cells = [
        nb.v4.new_markdown_cell("""# Следующий этап: семь SPARQL-запросов к графу UFC

Онтология OWL + данные о боях UFC → RDF-граф → короткие SPARQL-запросы → таблицы ответов. Имена, проценты и возрастные группы оформляет Python.

**Данные:** бои UFC из локального датасета, до 17.10.2026 включительно.
**Чемпион:** боец, выигравший хотя бы один бой за основной титул UFC, даже если титульная победа была позже рассматриваемой встречи. Временный титул сам по себе не учитывается.

RDFLib хранит RDF и выполняет SPARQL. Полный OWL-резонер здесь не запускается: отношения `участник`, `победил` и класс `Чемпион` получаем тремя правилами, соответствующими используемым аксиомам онтологии.

Запросы берутся из `queries/cq1.rq` … `cq7.rq` при сборке этой демонстрации. Пояснения к запросам и замер при увеличении графа приведены в `SPARQL_GUIDE.md`.

Для повторного выполнения: **Restart Kernel and Run All Cells**. В блоках КВ1, КВ5 и КВ7 можно изменить выбранных бойцов. Полные ответы записываются в `data/sparql_results/cq1.csv` … `cq7.csv`."""),
        nb.v4.new_code_cell(SETUP, metadata={"tags": ["setup"], "jupyter": {"source_hidden": True}}),
        nb.v4.new_code_cell(HELPERS, metadata={"tags": ["setup"], "jupyter": {"source_hidden": True}}),
    ]
    for number, question in QUESTIONS.items():
        book.cells.append(nb.v4.new_markdown_cell(f"## КВ{number}. {question}\n\n{NOTES[number]}"))
        prefix = ""
        suffix = f"\nтаблица_{number} = показать({number}, запрос, первые=10)"
        if number == 1:
            prefix = '''первый = UFC["Хабиб_Нурмагомедов"]
второй = UFC["Чарльз_Оливейра"]
check_fighter(g, первый)
check_fighter(g, второй)
'''
            suffix = '\nтаблица_1 = показать(1, запрос, {"первый": первый, "второй": второй})'
        elif number in (5, 7):
            prefix = 'выбранный = UFC["Дастин_Порье"]\n'
            prefix += f'check_fighter(g, выбранный, birthday={number == 7})\n'
            suffix = f'\nтаблица_{number} = показать({number}, запрос, {{"выбранный": выбранный}})'
        source = prefix + '\nзапрос = """\n' + QUERIES[number] + '\n"""\n' + suffix
        book.cells.append(nb.v4.new_code_cell(source, metadata={"cq": number}))
        if number == 4:
            book.cells.append(nb.v4.new_code_cell(EVIDENCE))
        if number == 5:
            book.cells.append(nb.v4.new_code_cell('''известные = таблица_5[таблица_5["Стойка соперника"] != "Неизвестна"].copy()
известные["Доля"] = pd.to_numeric(известные["Побед, %"], errors="coerce")
известные = известные.dropna(subset=["Доля"])
if not известные.empty:
    for название, значение in [("Наибольшая", известные["Доля"].max()),
                               ("Наименьшая", известные["Доля"].min())]:
        стойки = известные.loc[известные["Доля"] == значение, "Стойка соперника"]
        print(f"{название} доля побед: {значение:.1f}% — {'; '.join(стойки)}")
''', metadata={"interpretation": True}))
    return book


def output_html(cell):
    parts = []
    for output in cell.get("outputs", []):
        if output.output_type == "stream":
            parts.append('<p class="status">' + html.escape(output.text) + "</p>")
        elif output.output_type in ("display_data", "execute_result"):
            if "text/html" in output.data:
                parts.append('<div class="table-scroll">' + output.data["text/html"] + "</div>")
            elif "text/plain" in output.data:
                parts.append("<pre>" + html.escape(output.data["text/plain"]) + "</pre>")
    return "\n".join(parts)


def export_html(book):
    import mistune
    intro = book.cells[0].source.split("\n\nДля повторного выполнения:")[0]
    nav = '<nav>' + ' · '.join(f'<a href="#cq{n}">КВ{n}</a>' for n in QUESTIONS) + '</nav>'
    sections = [mistune.html(intro), output_html(book.cells[1]), nav]
    heading_number = 0
    for cell in book.cells[3:]:
        if cell.cell_type == "markdown":
            heading_number += 1
            sections.append(mistune.html(cell.source).replace('<h2>', f'<h2 id="cq{heading_number}">', 1))
        else:
            if cell.metadata.get("cq"):
                n = cell.metadata.cq
                sections.append('<details open><summary>SPARQL-запрос</summary><pre><code>' +
                                html.escape(QUERIES[n].strip()) + '</code></pre></details>')
            sections.append(output_html(cell))
            if cell.metadata.get("cq"):
                sections.append(f'<p class="download"><a href="../data/sparql_results/cq{n}.csv">Полный ответ: CSV</a></p>')
    setup = SETUP + "\n" + HELPERS
    sections.append('<details class="technical"><summary>Загрузка графа и правила вывода</summary>'
                    '<pre><code>' + html.escape(setup) + '\n\n' +
                    html.escape("\n\n".join(__import__("competency").RULES.values())) + '</code></pre></details>')
    content = "\n".join(sections)
    document = '''<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>UFC — семь КВ в RDFLib</title>
<style>
body{margin:0;background:#f6f7f9;color:#202833;font:16px/1.55 system-ui,Segoe UI,sans-serif}
main{max-width:1180px;margin:28px auto;padding:32px 42px;background:white;border:1px solid #e0e5eb;border-radius:12px}
h1{font-size:29px;line-height:1.25;margin-top:0}h2{font-size:22px;line-height:1.4;margin:48px 0 15px;padding-top:22px;border-top:2px solid #e6ebf0}
p{max-width:1000px}a{color:#165fa1}code{font-family:Consolas,monospace;font-size:14px}
details{margin:16px 0}summary{cursor:pointer;color:#165fa1;font-weight:600}
pre{background:#f4f6f8;border:1px solid #e2e6ea;padding:16px;overflow:auto;line-height:1.5;border-radius:6px}
.status{white-space:pre-wrap;color:#505d6d;font-size:14px}.table-scroll{overflow:auto;margin:15px 0}
table{border-collapse:collapse;width:100%;font-size:14px;text-align:left!important}th{background:#eaf0f6;font-weight:600;text-align:left!important}
th,td{border:1px solid #dce3eb;padding:9px 11px;vertical-align:top}tbody th{background:#fafbfc;color:#64748b;font-weight:400}
tr:nth-child(even) td{background:#f8fafc}.download{font-size:13px}.technical{margin-top:50px}
@media(max-width:800px){main{margin:0;padding:22px 16px;border:0}h1{font-size:24px}h2{font-size:19px}}
</style><main>''' + content + "</main></html>"
    NOTEBOOK.with_suffix(".html").write_text(document, encoding="utf-8")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    os.environ.setdefault("JUPYTER_RUNTIME_DIR", str(ROOT / ".work" / "jupyter"))
    os.environ.setdefault("IPYTHONDIR", str(ROOT / ".work" / "ipython"))
    os.environ.setdefault("JUPYTER_CONFIG_DIR", str(ROOT / ".work" / "jupyter_config"))
    os.environ.setdefault("JUPYTER_DATA_DIR", str(ROOT / ".work" / "jupyter_data"))
    book = make_notebook()
    manager = KernelManager(kernel_name="python3")
    manager.kernel_spec.argv[0] = sys.executable
    client = NotebookClient(book, km=manager, timeout=300,
                            extra_arguments=["--IPKernelApp.log_level=ERROR"],
                            resources={"metadata": {"path": str(ROOT / "notebooks")}})
    try:
        client.execute()
    finally:
        if manager.has_kernel:
            manager.shutdown_kernel(now=True)
    nb.write(book, NOTEBOOK)
    export_html(book)
    print("Выполнены 7 КВ. Ноутбук и HTML сохранены:")
    print(NOTEBOOK)
    print(NOTEBOOK.with_suffix(".html"))


if __name__ == "__main__":
    main()
