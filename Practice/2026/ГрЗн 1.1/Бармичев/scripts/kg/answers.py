"""Параметры девяти вопросов и сборка ответов из строк SELECT."""

from typing import NamedTuple

from rdflib import RDF, URIRef

from .graph import VIEW, X, _uri, select

# Обязательные и необязательные параметры каждого вопроса.
SCHEMA = {
    1: ({'soldier'}, set()),
    2: (set(), set()),
    3: ({'soldier', 'other'}, set()),
    4: ({'effect'}, {'conditions'}),
    5: ({'effect', 'target'}, {'conditions'}),
    6: (set(), {'target', 'conditions'}),
    7: ({'soldier'}, {'task', 'phase', 'effect', 'target', 'conditions'}),
    8: ({'threat'}, {'conditions'}),
    9: ({'task'}, set()),
}


def _soldier(engine, params, key):
    value = params.get(key)
    if type(value) is not int:
        raise ValueError(f'{key}: expected a snapshot-local integer soldier ID')
    return engine.unit(value)


def _reference(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'Expected {name} IRI or local name')
    return _uri(value)


def _skills(number, engine, params):
    if number == 1:
        uid = params['soldier']
        if type(uid) is not int or (soldier := engine.unit(uid)) not in engine.squad:
            raise ValueError('Укажите ID бойца из выбранного отряда.')
        rows = select(engine, number, soldier=soldier)
        return {
            'status': 'ok',
            'soldier': uid,
            'rows': [
                {'ability': str(r.ability), 'reserve_count': int(r.reserveCount), 'names': str(r.names or '')}
                for r in rows
            ],
        }

    return {
        'status': 'ok',
        'rows': [
            {
                'unit_id': int(r.unit),
                'name': str(r.name or ''),
                'unique_count': int(r.uniqueCount),
                'without_backup': int(r.withoutBackup),
            }
            for r in select(engine, number)
        ],
    }


def compare(engine, soldier: int, other: int) -> dict:
    if type(soldier) is not int or type(other) is not int:
        raise ValueError('Укажите целочисленные ID выбывающего бойца и резервиста.')
    rows = select(engine, 3, outgoing=engine.unit(soldier), incoming=engine.unit(other))
    if not rows:
        raise ValueError('Выбывающий боец должен быть в выбранном отряде, а входящий — вне его.')
    return {
        'question': 3,
        'snapshot': str(engine.snapshot),
        'status': 'ok',
        'soldier': soldier,
        'other': other,
        'rows': [
            {
                'rule': str(row.rule),
                'before': int(row.before),
                'after': int(row.after),
                'change': str(row.change),
            }
            for row in rows
            if row.rule is not None
        ],
    }


def _comparison(_number, engine, params):
    return compare(engine, params['soldier'], params['other'])


def _identity(node, unit, label, status):
    return {'soldier': str(node), 'unit_id': int(unit), 'name': str(label or node), 'status': str(status)}


def _collect(targets, row, snapshot, effect, phase):
    # Из-за OPTIONAL одна пара «исполнитель — цель» может занимать несколько строк.
    victim = targets.setdefault(
        row.victim,
        {
            **_identity(row.victim, row.unit, row.label, row.targetStatus),
            'rules': {},
            'missing_conditions': set(),
        },
    )
    if row.rule is None:
        return
    rule = victim['rules'].setdefault(
        row.rule,
        {
            'snapshot': snapshot,
            'target': str(row.victim),
            'rule': str(row.rule),
            'status': str(row.ruleStatus),
            'tasks': [{'kind': phase, 'outcome': str(effect)}],
            'carriers': {},
        },
    )
    if row.actor is None:
        return
    carrier = rule['carriers'].setdefault(
        row.actor,
        {
            **_identity(row.actor, row.actorUnit, row.actorLabel, row.matchStatus),
            'missing_conditions': set(),
            'assumed_conditions': set(),
            'established_conditions': set(),
        },
    )
    for key, term in (
        ('missing_conditions', row.missing),
        ('assumed_conditions', row.assumed),
        ('established_conditions', row.established),
    ):
        if term is not None:
            carrier[key].add(str(term))
    if row.missing is not None:
        victim['missing_conditions'].add(str(row.missing))


def _targets(by_iri):
    result = []
    for victim in sorted(by_iri.values(), key=lambda row: row['unit_id']):
        rules = []
        for _, rule in sorted(victim['rules'].items()):
            carriers = []
            for actor in sorted(rule['carriers'].values(), key=lambda row: row['unit_id']):
                evidence = {k: sorted(v) for k, v in actor.items() if isinstance(v, set)}
                carriers.append({**actor, **evidence})
            rules.append({**rule, 'carriers': carriers})
        result.append({**victim, 'rules': rules, 'missing_conditions': sorted(victim['missing_conditions'])})
    return result


def _actions(rows, base, threat):
    actions = {}
    for row in rows:
        kind = str(row.resultKind)
        if kind == 'no_action':
            base['warnings'] = ['No action is listed for this enemy in the loaded catalogue.']
            continue
        action = actions.setdefault(row.action, {'action': str(row.action), 'outcomes': {}})
        if row.actionTarget is not None:
            action.setdefault('action_targets', set()).add(str(row.actionTarget))
        if kind == 'no_outcome':
            action['warnings'] = ['No outcome is modelled for this action.']
            continue
        outcome, collected = action['outcomes'].setdefault(
            (row.outcome, kind),
            (
                {
                    'coverage': str(row.coverage),
                    'target_counts': {},
                },
                {},
            ),
        )
        if kind == 'direct':
            outcome.update(outcome=str(row.outcome), kind=kind)
        else:
            outcome['effect'] = str(row.outcome)
            outcome['target_counts'] = {
                key: int(count)
                for key, count in (
                    ('confirmed', row.confirmed),
                    ('conditional', row.conditional),
                    ('not_found', row.notFound),
                    ('catalogue_gap', row.catalogueGap),
                )
                if int(count)
            }
            _collect(collected, row, base['snapshot'], row.outcome, 'prevent')
    result = []
    for _, action in sorted(actions.items()):
        outcomes = [
            {**data, 'targets': _targets(group)} for _, (data, group) in sorted(action['outcomes'].items())
        ]
        if 'action_targets' in action:
            action['action_targets'] = sorted(action['action_targets'])
        result.append({**action, 'outcomes': outcomes})
    return {**base, 'threat': str(threat), 'actions': result}


def _effects(number, engine, params):
    if engine.selected is None or not engine.squad:
        raise ValueError('This question requires a selected, nonempty squad in the snapshot.')
    base = {'question': number, 'snapshot': str(engine.snapshot), 'catalogue_complete': False}
    options = {'conditions': params.get('conditions'), 'applicability': True}
    if number == 8:
        threat = _reference(params.get('threat'), 'threat')
        return _actions(select(engine, number, threat=threat, **options), base, threat)

    effect = _reference(params.get('effect'), 'effect')
    base['effect'] = str(effect)
    if number == 5:
        if type(params.get('target')) is not int:
            raise ValueError('target must be the numeric ID of an affected squad member')
        options['target'] = engine.unit(params['target'])
    rows = select(engine, number, effect=effect, **options)
    if number == 5 and not rows:
        raise ValueError('The affected target must belong to the selected squad.')
    by_iri = {}
    removals = {}
    for row in rows:
        removing = number == 5 or row.relation == X.removesEffect
        _collect(
            removals if removing else by_iri,
            row,
            base['snapshot'],
            effect,
            'remove' if removing else 'prevent',
        )
        if str(row.targetStatus) == 'catalogue_gap':
            category = 'removal' if removing else 'preventive'
            warning = f'No {category} rule is recorded for this effect.'
            if warning not in base.setdefault('warnings', []):
                base['warnings'].append(warning)
    if number == 4:
        return {**base, 'targets': _targets(by_iri), 'removal_targets': _targets(removals)}
    return {
        **base,
        'assumption': 'The specified target already has the effect (scenario input, not a save fact).',
        'target': _targets(removals)[0],
    }


class _Outcome(NamedTuple):
    phase: str
    outcome: URIRef


def catalogue_outcomes(engine, *, seed=None):
    """Разные результаты из каталога, не ограниченные составом или выбранным бойцом."""
    graph = engine.graph
    choices = set()
    for rule in graph.subjects(RDF.type, X.Countermeasure):
        if seed is not None and rule != seed:
            continue
        effects = {
            _Outcome(phase, effect)
            for phase, relation in [('remove', X.removesEffect), ('prevent', X.preventsEffect)]
            for effect in graph.objects(rule, relation)
        }
        choices.update(effects or {_Outcome('direct', rule)})
    return sorted(choices)


def _carrier(row):
    return {
        'unit_id': int(row.unit),
        'soldier': str(row.actor),
        'name': str(row.name),
        'status': str(row.methodStatus),
    }


def _method(methods, row):
    carrier = methods.setdefault((row.actor, row.rule), _carrier(row))
    for key, value in (
        ('missing_conditions', row.missing),
        ('assumed_conditions', row.assumed),
        ('established_conditions', row.established),
    ):
        conditions = carrier.setdefault(key, [])
        if value is not None and str(value) not in conditions:
            conditions.append(str(value))
    return carrier


def _reserves(engine, params, target, ans):
    outgoing = _soldier(engine, params, 'soldier')
    task = params.get('task')
    if task is None:
        phase = params.get('phase')
        if phase not in ('remove', 'prevent'):
            raise ValueError('Укажите, нужно снять (remove) или предотвратить (prevent) эффект.')
        outcome = _reference(params.get('effect'), 'effect')
    else:
        seed = _reference(task, 'rule')
        resolved = catalogue_outcomes(engine, seed=seed)
        if not resolved:
            raise ValueError(f'Unknown catalogue rule: {seed}')
        if len(resolved) > 1:
            raise ValueError('Правило описывает несколько результатов; выберите --phase и --effect.')
        phase, outcome = str(resolved[0].phase), resolved[0].outcome
        ans['requested_rule'] = str(seed)
    if (engine.selected, X.hasMember, outgoing) not in engine.graph:
        raise ValueError('soldier must belong to the selected squad')
    if target != VIEW.UnspecifiedTarget and (
        target == outgoing or (engine.selected, X.hasMember, target) not in engine.graph
    ):
        raise ValueError('Цель должна остаться в отряде после замены.')
    if task is None and (phase, outcome) not in catalogue_outcomes(engine):
        raise ValueError(f'Граф не описывает такой результат: {outcome}')
    rows = select(
        engine,
        7,
        conditions=params.get('conditions'),
        applicability=True,
        departing=outgoing,
        requestedPhase=phase,
        requestedOutcome=outcome,
        target=target,
    )
    if not rows:
        raise ValueError('No SPARQL response for the selected snapshot.')
    summary = rows[0]
    status = str(summary.answerStatus)
    ans.update(
        status=status,
        soldier=params['soldier'],
        requested_phase=str(summary.requestedPhase),
        requested_outcome=str(summary.requestedOutcome),
        outgoing_methods=[],
        candidate_count=int(summary.candidateCount),
        confirmed_count=int(summary.confirmedCount),
        conditional_count=int(summary.conditionalCount),
    )
    if status == 'outgoing_inapplicable' and target != VIEW.UnspecifiedTarget:
        ans['warnings'] = [
            'Выбывающий боец не может выполнить заданную задачу для выбранной цели по данным графа.'
        ]
    people, methods = {}, {}
    for row in rows:
        if row.actor is None:
            continue
        method = _method(methods, row)
        method['rule'] = str(row.rule)
        method['scope'] = str(row.methodScope) if row.methodScope is not None else None
        if str(row.role) == 'outgoing':
            target_methods = ans['outgoing_methods']
        else:
            candidate = people.setdefault(
                row.actor,
                {
                    'unit_id': int(row.unit),
                    'name': str(row.name),
                    'status': str(row.actorStatus),
                    'methods': [],
                },
            )
            target_methods = candidate['methods']
        if method not in target_methods:
            target_methods.append(method)
    ans['rows'] = list(people.values())
    return ans


def _backups(engine, params, target, ans):
    summaries = {}
    for row in select(engine, 6, conditions=params.get('conditions'), applicability=True, target=target):
        summary = summaries.setdefault(
            row.rule,
            {
                'snapshot': ans['snapshot'],
                'rule': str(row.rule),
                'target': None if target == VIEW.UnspecifiedTarget else str(target),
                'status': str(row.status),
                'backup': str(row.backup),
                'carrier_count': int(row.carrierCount),
                'confirmed_count': int(row.confirmedCount),
                'conditional_count': int(row.conditionalCount),
                'carriers': [],
                'outcomes': [],
                'means': [],
            },
        )
        outcome = {
            'kind': str(row.kind),
            'effect': str(row.effect) if row.effect is not None else None,
            'enemy': str(row.enemy) if row.enemy is not None and row.effect is None else None,
        }
        if outcome not in summary['outcomes']:
            summary['outcomes'].append(outcome)
        if row.means is not None and str(row.means) not in summary['means']:
            summary['means'].append(str(row.means))
        if row.actor is not None:
            carrier = _carrier(row)
            if carrier not in summary['carriers']:
                summary['carriers'].append(carrier)
    ans['rows'] = list(summaries.values())
    return ans


def _roster(number, engine, params):
    choice = params.get('target')
    target = VIEW.UnspecifiedTarget if choice is None else _soldier(engine, params, 'target')
    ans = {'question': number, 'snapshot': str(engine.snapshot), 'status': 'ok', 'rows': [], 'target': choice}
    return (_reserves if number == 7 else _backups)(engine, params, target, ans)


NO_RULE = 'No rule in the loaded catalogue; not evidence that the squad is unprepared.'
_BUCKETS = {'carrier': 'carriers', 'issue': 'warehouse_assignments', 'train': 'training'}
_TOTALS = {
    'total': 'total',
    'confirmed': 'confirmed',
    'conditional': 'conditional',
    'squad': 'squadCount',
    'reserve': 'reserveCount',
    'selection_unknown': 'unknownCount',
}


def _append(items, value):
    if value not in items:
        items.append(value)


def _item(entries, item, node, quantity):
    _append(entries.setdefault(str(item), []), {'entry': str(node), 'quantity': int(quantity)})


def _gap(engine, task):
    snapshot = str(engine.snapshot)
    selected_known, stock_known = False, False
    entries, people, technologies = {}, {}, {}
    for row in select(engine, 9, task=task):
        route = str(row.route)
        if route == 'snapshot':
            selected_known = row.selectedSquadKnown.toPython()
            stock_known = row.stockKnown.toPython()
            continue
        rule = str(row.rule)
        entry = entries.setdefault(
            rule,
            {
                'snapshot': snapshot,
                'rule': rule,
                'target': None,
                'tasks': [],
                'carriers': [],
                'warehouse_assignments': [],
                'training': [],
                'technology': [],
                'summary': {
                    'stock': {},
                    'equipped': {},
                    **{b: dict.fromkeys(_TOTALS, 0) for b in _BUCKETS.values()},
                },
            },
        )
        if route == 'summary':
            entry['summary'][_BUCKETS[str(row.bucket)]] = {k: int(row[v]) for k, v in _TOTALS.items()}
            continue
        status = str(row.status) if row.status is not None else None
        if route == 'catalogue':
            entry['status'] = status
            _append(entry['tasks'], {'kind': str(row.kind), 'outcome': str(row.outcome)})
            if not row.hasRequirements.toPython():
                _append(
                    entry.setdefault('warnings', []), 'Rule lacks carrier requirements; no carrier inferred.'
                )
            continue
        if route in ('inventory', 'develop'):
            item = str(row.item)
            stock, equipped = int(row.stockTotal), int(row.equippedTotal)
            entry['summary']['stock'][item] = stock
            entry['summary']['equipped'][item] = equipped
            if route == 'inventory':
                entry['summary'].setdefault('inventory_next_steps', {})[item] = str(row.nextStep)
            else:
                tech = str(row.tech)
                technologies.setdefault(
                    (rule, item, tech),
                    {
                        'item': item,
                        'tech': tech,
                        'status': status,
                        'next_step': str(row.nextStep),
                        'phase': str(row.technologyPhase),
                        'unlock_status': str(row.unlockStatus),
                        'manufacture_status': str(row.manufactureStatus),
                        'stock_quantity': stock,
                        'equipped_quantity': equipped,
                    },
                )
            continue
        soldier = str(row.soldier)
        person = people.setdefault(
            (rule, route, soldier),
            {
                'soldier': soldier,
                'unit_id': int(row.unit),
                'name': str(row.name),
                'roster_scope': str(row.scope),
                'status': status,
            },
        )
        if route == 'carrier':
            person.setdefault('assumed_conditions', [])
            person.setdefault('established_conditions', [])
            for field, term in (
                ('classes', row['class']),
                ('learned', row.ability),
                ('missing_conditions', row.condition),
            ):
                values = person.setdefault(field, [])
                if term is not None:
                    _append(values, str(term))
            equipped = person.setdefault('equipped', {})
            if row.equipped is not None:
                _item(equipped, row.item, row.equipped, row.equippedQuantity)
        elif route == 'issue':
            items = person.setdefault('items', {})
            if row.itemMissing.toPython() and row.stockEntry is not None:
                _item(items, row.item, row.stockEntry, row.stockQuantity)
        elif route == 'train':
            person.setdefault('rank_status', str(row.rankStatus))
            person.setdefault('ap_status', str(row.apStatus))
            for field, term in (
                ('current_rank', row.currentRank),
                ('personal_ability_points', row.personalAbilityPoints),
            ):
                person.setdefault(field, int(term) if term is not None else None)
            for field, term in (
                ('rank_origin', row.rankOrigin),
                ('personal_ap_origin', row.personalAPOrigin),
            ):
                person.setdefault(field, str(term) if term is not None else None)
            abilities = person.setdefault('abilities', [])
            missing_items = person.setdefault('other_missing_items', [])
            rank_requirements = person.setdefault('rank_requirements', {})
            if row.abilityMissing.toPython():
                ability = str(row.ability)
                _append(abilities, ability)
                if row.requiredRank is not None:
                    rank_requirements[ability] = {
                        'minimum_rank': int(row.requiredRank),
                        'label': str(row.requiredRankLabel) if row.requiredRankLabel is not None else None,
                    }
            if row.itemMissing.toPython():
                _append(missing_items, str(row.item))

    for (rule, route, _), person in sorted(people.items()):
        for field in ('classes', 'learned', 'missing_conditions', 'abilities', 'other_missing_items'):
            if field in person:
                person[field].sort()
        for field in ('items', 'equipped'):
            for values in person.get(field, {}).values():
                values.sort(key=lambda i: i['entry'])
        entries[rule][_BUCKETS[route]].append(person)
    for (rule, _, _), option in sorted(technologies.items()):
        entries[rule]['technology'].append(option)
    for entry in entries.values():
        entry['tasks'].sort(key=lambda row: (row['kind'] != 'remove', row['kind'], row['outcome']))

    answer = {
        'question': 9,
        'snapshot': snapshot,
        'task': str(task),
        'selected_squad_known': selected_known,
        'stock_known': stock_known,
        'rules': [entries[r] for r in sorted(entries)],
    }
    if not entries:
        answer['warnings'] = [NO_RULE]
    if not selected_known:
        answer.setdefault('warnings', []).append(
            'No selected squad in this snapshot: squad/reserve split is unknown.'
        )
    return answer


def _resources(_number, engine, params):
    task = params.get('task')
    if not task:
        raise ValueError('Question 9 needs task: a countermeasure identifier.')
    return _gap(engine, _uri(task))


HANDLERS = {
    1: _skills,
    2: _skills,
    3: _comparison,
    4: _effects,
    5: _effects,
    6: _roster,
    7: _roster,
    8: _effects,
    9: _resources,
}


def run(number, engine, **params):
    """Проверяет параметры и возвращает ответ для выбранного снимка кампании."""
    if number not in SCHEMA:
        raise ValueError(f'Нет вопроса №{number}')
    params = {k: v for k, v in params.items() if v is not None}
    req, opt = SCHEMA[number]
    missing = req - params.keys()
    if number == 7:
        if 'task' not in params:
            missing |= {'phase', 'effect'} - params.keys()
        elif {'phase', 'effect'} & params.keys():
            raise ValueError('Укажите либо результат (--phase и --effect), либо идентификатор --task.')
    if missing:
        raise ValueError('Не заданы параметры: ' + ', '.join(sorted(missing)))
    if extra := params.keys() - (req | opt):
        raise ValueError('Параметры не применяются к этому вопросу: ' + ', '.join(sorted(extra)))
    if engine.selected is None and number != 9:
        return {
            'question': number,
            'status': 'no_selected_squad',
            'snapshot': str(engine.snapshot),
            'rows': [],
        }
    result = HANDLERS[number](number, engine, params)
    return {'question': number, 'snapshot': str(engine.snapshot), **result}
