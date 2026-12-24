"""Таблицы и пояснения к ответам в терминале."""

import re
import shutil
from itertools import zip_longest
from textwrap import wrap
from urllib.parse import unquote

from .labels import QUESTION_LABELS, game_label, method_label, outcome_label

__all__ = ['render_answer']

_STATUS = {
    'confirmed': 'Подтверждено',
    'conditional': 'Условно',
    'not_found': 'Не найдено',
    'catalogue_gap': 'Нет правила в каталоге',
}
_SCOPE = {'squad': 'в отряде', 'reserve': 'вне отряда', 'selection_unknown': 'состав неизвестен'}
_NEXT_STEPS = {
    'verify_acquisition_source': 'проверить источник получения предмета',
    'verify_acquisition_requirements': 'предмет открыт; проверить стоимость и условия изготовления',
    'verify_research_status_and_prerequisites': 'проверить требования и статус',
    'verify_issue_compatibility': 'предмет есть на складе; проверить совместимость',
    'verify_stock_before_acquisition': 'проверить фактический запас',
    'review_equipped_items': 'предмет уже выдан; проверить владельца',
}
_LINK = re.compile(r'(?:[a-z][a-z0-9+.-]*://|urn:)[^\s|<>«»]+', re.IGNORECASE)
_HASH = re.compile(r'(?<![\da-f])[\da-f]{64}(?![\da-f])', re.IGNORECASE)


def _local(value):
    text = str(value).rstrip('/')
    if _LINK.fullmatch(text):
        text = re.split(r'[/#:]', text)[-1].split('?', 1)[0]
    text = _HASH.sub('', unquote(text))
    text = re.sub(r'([A-Z])([A-Z][a-z])', r'\1 \2', text)
    text = re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', text)
    return ' '.join(text.replace('_', ' ').split()) or '—'


def _text(value):
    cleaned = _LINK.sub(lambda m: _local(m.group()), str(value))
    return ' '.join(_HASH.sub('', cleaned).split()).replace('|', '¦')


def _status(status):
    return _STATUS.get(status, 'Не определено')


def _table(columns, rows, empty='Записей нет.'):
    rows = [tuple(_text(cell) for cell in row) for row in rows]
    if not rows:
        return [empty]
    columns = tuple(map(_text, columns))
    limit = shutil.get_terminal_size(fallback=(120, 24)).columns
    budget = limit - 3 * (len(columns) - 1)
    if budget < 5 * len(columns):
        return [
            line
            for row in rows
            for title, cell in zip(columns, row, strict=False)
            for line in wrap(f'{title}: {cell}', max(1, limit))
        ]

    # По возможности оставляем место для самого длинного слова каждого столбца.
    data = list(zip(columns, *rows, strict=False))
    widths = [max(map(len, col)) for col in data]
    minima = [max(len(word) for cell in col for word in cell.split()) for col in data]
    if sum(minima) > budget:
        minima = [1] * len(columns)
    for used, i in enumerate(sorted(range(len(widths)), key=widths.__getitem__)):
        share = budget // (len(widths) - used)
        available = budget - sum(minima) + minima[i]
        widths[i] = min(widths[i], available, max(minima[i], share))
        budget -= widths[i]
        minima[i] = 0

    def lines(row):
        cells = [
            wrap(cell, width, break_on_hyphens=False) or ['']
            for cell, width in zip(row, widths, strict=False)
        ]
        for parts in zip_longest(*cells, fillvalue=''):
            yield ' | '.join(part.ljust(width) for part, width in zip(parts, widths, strict=False)).rstrip()

    output = [*lines(columns), '-+-'.join('-' * width for width in widths)]
    for row in rows:
        output.extend(lines(row))
    return output


def _scope_totals(groups):
    totals = ', '.join(
        f'{groups[key]} {label}'
        for key, label in _SCOPE.items()
        if groups[key] and key != 'selection_unknown'
    )
    return f' ({totals})' if totals else ''


def _sample_names(names, limit=3):
    names = list(dict.fromkeys(names))
    if not names:
        return '—'
    shown = ', '.join(names[:limit])
    return shown if len(names) <= limit else f'{shown} и ещё {len(names) - limit}'


class _Display:
    def __init__(self, engine):
        self.engine = engine
        self.labels = {}

    def label(self, identifier):
        if identifier is None:
            return '—'
        key = str(identifier)
        if key not in self.labels:
            self.labels[key] = _text(game_label(self.engine, identifier)) or _local(key)
        return self.labels[key]

    def person(self, value):
        if isinstance(value, dict):
            name = value.get('name')
            if name and not _LINK.fullmatch(str(name)) and not _HASH.fullmatch(str(name)):
                return _text(name)
            value = value.get('unit_id') or value.get('soldier')
        if value is None:
            return '—'
        try:
            unit = self.engine.unit(value)
        except (ValueError, KeyError, TypeError):
            return f'Боец {value}' if type(value) is int else self.label(value)
        label = self.label(unit)
        return f'Боец {value}' if type(value) is int and label == str(value) else label

    def methods(self, methods):
        labels = (f'{method_label(self.engine, m["rule"])} ({_status(m["status"]).lower()})' for m in methods)
        return '; '.join(dict.fromkeys(labels)) or 'Не найдено'

    def conditions(self, conditions):
        return '; '.join(dict.fromkeys(map(self.label, conditions))) or '—'

    def condition_details(self, carrier):
        return (
            '; '.join(
                f'{prefix}: {self.conditions(carrier[key])}'
                for key, prefix in (
                    ('missing_conditions', 'Проверить'),
                    ('assumed_conditions', 'Задано в сценарии'),
                    ('established_conditions', 'Подтверждено'),
                )
                if carrier.get(key)
            )
            or '—'
        )

    def protection_rows(self, targets):
        for target in targets:
            name = self.person(target)
            rules = target.get('rules', [])
            methods = [(rule, carrier) for rule in rules for carrier in rule['carriers']]
            if methods:
                for rule, carrier in methods:
                    yield (
                        name,
                        self.label(rule['rule']),
                        self.person(carrier),
                        _status(carrier.get('status')),
                        self.condition_details(carrier),
                    )
            else:
                ways = '; '.join(dict.fromkeys(self.label(rule['rule']) for rule in rules)) or '—'
                protection = (
                    'Применимый носитель не найден'
                    if target['status'] == 'not_found'
                    else _status(target['status'])
                )
                yield (name, ways, '—', protection, '—')

    def protection_table(self, targets):
        return _table(
            ('Кого защищаем', 'Способ защиты', 'Носитель', 'Защита', 'Условия'), self.protection_rows(targets)
        )

    def target(self, result):
        return [f'Цель: {self.person(result["target"])}'] if result.get('target') is not None else []

    def reserves(self, result):
        rows = result.get('rows', [])
        outcome = outcome_label(self.engine, result['requested_phase'], result['requested_outcome'])
        lead = [f'Заменяемый боец: {self.person(result["soldier"])}']
        if result.get('target') is None:

            def methods_with_scope(methods):
                return [(method_label(self.engine, m['rule']), self.label(m['scope'])) for m in methods]

            lead.append(f'Искомый результат: {outcome}')
            previous = methods_with_scope(result['outgoing_methods'])
            if previous:
                lead.append(
                    'Способ выбывающего: '
                    + '; '.join(dict.fromkeys(f'{name} ({scope})' for name, scope in previous))
                )
            else:
                lead.append('У выбывающего бойца такой способ не найден.')
                if rows:
                    lead.append(
                        'Перечисленные резервисты могут добавить этот результат, а не заменить прежний способ.'
                    )
            lead.append(f'Кандидатов вне отряда: {result["candidate_count"]}.')
            return lead + _table(
                ('Резервист', 'Способ', 'Область действия'),
                (
                    (self.person(row), name, scope)
                    for row in rows
                    for name, scope in dict.fromkeys(methods_with_scope(row['methods']))
                ),
                'Вне отряда не найдено носителей для этого результата.',
            )
        lead += [f'Сохраняемый результат: {outcome}', *self.target(result)]
        if result['status'] == 'outgoing_inapplicable':
            return lead + ['У выбывающего бойца не найден способ для этого результата и цели.']
        lead += [
            f'Способ выбывающего: {self.methods(result["outgoing_methods"])}',
            f'Кандидатов: {result["candidate_count"]} (подтверждено: {result["confirmed_count"]}, '
            f'условно: {result["conditional_count"]}).',
        ]
        table = _table(
            ('Резервист', 'Способ', 'Применимость'),
            (
                (
                    self.person(row),
                    '; '.join(dict.fromkeys(method_label(self.engine, m['rule']) for m in row['methods'])),
                    _status(row['status']),
                )
                for row in rows
            ),
            'Подходящих кандидатов для этого результата не найдено.',
        )
        return lead + table

    def resources(self, rules, *, stock_known):
        rows = []
        for rule in rules:
            name = self.label(rule['rule'])
            summary = rule['summary']
            carriers = rule['carriers']
            counts = summary['carriers']
            rows.append(
                (
                    name,
                    'Есть носители' if counts['total'] else 'Носители не найдены',
                    f'{counts["confirmed"]} подтверждено, {counts["conditional"]} условно'
                    + _scope_totals(counts)
                    + (f': {_sample_names(self.person(c) for c in carriers)}' if carriers else ''),
                )
            )
            for item, stock in summary['stock'].items():
                issued = summary['equipped'].get(item, 0)
                stock_text = f'× {stock} на складе' if stock_known else 'склад не выгружен'
                details = f'{self.label(item)} {stock_text}, {issued} выдано'
                step = summary.get('inventory_next_steps', {}).get(item)
                if step:
                    details += '; ' + _NEXT_STEPS[step]
                rows.append((name, 'Предметы кампании', details))
            assignments = summary['warehouse_assignments']
            if assignments['total']:
                rows.append(
                    (
                        name,
                        'Выдать со склада',
                        f'Потенциальных получателей: {assignments["total"]}'
                        + _scope_totals(assignments)
                        + '; проверить совместимость',
                    )
                )
            training = summary['training']
            if training['total']:
                learners = rule['training']
                abilities = ', '.join(
                    dict.fromkeys(self.label(a) for option in learners for a in option['abilities'])
                )
                rows.append(
                    (
                        name,
                        'Обучение',
                        f'В дереве ({abilities}): {training["total"]}{_scope_totals(training)}; '
                        'проверить стоимость навыка и доступ к обучению',
                    )
                )
                for option in sorted(learners, key=lambda a: a['roster_scope'] != 'squad'):
                    rows.append((name, 'Кандидат', self.training_candidate(option)))
            for tech in rule['technology']:
                lead = f'{self.label(tech["tech"])} → {self.label(tech["item"])}'
                completed = {'research': 'исследование завершено', 'project': 'проект завершён'}
                status = (
                    completed.get(tech['phase'], 'завершено')
                    if tech['status'] == 'completed'
                    else 'завершение не подтверждено'
                )
                step = _NEXT_STEPS[tech['next_step']]
                rows.append((name, 'Технология', f'{lead}: {status}; {step}'))
        return _table(
            ('Способ', 'Путь', 'Что известно'), rows, 'Для задачи нет описанных способов или путей получения.'
        )

    def training_candidate(self, option):
        name = self.person(option)
        rank = option.get('current_rank')
        rank_text = (
            f'ранг {rank}'
            if rank is not None and option.get('rank_origin') == 'serialized'
            else 'ранг не подтверждён'
        )
        requirements = ', '.join(
            dict.fromkeys(
                req['label'] or str(req['minimum_rank'])
                for req in option.get('rank_requirements', {}).values()
            )
        )
        rank_status = {'meets_rank_requirement': 'достаточен', 'rank_too_low': 'недостаточен'}.get(
            option['rank_status']
        )
        if requirements:
            rank_text += f' (требуется {requirements}' + (f', {rank_status})' if rank_status else ')')
        elif option['rank_status'] == 'requirements_unverified':
            rank_text += ' (порог не указан)'
        points = option.get('personal_ability_points')
        ap = f'{points} личных AP' if points is not None else 'личные AP не записаны'
        return f'{name} — {rank_text}; {ap}'

    def resource_question(self, result):
        title = [f'Искомый способ: {self.label(result.get("task"))}']
        if result.get('selected_squad_known') is False:
            title.append('Отряд не выбран: показаны ресурсы всей кампании, состав и резерв не определены.')
        stock_known = result['stock_known']
        primary = [rule for rule in result['rules'] if rule['rule'] == result['task']]
        alternatives = [rule for rule in result['rules'] if rule['rule'] != result['task']]
        lines = title + self.resources(primary, stock_known=stock_known)
        if alternatives:
            outcomes = dict.fromkeys(
                outcome_label(self.engine, task['kind'], task['outcome'])
                for rule in primary
                for task in rule['tasks']
            )
            lines += ['', 'Другие способы для того же результата: ' + '; '.join(outcomes)]
            lines += self.resources(alternatives, stock_known=stock_known)
        return lines

    def actions(self, result):
        rows, details = [], []
        for action in result.get('actions', []):
            name = self.label(action['action'])
            target = ', '.join(map(self.label, action.get('action_targets', []))) or '—'
            if not action.get('outcomes'):
                rows.append((name, target, 'Исход не описан', '—'))
            for outcome in action.get('outcomes', []):
                if outcome.get('kind') == 'direct':
                    rows.append(
                        (
                            name,
                            target,
                            self.label(outcome.get('outcome')),
                            'Не оценивается для прямого исхода',
                        )
                    )
                    continue
                effect = self.label(outcome.get('effect'))
                if outcome['coverage'] == 'catalogue_gap':
                    rows.append((name, target, effect, 'Предотвращение не описано'))
                    continue
                counts = outcome.get('target_counts', {})
                coverage = (
                    f'Подтверждено: {counts.get("confirmed", 0)}; условно: {counts.get("conditional", 0)}; '
                    f'применимый носитель не найден: {counts.get("not_found", 0)}'
                )
                rows.append((name, target, effect, coverage))
                if targets := outcome.get('targets'):
                    details += ['', f'Защита: {name} → {effect}', *self.protection_table(targets)]
        return [
            f'Противник: {self.label(result.get("threat"))}',
            *_table(
                ('Действие', 'Цель действия', 'Возможный исход', 'Защита бойцов отряда'),
                rows,
                'Действия этого противника в каталоге не описаны.',
            ),
            *details,
        ]

    def removal_rows(self, targets):
        methods = {}
        for victim in targets:
            for rule in victim['rules']:
                groups = methods.setdefault(rule['rule'], {})
                for carrier in rule['carriers']:
                    key = (_status(carrier['status']), self.condition_details(carrier))
                    people = groups.setdefault(key, {})
                    people.setdefault(carrier['unit_id'], []).append(self.person(victim))
        for rule, groups in methods.items():
            name = method_label(self.engine, rule)
            if not groups:
                yield name, '—', _status('not_found'), '—'
            for (status, details), people in groups.items():
                if len(groups) == 1:
                    yield name, ', '.join(self.person(uid) for uid in sorted(people)), status, details
                else:
                    # Один носитель может иметь разные статусы для разных целей.
                    for uid, allies in sorted(people.items()):
                        yield name, f'{self.person(uid)} → {", ".join(allies)}', status, details

    def protection(self, result):
        targets = result.get('targets', [])
        effect = self.label(result.get('effect'))
        lead = [f'Предотвращаемый эффект: {effect}']
        if targets and all(target['status'] == 'catalogue_gap' for target in targets):
            lead.append(
                f'В графе нет данных о способах предотвратить {effect}. Защиту бойцов оценить нельзя.'
            )
        else:
            lead += self.protection_table(targets)

        rows = list(self.removal_rows(result['removal_targets']))
        lead += ['', outcome_label(self.engine, 'remove', result['effect'])]
        lead += _table(
            ('Способ снятия', 'Кто может помочь союзнику', 'Применимость', 'Условия'),
            rows,
            f'В графе нет данных о способах снять {effect}.',
        )
        if rows:
            lead.append('Для проверки условий по конкретному бойцу выберите вопрос №5.')
        return lead

    def backups(self, result):
        rows = []
        has_target = result.get('target') is not None
        backup = {'none': 'Нет носителей', 'single': 'Один носитель', 'multiple': 'Есть подстраховка'}
        for row in result['rows']:
            outcomes = dict.fromkeys(
                outcome_label(self.engine, o['kind'], o['effect'] or row['rule'], enemy=o['enemy'])
                for o in row['outcomes']
            )
            means = dict.fromkeys(map(self.label, row['means']))
            people = (
                ', '.join(
                    f'{self.person(c)} ({_status(c["status"]).lower()})' if has_target else self.person(c)
                    for c in row['carriers']
                )
                or '—'
            )
            count = f'{row["carrier_count"]} — {backup[row["backup"]].lower()}'
            rows.append(('; '.join(outcomes), ' + '.join(means) or '—', people, count))
        people_column = 'Кто подходит для цели' if has_target else 'Кто в отряде'
        return self.target(result) + _table(('Результат', 'Способ', people_column, 'Носители'), rows)

    def replacements(self, result):
        changes = {
            'lost': 'Способ потерян',
            'gained': 'Способ появился',
            'reduced': 'Меньше подстраховки',
            'increased': 'Больше подстраховки',
            'unchanged': 'Без изменений',
        }
        rows = (
            (self.label(row['rule']), row['before'], row['after'], changes[row['change']])
            for row in result['rows']
        )
        return [f'Замена: {self.person(result["soldier"])} → {self.person(result["other"])}'] + _table(
            ('Способ', 'Носителей до', 'Носителей после', 'Изменение'),
            rows,
            'В каталоге нет описанных способов для сравнения.',
        )

    def lost_skills(self, result):
        rows = ((self.label(r['ability']), r['reserve_count'], r['names'] or '—') for r in result['rows'])
        return [f'Исключаем из отряда: {self.person(result["soldier"])}'] + _table(
            ('Способность', 'Носителей в резерве', 'Кто владеет'),
            rows,
            'Отряд не потеряет ни одной изученной способности.',
        )

    def unique_skills(self, result):
        rows = ((self.person(r), r['unique_count'], r['without_backup']) for r in result['rows'])
        return _table(('Боец', 'Уникальных в отряде', 'Из них нет в резерве'), rows)

    def treatment(self, result):
        target = result.get('target', {})
        effect = self.label(result.get('effect'))
        lead = [f'Цель: {self.person(target)}. Эффект: {effect} (уже действует по условию сценария).']
        rows = (
            (
                self.person(carrier),
                self.label(rule['rule']),
                _status(carrier.get('status')),
                self.condition_details(carrier),
            )
            for rule in target.get('rules', [])
            for carrier in rule['carriers']
        )
        empty = (
            f'В графе нет данных о способах снять {effect}.'
            if target.get('status') == 'catalogue_gap'
            else 'Носителей подходящего способа в отряде не найдено.'
        )
        return lead + _table(('Кто поможет', 'Способ снятия', 'Применимость', 'Условия'), rows, empty)


def render_answer(number, result, engine) -> str:
    """Преобразует ответ API в русскоязычные таблицы для терминала."""
    if number not in QUESTION_LABELS:
        raise ValueError(f'Нет вопроса №{number}')
    title = f'Вопрос №{number}. {_text(QUESTION_LABELS[number])}'
    if result.get('status') in ('no_selected_squad', 'unknown'):
        return f'{title}\n\nВ снимке нет выбранного отряда. Для этого вопроса ответ не определён.'
    display = _Display(engine)
    handler = {
        1: display.lost_skills,
        2: display.unique_skills,
        3: display.replacements,
        4: display.protection,
        5: display.treatment,
        6: display.backups,
        7: display.reserves,
        8: display.actions,
        9: display.resource_question,
    }[number]
    return '\n'.join([title, '', *handler(result)])
