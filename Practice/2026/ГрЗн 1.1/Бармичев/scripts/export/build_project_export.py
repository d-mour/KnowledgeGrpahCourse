"""Преобразует снимок WotC в JSON кампании."""

import argparse
import collections
import json
from pathlib import Path


def ref_id(reference):
    return reference.get('ObjectID', 0) or None


class Projection:
    """Разрешает ссылки между объектами снимка и отмечает пропуски в данных."""

    def __init__(self, objects):
        self.objects = objects
        self.issues = []
        self.defaults = []

    def resolve(self, reference, path):
        identifier = ref_id(reference)
        if identifier is None:
            return None
        if identifier not in self.objects:
            self.issues.append({'kind': 'unresolved_reference', 'path': path, 'object_id': identifier})
            return None
        return self.objects[identifier]

    def value_with_default(self, fields, name, default, path):
        if name in fields:
            return {'value': fields[name], 'origin': 'serialized'}
        self.defaults.append({'path': path + '.' + name, 'value': default})
        return {'value': default, 'origin': 'known_game_default'}

    def item_record(self, row):
        fields = row['fields']
        return {
            'object_id': row['id'],
            'template_name': fields.get('m_TemplateName'),
            'inventory_slot': fields.get('InventorySlot'),
            'owner_object_id': ref_id(fields.get('OwnerStateObject', {})),
            'quantity': self.value_with_default(fields, 'Quantity', 1, f'objects.{row["id"]}'),
            'ammo_serialized': fields.get('Ammo'),
            'weapon_upgrade_names': fields.get('m_arrWeaponUpgradeNames', []),
            'stat_boosts': fields.get('StatBoosts', []),
        }

    def learned_abilities(self, unit):
        fields = unit['fields']
        tree = fields.get('AbilityTree', [])
        rank = fields.get('m_SoldierRank', 0)
        result = []
        for index, choice in enumerate(fields.get('m_SoldierProgressionAbilties', [])):
            ability_rank = choice.get('iRank', 0)
            branch = choice.get('iBranch', 0)
            options = tree[ability_rank].get('Abilities', []) if 0 <= ability_rank < len(tree) else []
            if not 0 <= branch < len(options):
                self.issues.append(
                    {
                        'kind': 'invalid_ability_choice',
                        'soldier_id': unit['id'],
                        'choice_index': index,
                        'rank': ability_rank,
                        'branch': branch,
                    }
                )
                continue
            ability = options[branch]
            name = ability.get('AbilityName')
            if name and name != 'None':
                result.append(
                    {
                        'name': name,
                        'weapon_slot': ability.get('ApplyToWeaponSlot'),
                        'origin': 'soldier_progression',
                        'rank_index': ability_rank,
                        'branch_index': branch,
                    }
                )
        for ability in fields.get('AWCAbilities', []):
            if ability.get('bUnlocked', False) and rank >= ability.get('iRank', 0):
                details = ability.get('AbilityType', {})
                name = details.get('AbilityName')
                if name and name != 'None':
                    result.append(
                        {
                            'name': name,
                            'weapon_slot': details.get('ApplyToWeaponSlot'),
                            'origin': 'unlocked_awc',
                            'required_rank': ability.get('iRank', 0),
                        }
                    )
        return result

    @staticmethod
    def training_options(unit, learned):
        """Наличие навыка в дереве не гарантирует доступность обучения."""
        learned_names = {record['name'] for record in learned}
        return [
            {
                'ability_name': name,
                'rank_index': rank_index,
                'branch_index': branch_index,
                'selection_status': 'learned' if name in learned_names else 'not_verified',
                'eligibility': 'not_verified',
            }
            for rank_index, rank in enumerate(unit['fields'].get('AbilityTree', []))
            for branch_index, ability in enumerate(rank.get('Abilities', []))
            if (name := ability.get('AbilityName')) and name != 'None'
        ]

    def crew(self, hq):
        soldiers = []
        staff = []
        for index, reference in enumerate(hq.get('Crew', [])):
            unit = self.resolve(reference, f'headquarters.Crew[{index}]')
            if unit is None:
                continue
            fields = unit['fields']
            if not fields.get('m_SoldierClassTemplateName'):
                staff.append(
                    {
                        'object_id': unit['id'],
                        'object_type': unit['type'],
                        'template_name': fields.get('m_TemplateName'),
                        'first_name': fields.get('strFirstName'),
                        'last_name': fields.get('strLastName'),
                    }
                )
                continue
            soldiers.append(self.soldier_record(unit))
        return soldiers, staff

    def equipment(self, unit):
        fields = unit['fields']
        equipment = []
        for item_index, item_reference in enumerate(fields.get('InventoryItems', [])):
            item = self.resolve(item_reference, f'soldiers.{unit["id"]}.InventoryItems[{item_index}]')
            if item is None:
                continue
            record = self.item_record(item)
            if record['owner_object_id'] != unit['id']:
                self.issues.append(
                    {
                        'kind': 'equipment_owner_mismatch',
                        'soldier_id': unit['id'],
                        'item_id': item['id'],
                        'owner_id': record['owner_object_id'],
                    }
                )
            equipment.append(record)
        return equipment

    def soldier_record(self, unit):
        fields = unit['fields']
        equipment = self.equipment(unit)
        learned = self.learned_abilities(unit)
        stats = {stat.get('Type', 'eStat_Invalid'): stat for stat in fields.get('CharacterStats', [])}
        bonds = [bond for bond in fields.get('AllSoldierBonds', []) if bond.get('BondLevel', 0) > 0]
        return {
            'object_id': unit['id'],
            'template_name': fields.get('m_TemplateName'),
            'first_name': fields.get('strFirstName'),
            'last_name': fields.get('strLastName'),
            'nickname': fields.get('strNickName'),
            'class_name': fields['m_SoldierClassTemplateName'],
            'rank': self.value_with_default(fields, 'm_SoldierRank', 0, f'objects.{unit["id"]}'),
            # AbilityPoints — личные очки обучения, не ActionPoints текущего хода.
            **(
                {'personal_ability_points': {'value': fields['AbilityPoints'], 'origin': 'serialized'}}
                if 'AbilityPoints' in fields
                else {}
            ),
            'headquarters_status': self.value_with_default(
                fields, 'HQStatus', 'eStatus_Active', f'objects.{unit["id"]}'
            ),
            'mental_state': self.value_with_default(
                fields, 'MentalState', 'eMentalState_Ready', f'objects.{unit["id"]}'
            ),
            'captured': self.value_with_default(fields, 'bCaptured', False, f'objects.{unit["id"]}'),
            'staffing_slot_id': ref_id(fields.get('StaffingSlot', {})),
            'character_stats': stats,
            'learned_abilities': learned,
            'training_options': self.training_options(unit, learned),
            'equipment': equipment,
            'bonds': bonds,
            'negative_traits': fields.get('NegativeTraits', []),
            'acquired_traits': fields.get('AcquiredTraits', []),
            'pending_traits': fields.get('PendingTraits', []),
        }

    def inventory(self, hq):
        inventory = []
        for index, reference in enumerate(hq.get('Inventory', [])):
            item = self.resolve(reference, f'headquarters.Inventory[{index}]')
            if item is not None:
                inventory.append(self.item_record(item))
        return inventory

    def squad(self, hq):
        squad_slots = []
        for index, reference in enumerate(hq.get('Squad', [])):
            identifier = ref_id(reference)
            squad_slots.append({'slot_index': index, 'soldier_object_id': identifier})
            self.resolve(reference, f'headquarters.Squad[{index}]')
        return squad_slots


def parser_diagnostics(snapshot):
    unparsed = []
    unsupported = []

    def inspect_values(value, path):
        if isinstance(value, dict):
            if value.get('__unparsed_binary__'):
                unparsed.append({'path': path, 'byte_count': value['byte_count']})
            elif '__unsupported_java_type__' in value:
                unsupported.append({'path': path, 'type': value['__unsupported_java_type__']})
            else:
                for key, child in value.items():
                    inspect_values(child, f'{path}.{key}')
        elif isinstance(value, list):
            for index, child in enumerate(value):
                inspect_values(child, f'{path}[{index}]')

    inspect_values(snapshot, 'snapshot')
    return unparsed, unsupported


def research_records(objects):
    """Завершение исследования определяем по его счётчику, а не по бинарному полю штаба."""
    records = []
    for row in sorted(objects.values(), key=lambda row: row['id']):
        if row['type'] != 'XComGameState_Tech' or row.get('removed'):
            continue
        fields = row['fields']
        count = fields.get('TimesResearched')
        # Нулевой или отсутствующий счётчик не доказывает, что технологию не изучали.
        completed = type(count) is int and count > 0
        records.append(
            {
                'object_id': row['id'],
                'template_name': fields.get('m_TemplateName'),
                'completion_status': 'completed' if completed else 'not_verified',
                'times_researched': count,
                'completion_time': fields.get('CompletionTime'),
                'evidence_fields': [key for key in ('TimesResearched', 'CompletionTime') if key in fields],
            }
        )
    return records


def mission_metadata(objects):
    missions = []
    for row in objects.values():
        if row['type'] != 'XComGameState_MissionSite':
            continue
        fields = row['fields']
        generated = fields.get('GeneratedMission', {})
        mission = generated.get('Mission', {})
        missions.append(
            {
                'object_id': row['id'],
                'available_serialized': fields.get('Available'),
                'source': fields.get('Source'),
                'operation_name': generated.get('BattleOpName'),
                'mission_name': mission.get('MissionName'),
                'mission_family': mission.get('MissionFamily'),
                'generated_mission_fields': sorted(generated),
                'note': 'This is metadata, not a verified list of enemies visible to the player.',
            }
        )
    return missions


def normalize(snapshot):
    if snapshot.get('header', {}).get('gameVersion') not in ('XCOM2_WOTC', 'XCOM2_WOTC_TLP'):
        raise ValueError('This project normalizer was verified for WotC and WotC/TLP snapshots.')
    objects = {row['id']: row for row in snapshot['objects']}
    headquarters = next(row for row in objects.values() if row['type'] == 'XComGameState_HeadquartersXCom')
    hq = headquarters['fields']
    projection = Projection(objects)
    soldiers, staff = projection.crew(hq)
    inventory = projection.inventory(hq)
    squad_slots = projection.squad(hq)
    unparsed, unsupported = parser_diagnostics(snapshot)
    missions = mission_metadata(objects)
    notes = [
        'This file is a projection of the latest serialized state. Full available fields and raw binary blocks are in campaign_snapshot.json.',
        'Learned abilities use progression choices and unlocked AWC entries. Equipment and bond granted abilities have not been expanded.',
        'Missing known default fields are explicitly marked. Missing other fields are not assumed to be false.',
        'Deployment eligibility and free equipment slots have not been calculated. Fatigue is not automatically a deployment ban.',
        'Warehouse entries do not by themselves describe which item types are infinite or producible.',
        'Training options describe the serialized ability tree only; neither an omitted selection nor a tree entry proves that an ability can be purchased now.',
        'Research completion uses a positive serialized TimesResearched on the tech object. An absent confirmation is unknown, not an assertion that the technology is unresearched.',
        'Mission enemy intelligence and mission modifiers require separate verification.',
        'Some header dates may be parsed ambiguously for localized saves. Original header text and history timestamps are preserved in the snapshot.',
    ]
    if not any(slot['soldier_object_id'] for slot in squad_slots):
        notes.append('The saved Squad list is empty. No selected squad can be inferred from this save.')

    return {
        'schema_version': '1.0',
        'source': snapshot['source'],
        'parser': snapshot['parser'],
        'game_version': snapshot['header']['gameVersion'],
        'save_name': snapshot['header'].get('name'),
        'save_language': snapshot['header'].get('language'),
        'tactical_save': snapshot['header']['tacticalSave'],
        'active_dlc_and_mods': snapshot['header']['installedDlcAndMods'],
        'headquarters_object_id': headquarters['id'],
        'selected_mission_object_id': ref_id(hq.get('MissionRef', {})),
        'squad_slots': squad_slots,
        'soldiers': sorted(soldiers, key=lambda row: row['object_id']),
        'other_staff': staff,
        'warehouse_items': inventory,
        'research_records': research_records(objects),
        'mission_metadata': missions,
        'validation': {
            'parser_problem_count': len(snapshot['problems']),
            'parser_problems': snapshot['problems'],
            'reference_and_choice_issues': projection.issues,
            'unparsed_binary_field_count': len(unparsed),
            'unparsed_binary_fields': unparsed,
            'unsupported_value_count': len(unsupported),
            'unsupported_values': unsupported,
            'applied_defaults': projection.defaults,
        },
        'notes': notes,
        'summary': {
            'soldier_count': len(soldiers),
            'staff_count': len(staff),
            'warehouse_entry_count': len(inventory),
            'equipped_item_count': sum(len(row['equipment']) for row in soldiers),
            'selected_squad_count': sum(slot['soldier_object_id'] is not None for slot in squad_slots),
            'class_counts': dict(collections.Counter(row['class_name'] for row in soldiers)),
            'learned_ability_record_count': sum(len(row['learned_abilities']) for row in soldiers),
        },
    }


def main():
    parser = argparse.ArgumentParser(
        description='Build the project JSON from an ExportSnapshot.java snapshot.'
    )
    parser.add_argument('snapshot', type=Path, help='Path to campaign_snapshot.json')
    parser.add_argument(
        '--output', type=Path, help='Output path. Defaults to campaign_project.json beside the snapshot.'
    )
    args = parser.parse_args()
    target = args.output or args.snapshot.with_name('campaign_project.json')
    if args.snapshot.resolve() == target.resolve():
        parser.error('The output path must differ from the input snapshot.')
    snapshot = json.loads(args.snapshot.read_text(encoding='utf-8'))
    try:
        project = normalize(snapshot)
    except ValueError as exc:
        parser.error(str(exc))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(project, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    print(json.dumps(project['summary'], ensure_ascii=False))
    checks = project['validation']
    print(
        'reference_and_choice_issues',
        len(checks['reference_and_choice_issues']),
        'unparsed_fields',
        checks['unparsed_binary_field_count'],
        'unsupported_values',
        checks['unsupported_value_count'],
    )
    for path in (args.snapshot, target):
        print(path.name, path.stat().st_size, 'bytes', 'valid JSON')


if __name__ == '__main__':
    main()
