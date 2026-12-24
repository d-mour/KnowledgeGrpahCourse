"""Импорт фактов из нормализованного снимка кампании WotC в RDF."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import quote

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS, XSD

X = Namespace('https://example.org/xcom-wotc/readiness#')
IMP = Namespace('https://example.org/xcom-wotc/import#')
REF = Namespace('https://example.org/xcom-wotc/data/ref/wotc/')
PROG = Namespace('https://example.org/xcom-wotc/progression#')
SNAPSHOTS = 'https://example.org/xcom-wotc/data/snapshot/'
_TYPES = {'class': X.SoldierClass, 'ability': X.Ability, 'item-type': X.ItemType, 'tech': PROG.Technology}
_LEGACY = {
    ('class', 'Specialist'): X.SpecialistClass,
    ('class', 'Grenadier'): X.GrenadierClass,
    ('ability', 'HaywireProtocol'): X.HaywireProtocol,
    ('item-type', 'FlashbangGrenade'): X.FlashbangGrenade,
}


def _integer(value, field, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(f'{field}: expected integer >= {minimum}, got {value!r}')
    return value


def _snapshot_id(project):
    source = project['source']
    if source.get('synthetic') is True:
        # У синтетического примера хешируется JSON, а не файл сохранения.
        content = json.dumps(project, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()
        return 'synthetic-' + hashlib.sha256(content).hexdigest()
    digest = source.get('sha256')
    if not isinstance(digest, str) or not re.fullmatch('[a-fA-F0-9]{64}', digest):
        raise ValueError('source.sha256: expected the SHA-256 of a real save')
    return digest.lower()


def build_graph(project: dict) -> Graph:
    """Преобразует нормализованную выгрузку в факты кампании без игровых правил."""
    graph = Graph()
    for prefix, ns in [('x', X), ('imp', IMP), ('ref', REF), ('prog', PROG)]:
        graph.bind(prefix, ns)
    source = project['source']
    snapshot_id = _snapshot_id(project)
    snapshot = URIRef(SNAPSHOTS + snapshot_id)
    evidence = URIRef(f'{snapshot}/source')
    graph.add((URIRef(f'{snapshot}/ontology'), RDF.type, OWL.Ontology))

    def value(subject, predicate, v, datatype=XSD.string):
        if v is not None:
            graph.add((subject, predicate, Literal(v, datatype=datatype)))

    def record(node, cls):
        graph.add((node, RDF.type, cls))
        graph.add((node, X.hasEvidenceSource, evidence))

    def template(kind, name):
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f'missing {kind} template name')
        node = _LEGACY.get((kind, name), REF[f'{kind}/{quote(name, safe="")}'])
        if kind in _TYPES:
            graph.add((node, RDF.type, _TYPES[kind]))
        value(node, X.gameId, name)
        return node

    graph.add((evidence, RDF.type, X.EvidenceSource))
    synthetic = source.get('synthetic') is True
    source_ref = (
        'synthetic project: ' + str(snapshot)
        if synthetic
        else f'{source.get("filename") or "save"} (sha256:{snapshot_id})'
    )
    value(evidence, X.sourceRef, source_ref)
    record(snapshot, IMP.CampaignSnapshot)
    if synthetic:
        value(snapshot, IMP.synthetic, True, XSD.boolean)
    else:
        value(snapshot, IMP.saveSHA256, snapshot_id)
    value(snapshot, IMP.filename, source.get('filename'))
    value(snapshot, IMP.schemaVersion, project.get('schema_version'))
    value(snapshot, IMP.gameVersion, project.get('game_version'))
    value(snapshot, IMP.tacticalSave, project.get('tactical_save'), XSD.boolean)
    value(snapshot, IMP.parserName, project.get('parser', {}).get('name'))
    value(snapshot, IMP.parserVersion, project.get('parser', {}).get('version'))

    item_ids = set()

    def item(owner, row, equipped):
        oid = _integer(row['object_id'], 'item.object_id', 1)
        if oid in item_ids:
            raise ValueError(f'item {oid} is listed more than once in this snapshot')
        item_ids.add(oid)
        node = URIRef(f'{snapshot}/item/{oid}')
        record(node, X.LoadoutEntry if equipped else X.StockEntry)
        graph.add((owner, X.hasLoadoutEntry if equipped else X.hasStockEntry, node))
        graph.add((node, X.ofItemType, template('item-type', row['template_name'])))
        value(node, X.sourceObjectId, str(oid))
        qty = row['quantity']
        n = _integer(qty['value'], f'item {oid} quantity', 1 if equipped else 0)
        if qty['origin'] not in ('serialized', 'known_game_default'):
            raise ValueError(f'item {oid}: unknown quantity origin')
        value(node, X.quantity, n, XSD.nonNegativeInteger)
        value(node, IMP.quantityOrigin, qty['origin'])
        if equipped:
            value(node, IMP.inventorySlot, row.get('inventory_slot'))

    def soldier_progression(unit, row, uid):
        rank = row.get('rank')
        if rank is not None:
            if isinstance(rank, dict):
                index = rank.get('value')
                origin = rank.get('origin', 'legacy_unspecified')
            else:
                index, origin = rank, 'legacy_unspecified'
            if origin not in ('serialized', 'known_game_default', 'legacy_unspecified'):
                raise ValueError(f'soldier {uid}: unknown rank origin')
            value(unit, IMP.currentRank, _integer(index, f'soldier {uid} rank'), XSD.nonNegativeInteger)
            value(unit, IMP.rankOrigin, origin)
        points = row.get('personal_ability_points')
        if points is not None:
            if not isinstance(points, dict) or points.get('origin') != 'serialized':
                raise ValueError(f'soldier {uid}: personal ability points must come from the save')
            value(
                unit,
                IMP.personalAbilityPoints,
                _integer(points.get('value'), f'soldier {uid} personal ability points'),
                XSD.nonNegativeInteger,
            )
            value(unit, IMP.personalAbilityPointsOrigin, 'serialized')

    soldiers = {}
    for row in project['soldiers']:
        uid = _integer(row['object_id'], 'soldier.object_id', 1)
        if uid in soldiers:
            raise ValueError(f'duplicate soldier object_id {uid}')
        soldier = soldiers[uid] = URIRef(f'{snapshot}/soldier/{uid}')
        record(soldier, X.SoldierState)
        graph.add((snapshot, IMP.hasSoldierState, soldier))
        value(soldier, IMP.unitId, uid, XSD.integer)
        name = ' '.join(n for n in (row.get('first_name'), row.get('last_name')) if n)
        if name:
            graph.add((soldier, RDFS.label, Literal(name)))
        value(soldier, IMP.nickname, row.get('nickname'))
        graph.add((soldier, X.hasSoldierClass, template('class', row['class_name'])))
        soldier_progression(soldier, row, uid)
        for idx, skill in enumerate(row['learned_abilities']):
            ability = template('ability', skill['name'])
            detail = URIRef(f'{soldier}/skill/{idx}')
            graph.add((soldier, X.learnedAbility, ability))
            graph.add((soldier, IMP.hasSkillRecord, detail))
            graph.add((detail, IMP.ability, ability))
            graph.add((detail, X.hasEvidenceSource, evidence))
            value(detail, IMP.origin, skill['origin'])
            value(detail, IMP.weaponSlot, skill.get('weapon_slot'))
            for key, prop in [
                ('rank_index', IMP.rankIndex),
                ('branch_index', IMP.branchIndex),
                ('required_rank', IMP.requiredRank),
            ]:
                value(detail, prop, skill.get(key), XSD.integer)
        for option in row.get('training_options', []):
            graph.add((soldier, PROG.hasTrainingOption, template('ability', option['ability_name'])))
        for entry in row['equipment']:
            if entry.get('owner_object_id') != uid:
                raise ValueError(f'equipment owner mismatch on soldier {uid}, item {entry["object_id"]}')
            item(soldier, entry, True)

    for research in project.get('research_records', []):
        if research.get('completion_status') == 'completed':
            graph.add((snapshot, PROG.completedTech, template('tech', research['template_name'])))

    stock = None
    if 'warehouse_items' in project:
        stock = URIRef(f'{snapshot}/stock')
        record(stock, X.StockSnapshot)
        graph.add((snapshot, IMP.stockSnapshot, stock))
        for entry in project['warehouse_items']:
            item(stock, entry, False)

    squad = URIRef(f'{snapshot}/squad')
    indices, members = set(), set()
    for row in project['squad_slots']:
        idx = _integer(row['slot_index'], 'slot_index')
        if idx in indices:
            raise ValueError(f'duplicate slot_index {idx}')
        indices.add(idx)
        uid = row['soldier_object_id']
        if uid is None:
            continue
        _integer(uid, 'soldier_object_id', 1)
        if uid not in soldiers or uid in members:
            raise ValueError(f'slot {idx}: unknown or repeated squad member {uid}')
        members.add(uid)
        slot = URIRef(f'{squad}/slot/{idx}')
        graph.add((squad, X.hasMember, soldiers[uid]))
        graph.add((squad, IMP.hasSlot, slot))
        graph.add((slot, IMP.occupant, soldiers[uid]))
        value(slot, IMP.slotIndex, idx, XSD.integer)
    expected = project.get('summary', {}).get('selected_squad_count')
    if expected is not None and _integer(expected, 'selected_squad_count') != len(members):
        raise ValueError('selected_squad_count does not agree with squad_slots')
    if members:
        record(squad, X.SquadSnapshot)
        value(squad, X.rosterComplete, True, XSD.boolean)
        graph.add((snapshot, IMP.selectedSquad, squad))
        scenario = URIRef(f'{snapshot}/scenario/A')
        record(scenario, X.Scenario)
        if not synthetic:
            graph.add((scenario, RDF.type, X.CampaignBasedScenario))
        graph.add((scenario, X.basedOnSnapshot, snapshot))
        graph.add((scenario, X.hasSquad, squad))
        if stock is not None:
            graph.add((scenario, X.hasStock, stock))
    return graph


def main():
    ap = argparse.ArgumentParser(
        description=(
            'Import one normalized WotC campaign project (not a raw snapshot) as RDF facts.\n'
            '\n'
            'Usage: python scripts/kg/import_campaign.py PROJECT.json --output CAMPAIGN.ttl\n'
            'No game rules, predicted threats, negative facts or fictional soldiers are added.\n'
        )
    )
    ap.add_argument('project', type=Path, help='normalized campaign_project JSON')
    ap.add_argument('--output', '-o', type=Path, required=True, help='destination Turtle file')
    args = ap.parse_args()
    try:
        if args.output.exists() and args.output.samefile(args.project):
            ap.error('output must differ from the input JSON')
        graph = build_graph(json.loads(args.project.read_text(encoding='utf-8')))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        graph.serialize(destination=args.output, format='turtle')
    except (OSError, KeyError, TypeError, ValueError) as exc:
        ap.exit(1, f'Import failed: {exc}\n')
    print(f'{len(graph)} triples -> {args.output}')


if __name__ == '__main__':
    main()
