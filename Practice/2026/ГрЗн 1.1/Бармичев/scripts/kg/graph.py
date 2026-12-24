"""Загрузка снимков XCOM, временные RDF-представления и выполнение SPARQL."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from weakref import WeakKeyDictionary

from rdflib import (
    RDF,
    BNode,
    ConjunctiveGraph,
    Dataset,
    Graph,
    Literal,
    Namespace,
    URIRef,
)
from rdflib.graph import DATASET_DEFAULT_GRAPH_ID
from rdflib.namespace import OWL
from rdflib.plugins.sparql import prepareQuery
from rdflib.term import Identifier

X = Namespace('https://example.org/xcom-wotc/readiness#')
IMP = Namespace('https://example.org/xcom-wotc/import#')
PROG = Namespace('https://example.org/xcom-wotc/progression#')
ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RDF = ROOT / 'data/graphs/save_test_a.ttl'
ONTOLOGY = ROOT / 'ontology'
MODULES = ONTOLOGY / 'modules'
# RDFLib не загружает owl:imports автоматически.
DEFAULT_RULES = (
    ONTOLOGY / 'XCOM_WotC.owl',
    MODULES / 'actions.ttl',
    MODULES / 'progression.ttl',
    MODULES / 'scenario.ttl',
    MODULES / 'import-vocabulary.ttl',
)
QUERIES = ROOT / 'queries'
VIEW = Namespace('urn:xcom:view:')
SCENARIO = Namespace('https://example.org/xcom-wotc/scenario#')
CARRIERS_GRAPH = VIEW.carriers
APPLICABILITY_GRAPH = VIEW.applicability
SCENARIO_GRAPH = URIRef('urn:xcom:scenario')
SCENARIO_ONTOLOGY = URIRef(str(SCENARIO).removesuffix('#'))
_RESERVED = {CARRIERS_GRAPH, APPLICABILITY_GRAPH, SCENARIO_GRAPH, VIEW.resources}


def _uri(ref):
    text = str(ref)
    return URIRef(text) if ':' in text else X[text]


def _values(g, subject, predicate):
    return sorted(set(g.objects(subject, predicate)), key=str)


class Readiness:
    """Индекс бойцов, отряда и резерва для одного снимка кампании."""

    def __init__(self, graph, snapshot=None):
        self.graph = graph
        candidates = set(graph.subjects(RDF.type, IMP.CampaignSnapshot))
        if snapshot is not None:
            candidates = {
                s
                for s in candidates
                if str(s) == str(snapshot) or str(graph.value(s, IMP.saveSHA256)) == str(snapshot)
            }
        if len(candidates) != 1:
            raise ValueError('Select exactly one imported CampaignSnapshot (URI or SHA-256).')
        self.snapshot = candidates.pop()
        self.soldiers = frozenset(graph.objects(self.snapshot, IMP.hasSoldierState))
        self.by_id = {}
        for soldier in self.soldiers:
            ids = _values(graph, soldier, IMP.unitId)
            if len(ids) != 1 or int(ids[0]) in self.by_id:
                raise ValueError(f'Missing or non-unique soldier ID in snapshot: {soldier}')
            self.by_id[int(ids[0])] = soldier
        squads = _values(graph, self.snapshot, IMP.selectedSquad)
        if len(squads) > 1:
            raise ValueError('Snapshot contains more than one selected squad.')
        self.selected = squads[0] if squads else None
        self.squad = (
            frozenset(graph.objects(self.selected, X.hasMember)) if self.selected is not None else frozenset()
        )
        if not self.squad <= self.soldiers:
            raise ValueError('A selected squad member is not a soldier of this snapshot.')
        # Если отряд не выбран, резерв неизвестен.
        self.reserve = self.soldiers - self.squad if self.selected is not None else frozenset()
        self.rules = frozenset(graph.subjects(RDF.type, X.Countermeasure))

    @classmethod
    def load(cls, path=DEFAULT_RDF, rules=None, snapshot=None):
        files = [path] if isinstance(path, (str, Path)) else list(path)
        rules = DEFAULT_RULES if rules is None else rules
        if isinstance(rules, (str, Path)):
            rules = [rules]
        graph = Graph()
        for file in [*files, *rules]:
            file = Path(file)
            graph.parse(file, format='xml' if file.suffix == '.owl' else None)
        return cls(graph, snapshot)

    def unit(self, unit_id):
        if URIRef(str(unit_id)) in self.soldiers:
            return URIRef(str(unit_id))
        try:
            return self.by_id[int(unit_id)]
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError(f'Not a soldier in the selected snapshot: {unit_id}') from exc


def load_engine(files=None, snapshot=None):
    return Readiness.load(files or DEFAULT_RDF, snapshot=snapshot)


@dataclass
class _Entry:
    snapshot: URIRef
    base: frozenset
    carriers: frozenset
    without_scenario: frozenset | None = None
    effects: frozenset | None = None
    resources: frozenset | None = None


_cache = WeakKeyDictionary()


@lru_cache(maxsize=5)
def _prepared_view(filename):
    return prepareQuery((QUERIES / 'views' / filename).read_text(encoding='utf-8'))


@lru_cache(maxsize=1)
def _default_vocabulary():
    return frozenset(Graph().parse(MODULES / 'scenario.ttl'))


def _base_and_source_scenario(graph, *, include_scenario):
    if not isinstance(graph, ConjunctiveGraph):
        return frozenset(graph), None
    base, evidence = set(), None
    contexts = graph.graphs() if isinstance(graph, Dataset) else graph.contexts()
    for context in contexts:
        if include_scenario and context.identifier == SCENARIO_GRAPH:
            evidence = context
        elif context.identifier not in _RESERVED:
            base.update(context)
    return frozenset(base), evidence


def _scenario_facts(dataset, engine, source, conditions):
    """Объединяет условия из RDF и JSON в одном графе для проверки SHACL."""
    out = dataset.graph(SCENARIO_GRAPH)
    if source:
        scenes = set(source.subjects(SCENARIO.forSnapshot, engine.snapshot))
        facts = {evidence for scene in scenes for evidence in source.objects(scene, SCENARIO.hasEvidence)}
        for node in scenes | facts:
            for triple in source.triples((node, None, None)):
                out.add(triple)
    if conditions:
        scene = BNode()
        out.add((scene, RDF.type, SCENARIO.TacticalScenario))
        out.add((scene, SCENARIO.forSnapshot, engine.snapshot))
        seen = set()
        for (condition, actor, target), value in conditions.items():
            if type(value) is not bool:
                raise ValueError('Condition evidence must be True or False.')
            condition = _uri(condition)
            if (condition, RDF.type, X.BattleCondition) not in dataset:
                raise ValueError(f'Unknown battle condition: {condition}')
            actor = engine.unit(actor)
            target = (
                VIEW.UnspecifiedTarget
                if target is None or target == VIEW.UnspecifiedTarget
                else engine.unit(target)
            )
            for unit in (actor, target) if target != VIEW.UnspecifiedTarget else (actor,):
                if (engine.snapshot, IMP.hasSoldierState, unit) not in dataset:
                    raise ValueError('Scenario actor and target must belong to the selected snapshot.')
            key = (condition, actor, target)
            if key in seen:
                raise ValueError('Duplicate condition evidence for the same actor and target.')
            seen.add(key)
            evidence = BNode()
            out.add((scene, SCENARIO.hasEvidence, evidence))
            for prop, term in (
                (RDF.type, SCENARIO.ConditionEvidence),
                (SCENARIO.actor, actor),
                (SCENARIO.target, target),
                (SCENARIO.condition, condition),
                (SCENARIO.value, Literal(value)),
            ):
                out.add((evidence, prop, term))
    if out:
        from pyshacl import validate

        conforms, _, report = validate(dataset, shacl_graph=Graph().parse(ONTOLOGY / 'shapes/scenario.ttl'))
        if not conforms:
            raise ValueError(f'Invalid scenario RDF: {report}')
    return bool(out)


def _construct(dataset, filename, snapshot, **params):
    return frozenset(
        dataset.query(_prepared_view(filename), initBindings={'snapshot': snapshot, **params}).graph
    )


def _extend(graph, triples):
    graph.addN((s, p, o, graph) for s, p, o in triples)


def view_dataset(
    engine, conditions=None, *, applicability=True, include_scenario=True, resources=False, effects=True
):
    """Строит временные представления для выбранного снимка, не меняя исходный граф.

    Ключи conditions — тройки (условие, исполнитель, цель или None), значения — True или False.
    При include_scenario=False игнорируются и conditions, и сценарий из RDF.
    """
    base, source_scenario = _base_and_source_scenario(engine.graph, include_scenario=include_scenario)
    if (SCENARIO_ONTOLOGY, RDF.type, OWL.Ontology) not in base:
        # Явные правила снимка имеют приоритет над значениями из словаря сценариев.
        given_scopes = {s for s, p, _ in base if p == X.hasTargetScope}
        given_mechanisms = {s for s, p, _ in base if p == SCENARIO.establishedBy}
        base |= frozenset(
            (s, p, o)
            for s, p, o in _default_vocabulary()
            if not (p == X.hasTargetScope and s in given_scopes)
            and not (p in (SCENARIO.establishedBy, SCENARIO.requiredItem) and s in given_mechanisms)
        )
    dataset = Dataset(default_union=True)
    _extend(dataset.graph(DATASET_DEFAULT_GRAPH_ID), base)
    cached = _cache.get(engine)
    if cached is None or cached.snapshot != engine.snapshot or cached.base != base:
        cached = _Entry(engine.snapshot, base, _construct(dataset, 'carriers.rq', engine.snapshot))
        _cache[engine] = cached
    _extend(dataset.graph(CARRIERS_GRAPH), cached.carriers)
    if resources:
        if cached.resources is None:
            cached.resources = _construct(dataset, 'resource-options.rq', engine.snapshot)
        _extend(dataset.graph(VIEW.resources), cached.resources)
    has_scenario = False
    if include_scenario and (source_scenario or conditions):
        has_scenario = _scenario_facts(dataset, engine, source_scenario, conditions)
    if applicability:
        graph = dataset.graph(APPLICABILITY_GRAPH)
        if not has_scenario and cached.without_scenario is not None:
            _extend(graph, cached.without_scenario)
        else:
            _extend(
                graph,
                _construct(dataset, 'applicability.rq', engine.snapshot, hasScenario=Literal(has_scenario)),
            )
            _extend(graph, _construct(dataset, 'applicability-status.rq', engine.snapshot))
            if not has_scenario:
                cached.without_scenario = frozenset(graph)
        if effects:
            summary = None if has_scenario else cached.effects
            if summary is None:
                summary = _construct(dataset, 'effect-status.rq', engine.snapshot)
                if not has_scenario:
                    cached.effects = summary
            _extend(graph, summary)
    return dataset


_observer = ContextVar('select_observer', default=None)


@contextmanager
def observe_select(callback):
    """Передаёт наблюдателю исходный SELECT и его результат до сборки ответа."""
    token = _observer.set(callback)
    try:
        yield
    finally:
        _observer.reset(token)


@lru_cache(maxsize=9)
def _prepared_select(number):
    if number not in range(1, 10):
        raise ValueError(f'Unknown question {number}')
    source = (QUERIES / f'cq{number:02d}.rq').read_text(encoding='utf-8')
    return source, prepareQuery(source)


def select(engine, number, *, conditions=None, applicability=False, **bindings):
    """Запускает итоговый SELECT над снимком и временными SPARQL-представлениями."""
    if 'snapshot' in bindings:
        raise ValueError('Snapshot selection belongs to Readiness.')
    terms = {
        key: value if isinstance(value, Identifier) else Literal(value)
        for key, value in bindings.items()
        if value is not None
    }
    # Без выбранной цели вопросы №6 и №7 оценивают состав, а не условия хода.
    roster_only = number in (6, 7) and terms.get('target') == VIEW.UnspecifiedTarget
    dataset = (
        engine.graph
        if number in (1, 2)
        else view_dataset(
            engine,
            conditions,
            applicability=applicability,
            include_scenario=not roster_only,
            resources=number == 9,
            effects=number in (4, 5, 8),
        )
    )
    source, query = _prepared_select(number)
    inputs = {'snapshot': engine.snapshot, **terms}
    result = dataset.query(query, initBindings=inputs)
    if observer := _observer.get():
        observer(source, inputs, result)
    return list(result)
