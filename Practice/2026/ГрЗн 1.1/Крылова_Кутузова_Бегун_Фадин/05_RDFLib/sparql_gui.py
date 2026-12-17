"""A small RDFLib interface for exploring competency SPARQL queries."""

from __future__ import annotations

import re
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from rdflib import Literal

from run_sparql_questions import (
    KG,
    SPARQL_FILE,
    graph_argument,
    load_graph,
    TITLES,
    graph_choices,
    read_queries,
)


class SparqlQuestionApp(tk.Tk):
    def __init__(self, graph_path: Path) -> None:
        graph = load_graph(graph_path)
        super().__init__()
        self.title("SPARQL-вопросы к графу TikTok")
        self.geometry("1280x860")
        self.minsize(980, 700)

        self.graph = graph
        _, self.queries = read_queries(SPARQL_FILE.read_text(encoding="utf-8"))
        self.choices = graph_choices(self.graph)

        self.question_number = tk.IntVar(value=1)
        self.parameter_vars: dict[str, tk.StringVar] = {}
        self.status = tk.StringVar(value=f"Граф загружен: {len(self.graph):,} триплов")

        self._build_layout()
        self._show_question()

    def _build_layout(self) -> None:
        outer = ttk.Frame(self, padding=14)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(5, weight=1)

        ttk.Label(
            outer,
            text="Компетентностные вопросы и SPARQL",
            font=("Helvetica", 18, "bold"),
        ).grid(row=0, column=0, sticky="w")

        selector = ttk.Frame(outer)
        selector.grid(row=1, column=0, sticky="ew", pady=(12, 8))
        selector.columnconfigure(1, weight=1)
        ttk.Label(selector, text="Вопрос:").grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.question_box = ttk.Combobox(
            selector,
            state="readonly",
            values=[f"{number}. {title}" for number, title in TITLES.items()],
        )
        self.question_box.current(0)
        self.question_box.grid(row=0, column=1, sticky="ew")
        self.question_box.bind("<<ComboboxSelected>>", self._question_changed)

        self.question_label = ttk.Label(outer, wraplength=1180, font=("Helvetica", 13, "bold"))
        self.question_label.grid(row=2, column=0, sticky="w", pady=(4, 10))

        self.parameter_frame = ttk.LabelFrame(outer, text="Параметры", padding=10)
        self.parameter_frame.grid(row=3, column=0, sticky="ew")

        query_frame = ttk.LabelFrame(outer, text="SPARQL-запрос, который будет выполнен", padding=8)
        query_frame.grid(row=4, column=0, sticky="nsew", pady=(10, 10))
        query_frame.columnconfigure(0, weight=1)
        self.query_text = tk.Text(query_frame, height=15, wrap="none", font=("Menlo", 11))
        query_scroll_y = ttk.Scrollbar(query_frame, orient="vertical", command=self.query_text.yview)
        query_scroll_x = ttk.Scrollbar(query_frame, orient="horizontal", command=self.query_text.xview)
        self.query_text.configure(yscrollcommand=query_scroll_y.set, xscrollcommand=query_scroll_x.set)
        self.query_text.grid(row=0, column=0, sticky="nsew")
        query_scroll_y.grid(row=0, column=1, sticky="ns")
        query_scroll_x.grid(row=1, column=0, sticky="ew")
        self.query_text.configure(state="disabled")

        result_frame = ttk.LabelFrame(outer, text="Результат", padding=8)
        result_frame.grid(row=5, column=0, sticky="nsew")
        result_frame.columnconfigure(0, weight=1)
        result_frame.rowconfigure(0, weight=1)
        self.result_tree = ttk.Treeview(result_frame, show="headings")
        result_y = ttk.Scrollbar(result_frame, orient="vertical", command=self.result_tree.yview)
        result_x = ttk.Scrollbar(result_frame, orient="horizontal", command=self.result_tree.xview)
        self.result_tree.configure(yscrollcommand=result_y.set, xscrollcommand=result_x.set)
        self.result_tree.grid(row=0, column=0, sticky="nsew")
        result_y.grid(row=0, column=1, sticky="ns")
        result_x.grid(row=1, column=0, sticky="ew")

        footer = ttk.Frame(outer)
        footer.grid(row=6, column=0, sticky="ew", pady=(10, 0))
        footer.columnconfigure(1, weight=1)
        self.run_button = ttk.Button(footer, text="Выполнить запрос", command=self._run_query)
        self.run_button.grid(row=0, column=0, sticky="w")
        ttk.Label(footer, textvariable=self.status).grid(row=0, column=1, sticky="e")

    def _question_changed(self, _event=None) -> None:
        selected = self.question_box.get().split(".", 1)[0]
        self.question_number.set(int(selected))
        self._show_question()

    def _clear_parameters(self) -> None:
        for widget in self.parameter_frame.winfo_children():
            widget.destroy()
        self.parameter_vars.clear()

    def _entry(self, label: str, key: str, default: str) -> None:
        row = len(self.parameter_vars)
        ttk.Label(self.parameter_frame, text=label).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=3)
        variable = tk.StringVar(value=default)
        variable.trace_add("write", lambda *_: self._refresh_query())
        self.parameter_vars[key] = variable
        ttk.Entry(self.parameter_frame, textvariable=variable, width=22).grid(row=row, column=1, sticky="w", pady=3)

    def _combobox(self, label: str, key: str, values: list[str], default: str | None = None) -> None:
        row = len(self.parameter_vars)
        ttk.Label(self.parameter_frame, text=label).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=3)
        variable = tk.StringVar(value=default or (values[0] if values else ""))
        variable.trace_add("write", lambda *_: self._refresh_query())
        self.parameter_vars[key] = variable
        box = ttk.Combobox(self.parameter_frame, textvariable=variable, values=values, state="readonly", width=70)
        box.grid(row=row, column=1, sticky="ew", pady=3)
        self.parameter_frame.columnconfigure(1, weight=1)

    def _show_question(self) -> None:
        number = self.question_number.get()
        self.question_label.configure(text=f"{number}. {TITLES[number]}")
        self._clear_parameters()
        self.run_button.configure(state="normal")

        if number in {1, 7}:
            self._entry("Минимум просмотров:", "minViews", "100000")
        elif number == 2:
            self._combobox("Площадка происхождения:", "origin", self.choices["origins"], "TikTok")
        elif number == 3:
            self._combobox("Тренд:", "targetLabel", self.choices["trends_with_views"])
            self._entry("Минимум просмотров:", "minViews", "100000")
        elif number == 4:
            if self.choices["communities"]:
                self._combobox("Сообщество:", "communityLabel", self.choices["communities"])
            else:
                ttk.Label(
                    self.parameter_frame,
                    text="В текущем графе нет связей авторов с сообществами, поэтому вопрос пока не даст результата.",
                ).grid(row=0, column=0, sticky="w")
                self.run_button.configure(state="disabled")
        elif number == 8:
            self._entry("Минимум просмотров на видео:", "minViews", "100000")
            self._entry("Минимум подходящих видео у тренда:", "minVideoCount", "2")

        self._refresh_query()
        self._clear_results()
        self.status.set(f"Граф загружен: {len(self.graph):,} триплов")

    @staticmethod
    def _replace_values(query: str, variable: str, value: str) -> str:
        return re.sub(
            rf"VALUES\s+\?{variable}\s*\{{[^}}]*\}}",
            f"VALUES ?{variable} {{ {value} }}",
            query,
            count=1,
            flags=re.IGNORECASE,
        )

    def _prepared_query(self) -> str:
        number = self.question_number.get()
        query = self.queries[number]
        values = {key: variable.get().strip() for key, variable in self.parameter_vars.items()}
        for key in ("minViews", "minVideoCount"):
            if key in values:
                number_value = int(values[key])
                if number_value < 0:
                    raise ValueError("Числовые параметры не могут быть отрицательными.")
                query = self._replace_values(query, key, str(number_value))
        for key in ("origin", "targetLabel", "communityLabel"):
            if key in values:
                if not values[key]:
                    raise ValueError("Выберите значение параметра.")
                query = self._replace_values(query, key, Literal(values[key]).n3())
        return query

    def _refresh_query(self) -> None:
        try:
            query = self._prepared_query()
            self.query_text.configure(state="normal")
            self.query_text.delete("1.0", "end")
            self.query_text.insert("1.0", query)
            self.query_text.configure(state="disabled")
        except ValueError:
            # The user may be in the middle of entering a number. Keep the last
            # correct preview until a valid value is entered.
            return

    def _clear_results(self) -> None:
        self.result_tree.delete(*self.result_tree.get_children())
        self.result_tree["columns"] = ()

    @staticmethod
    def _display(value) -> str:
        if value is None:
            return ""
        text = str(value)
        for namespace in ("https://example.org/tiktok-kg/pilot#", "https://example.org/tiktok-kg/hierarchy#"):
            if text.startswith(namespace):
                return text.rsplit("#", 1)[-1]
        return text

    def _run_query(self) -> None:
        try:
            result = self.graph.query(self._prepared_query())
            headers = [str(variable) for variable in result.vars]
            rows = [[self._display(value) for value in row] for row in result]
        except Exception as exc:
            self.status.set(f"Ошибка запроса: {exc}")
            return

        self._clear_results()
        self.result_tree["columns"] = headers
        for header in headers:
            self.result_tree.heading(header, text=header)
            self.result_tree.column(header, width=max(130, min(360, len(header) * 12)), stretch=True)
        for index, row in enumerate(rows):
            self.result_tree.insert("", "end", iid=str(index), values=row)
        self.status.set(f"Запрос {self.question_number.get()} выполнен: строк результата {len(rows)}")


if __name__ == "__main__":
    try:
        SparqlQuestionApp(graph_argument()).mainloop()
    except FileNotFoundError as error:
        raise SystemExit(str(error)) from error
