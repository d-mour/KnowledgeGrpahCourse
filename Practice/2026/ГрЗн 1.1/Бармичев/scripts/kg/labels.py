"""Названия игровых сущностей и краткие описания правил для интерфейса."""

import re
from urllib.parse import unquote

from rdflib import RDF, RDFS, Namespace, URIRef

from .graph import PROG, X, _uri

_REF = Namespace('https://example.org/xcom-wotc/data/ref/wotc/')
_NAMES = {
    X.HaywireProtocol: 'Haywire Protocol',
    _REF['ability/RevivalProtocol']: 'Revival Protocol',
    _REF['ability/Solace']: 'Solace',
    _REF['ability/Mindspin']: 'Mindspin',
    _REF['item-type/MindShield']: 'Mind Shield',
    _REF['item-type/BluescreenRounds']: 'Bluescreen Rounds',
    _REF['tech/AutopsySectoid']: 'Sectoid Autopsy',
    _REF['tech/Bluescreen']: 'Bluescreen Protocol',
    X.AdventMec: 'ADVENT MEC',
    X.Sectoid: 'Sectoid',
}
_LOCAL_NODES = {re.split(r'[/#]', str(uri))[-1]: uri for uri in _NAMES}
_GAME_TYPES = {
    X.Ability,
    X.ItemType,
    X.SoldierClass,
    X.SoldierState,
    X.StatusEffect,
    X.EnemyType,
    X.RoboticEnemyType,
    PROG.Technology,
}
_IRI = re.compile(r'^[a-z][a-z0-9+.-]*:(?://|[^/])', re.IGNORECASE)
_NON_ENGLISH_TEXT = re.compile(r'[а-яё]', re.IGNORECASE)


def _short_name(identifier):
    text = str(identifier).rstrip('/')
    if _IRI.match(text):
        text = re.split(r'[/#:]', text)[-1].split('?', 1)[0]
    text = unquote(text)
    text = re.sub(r'([A-Z])([A-Z][a-z])', r'\1 \2', text)
    text = re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', text)
    return ' '.join(text.replace('_', ' ').split()) or '—'


def _language(label):
    return (getattr(label, 'language', None) or '').lower().split('-')[0]


def game_label(engine, identifier):
    """Возвращает английское название или русское описание внутриигрового правила."""
    if identifier is None:
        return '—'
    text = str(identifier)
    node = URIRef(text) if _IRI.match(text) else _LOCAL_NODES.get(text, X[text])
    graph = engine.graph
    label = _label(graph, node)
    if (node, RDF.type, X.Countermeasure) in graph:
        means = {
            _label(graph, term)
            for predicate in (X.requiresAbility, X.requiresItem)
            for term in graph.objects(node, predicate)
        }
        extra = sorted(name for name in means if name.casefold() not in label.casefold())
        if extra:
            return f'{label} ({" + ".join(extra)})'
    return label


def _label(graph, node):
    labels = sorted((label for label in graph.objects(node, RDFS.label) if str(label).strip()), key=str)
    in_english = (
        node in _NAMES
        or str(node).startswith(str(_REF))
        or any(kind in _GAME_TYPES for kind in graph.objects(node, RDF.type))
    )
    if in_english:
        english = [label for label in labels if _language(label) == 'en']
        neutral = [
            label for label in labels if not _language(label) and not _NON_ENGLISH_TEXT.search(str(label))
        ]
        if english or neutral:
            return str((english or neutral)[0])
        game_id = graph.value(node, X.gameId)
        return _NAMES.get(node) or _short_name(game_id or node)

    russian = [label for label in labels if _language(label) == 'ru']
    neutral = [label for label in labels if not _language(label)]
    return str((russian or neutral or labels)[0]) if labels else _short_name(node)


_EFFECTS_RU = {X.Panic: 'паники', X.Disorientation: 'дезориентации', X.MindControl: 'контроля разума'}


def outcome_label(engine, phase, outcome=None, *, enemy=None):
    if phase in ('remove', 'prevent'):
        effect = _uri(outcome)
        suffix = _EFFECTS_RU.get(effect) or f'эффекта «{game_label(engine, effect)}»'
        return ('Снятие' if phase == 'remove' else 'Предотвращение') + ' ' + suffix
    if phase == 'direct' and outcome is not None:
        rule = _uri(outcome)
        phase = next(
            (
                str(code)
                for node in engine.graph.objects(rule, X.hasCountermeasurePhase)
                for code in engine.graph.objects(node, X.phaseCode)
            ),
            phase,
        )
        enemy = engine.graph.value(rule, X.addressesEnemyType)
    if phase == 'disable_attempt':
        return 'Попытка отключить ' + (game_label(engine, enemy) if enemy else 'робота')
    if phase == 'bonus_damage':
        return 'Дополнительный урон' + (f' по {game_label(engine, enemy)}' if enemy else '')
    return game_label(engine, outcome)


def method_label(engine, rule):
    if rule is None:
        return '—'
    rule = URIRef(rule)
    means = {
        game_label(engine, term)
        for predicate in (X.requiresAbility, X.requiresItem)
        for term in engine.graph.objects(rule, predicate)
    }
    return ' + '.join(sorted(means)) if means else game_label(engine, rule)


QUESTION_LABELS = {
    1: 'Какие способности отряд потеряет при исключении выбранного бойца?',
    2: 'Какие бойцы обладают наибольшим количеством уникальных для отряда способностей?',
    3: 'Как изменится число носителей каждого способа при замене бойца?',
    4: 'Кто защищён от выбранного эффекта и при каких условиях?',
    5: 'Кто и как может снять уже возникший негативный эффект с союзника?',
    6: 'У каких способов в отряде нет носителей, есть один или есть подстраховка?',
    7: 'Кто из резервистов позволяет достичь того же эффекта, что и у заменяемого бойца?',
    8: 'Что может сделать выбранный противник и как отряд от этого защищён?',
    9: 'Чего не хватает для выбранного способа и как его получить?',
}
