"""Меню и запуск компетентностных вопросов XCOM."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from rdflib import RDF, RDFS

from .answers import SCHEMA, catalogue_outcomes, run
from .display import render_answer
from .graph import X, _uri, load_engine, observe_select
from .labels import QUESTION_LABELS, game_label, outcome_label


def _list_questions():
    examples = {
        1: '--soldier 463',
        2: '',
        3: '--soldier 2575 --other 409',
        4: '--effect Panic',
        5: '--target 463 --effect Panic',
        6: '',
        7: '--soldier 2575 --phase remove --effect Panic',
        8: '--threat Sectoid',
        9: '--task MindShieldProtection',
    }
    for number, title in QUESTION_LABELS.items():
        print(f'{number:2}  {title}')
        print(f'    -q {number} {examples[number]}'.rstrip())
    print('В №7 вместо --phase и --effect можно указать --task.')


class _Back(Exception):
    pass


class _Menu:
    def __init__(self, engine, read, write):
        self.engine = engine
        self.read = read
        self.write = write

    def choose(self, prompt, options, *, back=True):
        choices = options if isinstance(options, dict) else dict(enumerate(options, 1))
        if not choices:
            self.write(f'{prompt} Нет вариантов в выбранном снимке или каталоге.')
            raise _Back
        self.write(prompt)
        for n, (label, _) in choices.items():
            self.write(f'{n}. {label}')
        self.write('0. Назад' if back else '0. Выход')
        while True:
            raw = self.read('Номер: ').strip()
            if raw == '0':
                raise _Back
            try:
                return choices[int(raw)][1]
            except (ValueError, KeyError):
                self.write('Неверный выбор. Укажите номер из списка.')

    def concepts(self, subjects):
        return sorted(
            ((game_label(self.engine, uri), str(uri)) for uri in subjects),
            key=lambda pair: (pair[0].casefold(), pair[1]),
        )

    def people(self, members):
        rows = [
            (game_label(self.engine, uri), uid) for uid, uri in self.engine.by_id.items() if uri in members
        ]
        counts = Counter(name for name, _ in rows)
        return [
            (f'{name} (ID {uid})' if counts[name] > 1 else name, uid)
            for name, uid in sorted(rows, key=lambda row: (row[0].casefold(), row[1]))
        ]

    def threats(self):
        g = self.engine.graph
        threats = set(g.subjects(X.hasAction, None))
        for cls in g.transitive_subjects(RDFS.subClassOf, X.EnemyType):
            threats.update(g.subjects(RDF.type, cls))
        return self.concepts(threats)

    def effects(self):
        g = self.engine.graph
        effects = set(g.subjects(RDF.type, X.StatusEffect))
        for relation in (X.mayCauseEffect, X.preventsEffect, X.removesEffect):
            effects.update(g.objects(None, relation))
        return self.concepts(effects)

    def replacement_outcome(self):
        e = self.engine
        soldier = self.choose('Кого заменить в отряде?', self.people(e.squad))
        choices = [
            (outcome_label(e, str(row.phase), row.outcome), (str(row.phase), row.outcome))
            for row in catalogue_outcomes(e)
        ]
        phase, outcome = self.choose(
            'Какой результат проверить?', sorted(choices, key=lambda item: (item[0].casefold(), item[1]))
        )
        if phase == 'direct':
            return {'soldier': soldier, 'task': str(outcome)}
        return {'soldier': soldier, 'phase': phase, 'effect': str(outcome)}

    def parameters(self, number):
        e = self.engine
        if number != 9 and not e.squad:
            self.write('В снимке нет выбранного отряда. Этот вопрос требует выбранный отряд.')
            raise _Back
        if number == 1:
            return {'soldier': self.choose('Кого исключить из отряда?', self.people(e.squad))}
        if number in (2, 6):
            return {}
        if number == 3:
            soldier = self.choose('Кого убрать из отряда?', self.people(e.squad))
            other = self.choose('Кого взять из резерва?', self.people(e.reserve))
            return {'soldier': soldier, 'other': other}
        if number == 4:
            return {'effect': self.choose('От какого эффекта нужна защита?', self.effects())}
        if number == 5:
            target = self.choose('Кто из бойцов отряда пострадал?', self.people(e.squad))
            return {'target': target, 'effect': self.choose('Какой эффект нужно снять?', self.effects())}
        if number == 7:
            return self.replacement_outcome()
        if number == 8:
            return {'threat': self.choose('Выберите противника:', self.threats())}
        return {
            'task': self.choose(
                'Для какого способа проверить носителей, экипировку, обучение и технологии?',
                self.concepts(e.rules),
            )
        }


def run_menu(engine, *, submit, input_fn=None, output_fn=None):
    menu = _Menu(engine, input if input_fn is None else input_fn, print if output_fn is None else output_fn)
    questions = {number: (label, number) for number, label in QUESTION_LABELS.items()}
    try:
        while True:
            try:
                number = menu.choose('Выберите компетентностный вопрос:', questions, back=False)
            except _Back:
                break
            try:
                params = menu.parameters(number)
                menu.write(submit(number, params))
            except _Back:
                continue
            except ValueError as exc:
                menu.write(f'Ошибка: {exc}')
            else:
                while menu.read('Нажмите Enter, чтобы продолжить... ').strip():
                    pass
    except (EOFError, StopIteration, KeyboardInterrupt):
        pass
    return None


def scenario_conditions(engine, path):
    """Связывает условия из JSON с бойцами выбранного снимка."""
    rows = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(rows, list):
        raise ValueError('Сценарные условия должны быть массивом JSON.')
    out = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {'condition', 'actor', 'target', 'value'}:
            raise ValueError('Каждое условие задаётся полями condition, actor, target, value.')
        if type(row['value']) is not bool or not isinstance(row['condition'], str):
            raise ValueError('Условие: требуется строка condition и булево value.')
        name = row['condition']
        condition = _uri(name)
        if (condition, RDF.type, X.BattleCondition) not in engine.graph:
            raise ValueError(f'Неизвестное условие: {name}')
        key = (
            condition,
            engine.unit(row['actor']),
            None if row['target'] is None else engine.unit(row['target']),
        )
        if key in out:
            raise ValueError('Повторное условие для одной пары исполнителя и цели.')
        out[key] = row['value']
    return out


def _execute(number, engine, params, *, show_sparql, raw=False):
    if not (show_sparql or raw):
        return run(number, engine, **params)

    serialized = None

    def capture(source, inputs, result):
        nonlocal serialized
        if raw:
            serialized = result.serialize(format='json').decode('utf-8')
        if show_sparql:
            print('Итоговый SELECT:', source.rstrip(), 'Параметры initBindings:', sep='\n', file=sys.stderr)
            for name, value in inputs.items():
                print(f'?{name} = {value.n3()}', file=sys.stderr)
            print(
                f'Исходные строки SELECT: {len(result.bindings)} (пустая ячейка — нет значения)',
                file=sys.stderr,
            )
            print(*(f'?{var}' for var in result.vars), sep='\t', file=sys.stderr)
            for binding in result.bindings:
                print(
                    *(binding[var].n3() if var in binding else '' for var in result.vars),
                    sep='\t',
                    file=sys.stderr,
                )

    with observe_select(capture):
        answer = run(number, engine, **params)
    if raw and serialized is None:
        raise ValueError('SELECT не выполнялся: в снимке нет выбранного отряда.')
    return serialized if raw else answer


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--menu', action='store_true', help='меню вопросов и параметров (режим по умолчанию)')
    mode.add_argument('--list', action='store_true', help='список вопросов и примеры запуска через -q')
    mode.add_argument('--question', '-q', type=int, choices=SCHEMA, help='номер компетентностного вопроса')
    p.add_argument(
        '--format',
        choices=('text', 'json', 'sparql'),
        default='text',
        help='ответ (text), отчёт (json) или исходный SPARQL Results JSON (sparql)',
    )
    p.add_argument(
        '--show-sparql',
        action='store_true',
        help='показать итоговый SELECT, параметры и строки RDFLib в stderr перед ответом',
    )
    p.add_argument('--rdf', type=Path, action='append', help='Turtle-файл снимка (можно повторить)')
    p.add_argument('--snapshot', help='SHA-256 или URI при нескольких снимках')
    for key in ('soldier', 'other', 'target'):
        p.add_argument('--' + key, type=int, help='object_id бойца в данном снимке')
    for key in ('task', 'effect', 'threat'):
        p.add_argument('--' + key, help='локальное имя или полный IRI')
    p.add_argument(
        '--phase', choices=('remove', 'prevent'), help='искомый результат № 7: снять или предотвратить эффект'
    )
    p.add_argument('--conditions', type=Path, help='явные допущения сценария в JSON (не меняют RDF)')
    args = vars(p.parse_args())
    if args.pop('list'):
        return _list_questions()
    n = args.pop('question')
    menu = args.pop('menu') or n is None
    output_format = args.pop('format')
    show_sparql = args.pop('show_sparql')
    try:
        engine = load_engine(args.pop('rdf'), args.pop('snapshot'))
        if menu:
            conditions_path = args.pop('conditions')
            if output_format != 'text' or any(value is not None for value in args.values()):
                p.error(
                    'Для меню параметры выбираются из списков; для явных параметров или JSON используйте -q.'
                )
            conditions = scenario_conditions(engine, conditions_path) if conditions_path is not None else None

            def submit(number, params):
                if conditions is not None and 'conditions' in SCHEMA[number][1]:
                    params = {**params, 'conditions': conditions}
                answer = _execute(number, engine, params, show_sparql=show_sparql)
                return render_answer(number, answer, engine)

            run_menu(engine, submit=submit)
            return
        params = {key: value for key, value in args.items() if value is not None}
        if 'conditions' in params:
            params['conditions'] = scenario_conditions(engine, params['conditions'])
        result = _execute(n, engine, params, show_sparql=show_sparql, raw=output_format == 'sparql')
    except (OSError, ValueError) as exc:
        p.exit(2, f'Ошибка: {exc}\n')
    if output_format == 'sparql':
        print(result)
    elif output_format == 'json':
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    else:
        print(render_answer(n, result, engine))


if __name__ == '__main__':
    main()
