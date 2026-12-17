# 05. RDFLib

Скрипты RDFLib загружают Turtle, добавляют подтверждённые экземпляры и связи и выполняют параметризованные SPARQL-запросы. [Скрипт построения](build_protege_compatible_october_2026.py) принимает исходный рабочий RDF через `--base`. [Скрипт обогащения](enrich_rdf_graph_instances.py) принимает промежуточный Turtle через `--input`. Для записи результата укажите локальный путь через `--output`.

## Запуск запросов

Понадобятся Python 3.10+ и локальный Turtle с экземплярами. Из корня проекта установите зависимости и подставьте путь к рабочему графу.

```bash
python3 -m pip install -r requirements.txt
python3 05_RDFLib/run_sparql_questions.py --graph "/путь/к/графу.ttl"
```

Для графического интерфейса используйте `python3 05_RDFLib/sparql_gui.py --graph "/путь/к/графу.ttl"`. Интерфейс использует Tkinter и показывает параметры, исполняемый SPARQL и таблицу ответа. Запросы загружаются из [раздела SPARQL](../06_SPARQL/README.md).
