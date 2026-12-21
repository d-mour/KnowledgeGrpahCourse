"""Текущий этап: заполнить RDF-граф, сохранить Turtle и демонстрацию RDFLib."""

import html
import os
import sys
from pathlib import Path

import mistune
import nbformat as nb
from nbclient import NotebookClient
from jupyter_client import KernelManager

ROOT = Path(__file__).resolve().parent.parent
NOTEBOOK = ROOT / "notebooks" / "rdflib.ipynb"


def notebook():
    book = nb.v4.new_notebook()
    book.metadata.kernelspec = {"name": "python3", "display_name": "Python 3 (RDFLib)", "language": "python"}
    cells = book.cells
    cells.append(nb.v4.new_markdown_cell("""# UFC: заполнение графа в RDFLib

Текущий этап: загрузить принятую онтологию, добавить реальные данные, проверить структуру и сохранить полный RDF-граф. Ответы на компетентностные вопросы относятся к следующему этапу.

Данные берутся из подготовленных CSV трёх источников: UFCStats, Wikipedia/Wikidata и UFC.com. Онтология сохраняет принятые классы, свойства и аксиомы."""))
    cells.append(nb.v4.new_code_cell('''from pathlib import Path
import sys
import pandas as pd
from IPython.display import display
from rdflib import Graph, Literal
from rdflib.namespace import RDF, RDFS, XSD
from rdflib.compare import isomorphic

ROOT = next(p for p in [Path.cwd(), *Path.cwd().parents]
            if (p / "ontology" / "ufc-ontology.ttl").exists())
sys.path.insert(0, str(ROOT / "scripts"))
from ufc_graph import UFC, add_data
from rdflib_stage import (label, graph_summary, fighter_table, triple_table,
                          validate_graph, completeness)
pd.set_option("display.max_colwidth", 150)
pd.set_option("display.max_columns", None)
pd.set_option("display.float_format", lambda x: f"{x:.1f}")
''', metadata={"tags": ["setup"], "jupyter": {"source_hidden": True}}))
    cells.append(nb.v4.new_markdown_cell("""## 1. Загрузка онтологии

`Graph()` создаёт RDF-граф, `parse()` читает принятую схему из Turtle. На этом шаге в графе находятся классы, свойства, аксиомы и справочники."""))
    cells.append(nb.v4.new_code_cell('''g = Graph()
g.parse(ROOT / "ontology" / "ufc-ontology.ttl", format="turtle")
g.bind("ufc", UFC)
триплетов_схемы = len(g)
print(f"Онтология загружена. Триплетов схемы: {триплетов_схемы}.")
'''))
    cells.append(nb.v4.new_markdown_cell("""## 2. Добавление данных

Каждый факт добавляется вызовом `g.add((субъект, свойство, объект))`. Ресурс бойца задаётся IRI, числовое значение — типизированным литералом. Ниже — пример из CSV; затем тот же принцип применяется ко всему датасету."""))
    cells.append(nb.v4.new_code_cell('''бойцы = pd.read_csv(ROOT / "data" / "processed" / "fighters.csv", dtype=str)
строка = бойцы.loc[бойцы["name"] == "Khabib Nurmagomedov"].iloc[0]
хабиб = UFC["Хабиб_Нурмагомедов"]

g.add((хабиб, RDF.type, UFC["Боец"]))
g.add((хабиб, RDFS.label, Literal("Хабиб Нурмагомедов", lang="ru")))
g.add((хабиб, UFC["ростСм"], Literal(строка["height_cm"], datatype=XSD.decimal)))
display(triple_table(g, хабиб, [RDF.type, UFC["ростСм"]]))
'''))
    cells.append(nb.v4.new_code_cell('''# Загрузчик добавляет весь датасет через g.add(...).
# Повторное добавление уже существующего триплета не создаёт дубликат.
узлы = add_data(g)
print(f"Добавлено триплетов данных: {len(g) - триплетов_схемы:,}.")
display(graph_summary(g, узлы))
'''))
    cells.append(nb.v4.new_markdown_cell("""## 3. Проверка конкретных фактов

`objects()`, `subjects()`, `value()` и `triples()` позволяют читать граф средствами RDFLib. В таблицах ниже показаны загруженные профили и факты об одном бою."""))
    cells.append(nb.v4.new_code_cell('''примеры = [UFC["Хабиб_Нурмагомедов"], UFC["Ислам_Махачев"],
           UFC["Дастин_Порье"], UFC["Чарльз_Оливейра"], UFC["Илия_Топурия"]]
display(fighter_table(g, примеры))

# Выбираем известный бой через пересечение двух наборов RDF-ресурсов.
порье = UFC["Дастин_Порье"]
победы_хабиба = set(g.subjects(UFC["победитель"], хабиб))
поражения_порье = set(g.subjects(UFC["проигравший"], порье))
бой = next(iter(победы_хабиба & поражения_порье))
print("Пример записи боя:", label(g, бой))
свойства = [UFC[p] for p in ["победитель", "проигравший", "частьТурнира",
                            "дата", "весоваяКатегория", "исход", "способЗавершения"]]
display(triple_table(g, бой, свойства))
'''))
    cells.append(nb.v4.new_markdown_cell("""## 4. Проверка структуры и полноты

Проверяем импорт средствами Python и RDFLib: число сущностей, связи боя, исходы и типы значений. Победитель и проигравший учитываются как участники согласно подсвойствам принятой онтологии. Это проверка загруженных фактов; полный OWL-резонер здесь не запускается.

Пропуски параметров не заменяются выдуманными значениями. Таблица полноты показывает, для скольких бойцов доступны параметры."""))
    cells.append(nb.v4.new_code_cell('''display(validate_graph(g, узлы))
display(completeness(g, узлы))
'''))
    cells.append(nb.v4.new_markdown_cell("""## 5. Сохранение полного графа

`serialize()` сохраняет схему вместе с данными в Turtle. Файл можно открыть в Protégé или загрузить следующим скриптом RDFLib. Исходная принятая онтология остаётся отдельным файлом."""))
    cells.append(nb.v4.new_code_cell('''выходной_файл = ROOT / "data" / "processed" / "ufc-knowledge-graph.ttl"
g.serialize(destination=выходной_файл, format="turtle")
print("Сохранён файл: data/processed/ufc-knowledge-graph.ttl")
print(f"Размер файла: {выходной_файл.stat().st_size / 1024 / 1024:.2f} МБ.")

проверочный_граф = Graph()
проверочный_граф.parse(выходной_файл, format="turtle")
assert isomorphic(g, проверочный_граф), "После сохранения граф изменился"
print(f"Повторное чтение успешно: {len(проверочный_граф):,} триплетов, графы эквивалентны.")
'''))
    cells.append(nb.v4.new_markdown_cell("""## Данные для семи выбранных КВ

На текущем этапе подготовлены факты, необходимые будущим запросам; сами ответы здесь не вычисляются.

| КВ | Какие данные уже есть в графе |
|---|---|
| Общие соперники | Бои, победитель, проигравший, участники, даты и способы завершения |
| Победы над разными чемпионами | Результаты боёв и тип «БойЗаТитул»; определение класса «Чемпион» находится в онтологии |
| Победы над чемпионами без собственного основного титула | Та же история встреч с различением основного и временного титулов |
| Круги побед в одной категории | Победитель, проигравший и категория каждого боя |
| Результаты против разных стоек | Стойки соперников и исходы встреч |
| Число боёв до первой титульной победы | Вся история боёв, их даты, участники и типы титульных встреч |
| Результаты до и после 30 лет | Даты рождения, даты боёв, исходы и способы завершения |
"""))
    return book


def export_html(book):
    pieces = []
    for cell in book.cells:
        if cell.cell_type == "markdown":
            rendered = mistune.html(cell.source)
            if cell.source.startswith("## Данные"):
                rendered = '<details><summary>Подготовленность данных для семи КВ</summary>' + rendered + '</details>'
            pieces.append(rendered)
        else:
            pieces.append('<details><summary>Код RDFLib</summary><pre><code>' + html.escape(cell.source) + '</code></pre></details>')
            for out in cell.get("outputs", []):
                if out.output_type == "stream":
                    pieces.append('<p class="status">' + html.escape(out.text) + '</p>')
                elif out.output_type in ("display_data", "execute_result") and "text/html" in out.data:
                    pieces.append('<div class="table-scroll">' + out.data["text/html"] + '</div>')
    document = '''<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>UFC — этап RDFLib</title>
<style>body{margin:0;background:#f6f7f9;color:#202833;font:16px/1.55 system-ui,Segoe UI,sans-serif}
main{max-width:1120px;margin:28px auto;padding:32px 42px;background:#fff;border:1px solid #e0e5eb;border-radius:12px}
h1{font-size:29px;margin-top:0}h2{font-size:22px;margin:36px 0 14px;border-top:2px solid #e6ebf0;padding-top:20px}
summary{cursor:pointer;color:#165fa1;font-weight:600}details{margin:16px 0}
pre{background:#f4f6f8;padding:16px;overflow:auto;border:1px solid #e2e6ea;border-radius:6px}
code{font:14px/1.5 Consolas,monospace}.status{white-space:pre-wrap;color:#48576b}
.table-scroll{overflow:auto;margin:16px 0}table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:left!important;padding:9px 11px;border:1px solid #dce3eb;vertical-align:top}thead th{background:#eaf0f6}
tbody th{font-weight:400;color:#64748b}tr:nth-child(even){background:#f8fafc}
@media(max-width:800px){main{margin:0;padding:20px 16px;border:0}h1{font-size:24px}h2{font-size:20px}}</style><main>'''
    NOTEBOOK.with_suffix(".html").write_text(document + "\n".join(pieces) + "</main></html>", encoding="utf-8")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    for key, folder in {"IPYTHONDIR": "ipython", "JUPYTER_RUNTIME_DIR": "jupyter",
                        "JUPYTER_CONFIG_DIR": "jupyter_config", "JUPYTER_DATA_DIR": "jupyter_data"}.items():
        os.environ.setdefault(key, str(ROOT / ".work" / folder))
    book = notebook()
    manager = KernelManager(kernel_name="python3")
    manager.kernel_spec.argv[0] = sys.executable
    client = NotebookClient(book, km=manager, timeout=300, extra_arguments=["--IPKernelApp.log_level=ERROR"],
                            resources={"metadata": {"path": str(ROOT / "notebooks")}})
    try:
        client.execute()
    finally:
        if manager.has_kernel:
            manager.shutdown_kernel(now=True)
    nb.write(book, NOTEBOOK)
    export_html(book)
    print("Этап RDFLib выполнен: граф заполнен, проверен и сохранён в Turtle.")
    print("Демонстрация: notebooks/rdflib.html")
    print("Рабочий ноутбук: notebooks/rdflib.ipynb")


if __name__ == "__main__":
    main()
