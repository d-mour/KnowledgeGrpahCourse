"""Восстановление событий по протоколу и проверенным правилам игры.

Входные записи уже очищены от согласованных ошибок. Положительное наблюдение
из следующей фазы проверяет предполагаемое выбытие. Неподтверждённый факт
остаётся неизвестным и попадает в счётчики, а исходные голоса сохраняются.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone

from rdf_probe import P, RECONSTRUCTED_END_DAYS, REVIEWED_STOPS, actual_night_records, actual_votes

NIGHT_STAGES = {"shooting", "comCheck", "donCheck", "checks", "comKill", "toNight"}
POST_VOTE_STAGES = {"voted", "liftResult"}
PRE_VOTE_STAGES = {"speech", "shooted", "guess", "toDay", "toVoting", "briefing", "dealing"}


def phase_index(kind, number):
    """Подготовка (0), день 1, ночь 1, день 2, ночь 2 …"""
    return 2 * number - (kind == "day")


def stage_phase(stage):
    if stage["day"] == 0:
        return "setup", 0
    return ("night" if stage["type"] in NIGHT_STAGES else "day", stage["day"])


def confirmed_foul_cause(player, stage):
    """Уточнить удаление, если пороговый фол записан в той же стадии."""
    keys = ("type", "day", "player", "voting")
    for field_name, threshold, kind in (
        ("fouls", 4, P.RemovedFourFouls), ("techs", 2, P.RemovedTwoTechFouls)
    ):
        records = player[field_name]
        if isinstance(records, list) and len(records) == threshold:
            last = records[-1]["stage"]
            if all(last.get(key) == stage.get(key) for key in keys):
                return kind
    return P.Removed


@dataclass(frozen=True)
class ExitEvent:
    seat: int
    kind: object
    phase: tuple[str, int]
    evidence: str


@dataclass
class Timeline:
    phases: list = field(default_factory=list)
    alive_at_start: dict = field(default_factory=dict)
    alive_in_round: dict = field(default_factory=dict)
    first_speaker: dict = field(default_factory=dict)
    critical: dict = field(default_factory=dict)
    exits: dict = field(default_factory=dict)
    lift_targets: dict = field(default_factory=dict)
    round_candidates: dict = field(default_factory=dict)
    end_phase: tuple[str, int] | None = None
    end_reason: object | None = None
    issues: set = field(default_factory=set)
    discarded_shots: set = field(default_factory=set)
    vote_conflicts: list = field(default_factory=list)


def reconstruct(game, votes, shots, checks):
    """Собрать фазовый порядок, подтверждённые выбывания и контекст туров."""
    result = Timeline()
    gid = game["id"]
    reviewed = REVIEWED_STOPS.get(gid)
    reconstructed_day = RECONSTRUCTED_END_DAYS.get(gid)
    players = {p["position"]: p for p in game["players"]}
    black_seats = {seat for seat, player in players.items() if player["role"] < 2}
    recorded_winner = P.Black if game["result"] == 1 else P.Red
    stage = game.get("stage") or {}
    stop = game.get("stop")
    zero_voting = game.get("zeroVoting", game.get("config", {}).get("zeroVoting"))

    # Разложим нормализованные события по фазам и турам. Это позволяет
    # воспроизвести состав живых и проверить, полный ли тур записан.
    rounds = defaultdict(lambda: defaultdict(dict))
    nominations = defaultdict(set)
    lifts = defaultdict(dict)
    night_shots = defaultdict(list)
    activity = defaultdict(set)
    ballots_by_seat = defaultdict(list)
    removals = defaultdict(list)
    for vote in votes:
        day, number = vote["day"], vote.get("num")
        activity["day", day].add(vote["voter"])
        if number != 0:
            ballots_by_seat[vote["voter"]].append(vote)
        if number is None:
            lifts[day][vote["voter"]] = vote["candidate"]
        elif number == 0:
            nominations[day].add(vote["candidate"])
        else:
            rounds[day][number][vote["voter"]] = vote["candidate"]
    for index, shot in shots:
        night_shots[shot["night"]].append((index, shot))

    for seat, player in players.items():
        removal = player.get("disqual")
        if removal:
            phase = stage_phase(removal)
            if not reviewed or phase_index(*phase) <= phase_index(*reviewed.end_phase):
                removals[phase].append((seat, removal))

    # Наблюдавшиеся фазы берём из действий и отметок протокола, затем строим
    # между ними последовательность день/ночь. Сомнительный дальний счётчик
    # не превращаем в десятки выдуманных пустых фаз.
    observed = (set(activity) | set(removals) | {("night", night) for night in night_shots}
                | {("night", check["night"]) for _, check in checks})
    # gameOver.day can be the morning following the last shot. Preserve the
    # observed phase chain and assign endsIn separately from that counter.
    if stage.get("day"):
        observed.add(("day", stage["day"]))
    if stop and stop.get("day"):
        observed.add(stage_phase(stop))
    if reviewed:
        observed = {p for p in observed if phase_index(*p) <= phase_index(*reviewed.end_phase)}
        observed.add(reviewed.end_phase)
    if reconstructed_day:
        observed.add(("day", reconstructed_day))

    max_phase = max(map(lambda p: phase_index(*p), observed), default=1)
    if max_phase > 24:
        # Do not make up dozens of intermediate days for a suspect counter.
        result.issues.add("phase_number_gap")
        result.phases = sorted(observed, key=lambda p: phase_index(*p))
    else:
        result.phases = [
            ("day" if index % 2 else "night", (index + 1) // 2)
            for index in range(1, max_phase + 1)
        ]
        if ("setup", 0) in observed:
            result.phases.insert(0, ("setup", 0))

    future_activity = {}
    future_shooters = {}
    later_seats = set()
    later_shooters = set()
    for phase in reversed(result.phases):
        future_activity[phase] = set(later_seats)
        future_shooters[phase] = set(later_shooters)
        later_seats.update(activity[phase])
        if phase[0] == "night":
            later_shooters.update(shot["shooter"] for _, shot in night_shots[phase[1]])
    alive = set(players)
    reliable = True
    previous_speaker = None
    last_supported_end = None

    def record_vote_conflict(seat, kind, phase, ballot):
        conflict = dict(seat=seat, exit_type=str(kind).rsplit("/", 1)[-1],
                        exit_phase=list(phase), vote_day=ballot["day"],
                        vote_round=ballot.get("num"), candidate=ballot["candidate"])
        if conflict not in result.vote_conflicts:
            result.vote_conflicts.append(conflict)

    def check_later_ballots(seat, kind, phase):
        for ballot in ballots_by_seat[seat]:
            if phase_index("day", ballot["day"]) > phase_index(*phase):
                record_vote_conflict(seat, kind, phase, ballot)
                break

    # Не фиксируем выбытие, если после него тот же игрок снова действует:
    # это делает дальнейшее восстановление ненадёжным и выводится в аудит.
    def add_exit(seat, kind, phase, evidence, *, reviewed_exit=False):
        nonlocal reliable
        if seat in result.exits or seat not in alive:
            return
        if reviewed and seat == reviewed.exit_seat and not reviewed_exit:
            return
        if not reviewed_exit and seat in future_activity[phase]:
            result.issues.add("exit_conflicts_with_later_activity")
            check_later_ballots(seat, kind, phase)
            reliable = False
            return
        result.exits[seat] = ExitEvent(seat, kind, phase, evidence)
        alive.remove(seat)

    def apply_removals(items, phase):
        for seat, removal in items:
            # A reviewed ending may preserve a previous kill as the one exit.
            if reviewed and seat == reviewed.exit_seat:
                continue
            add_exit(seat, confirmed_foul_cause(players[seat], removal), phase, "disqual")

    def infer_end(phase):
        nonlocal last_supported_end
        if not reliable or future_activity[phase] or (future_shooters[phase] & alive):
            return
        black = len(alive & black_seats)
        red = len(alive - black_seats)
        if black == 0 and recorded_winner == P.Red:
            last_supported_end = last_supported_end or (phase, P.AllBlackOut)
        elif black and black >= red and recorded_winner == P.Black:
            last_supported_end = last_supported_end or (phase, P.BlackParity)
        else:
            # An opponent win immediately following an explicit stop after removal.
            for seat, removal in removals[phase]:
                removed = result.exits.get(seat)
                opponent = P.Red if seat in black_seats else P.Black
                if (removed and removed.phase == phase and removal.get("stop") is True
                        and recorded_winner == opponent):
                    result.exits[seat] = ExitEvent(seat, P.RemovedPPK, phase, "disqual + result")
                    last_supported_end = last_supported_end or (phase, P.PPKLoss)
                    break

    # Проигрываем фазы по порядку: сначала удаления/ночные выстрелы, затем
    # завершённые голосования и подъём. Результат подтверждает исход лишь тогда,
    # когда хронология и оставшийся состав ему не противоречат.
    for kind, number in result.phases:
        phase = kind, number
        alive_before_phase = set(alive)
        phase_removals = removals[phase]
        manual_phase = reviewed.exit_phase if reviewed else None

        if reliable:
            result.alive_at_start[phase] = len(alive)
            if kind == "day":
                black = len(alive & black_seats)
                result.critical[number] = black > 0 and len(alive) == 2 * black + 1
                has_speeches = bool(nominations[number] or rounds[number] or phase_removals)
                if alive and (has_speeches or number == 1):
                    previous_speaker = next(
                        seat for offset in range(10)
                        if (seat := ((previous_speaker or 0) + offset) % 10 + 1) in alive
                    )
                    result.first_speaker[number] = previous_speaker

        if kind == "setup":
            apply_removals(phase_removals, phase)
        elif kind == "night":
            apply_removals(phase_removals, phase)
            shooters = defaultdict(set)
            for index, shot in night_shots[number]:
                shooter = shot["shooter"]
                if shooter not in alive_before_phase:
                    # Запись о выстреле после выбытия не отменяет само выбытие.
                    result.discarded_shots.add(index)
                elif shooter in alive:
                    shooters[shooter].add(shot["victim"])
            if manual_phase == phase:
                add_exit(reviewed.exit_seat, reviewed.exit_type, phase, "reviewed", reviewed_exit=True)
            elif reliable and shooters and set(shooters) == alive & black_seats:
                targets = set().union(*shooters.values())
                if len(targets) == 1 and targets <= alive:
                    add_exit(next(iter(targets)), P.Killed, phase, "unanimous shots by living black seats")
        else:
            pre_vote = [item for item in phase_removals if item[1]["type"] in PRE_VOTE_STAGES]
            deferred = [item for item in phase_removals if item not in pre_vote]
            apply_removals(pre_vote, phase)
            previous_leaders = set()
            complete = False
            last_number = max(rounds[number], default=0)
            for round_number, ballots in sorted(rounds[number].items()):
                # A removal during voting is applied before testing completeness
                # only if that seat is absent from this recorded round.
                before_round = [
                    item for item in deferred
                    if item[1]["type"] not in POST_VOTE_STAGES
                    and item[1].get("voting", round_number) <= round_number
                    and item[0] not in ballots
                ]
                apply_removals(before_round, phase)
                deferred = [item for item in deferred if item not in before_round]
                targets = set(ballots.values())
                candidates = (nominations[number] if round_number == 1 else previous_leaders) | targets
                result.round_candidates[number, round_number] = candidates
                complete = reliable and set(ballots) == alive and targets <= alive
                for voter in set(ballots) - alive:
                    event = result.exits[voter]
                    record_vote_conflict(voter, event.kind, event.phase,
                                         dict(day=number, num=round_number, candidate=ballots[voter]))
                if complete:
                    result.alive_in_round[number, round_number] = len(alive)
                else:
                    result.issues.add("voters_do_not_match_reconstructed_alive")
                    # Subsequent phases cannot assume missing participants are alive.
                    reliable = False
                counts = Counter(ballots.values())
                previous_leaders = {seat for seat, count in counts.items() if count == max(counts.values())}

            if number in lifts and len(previous_leaders) > 1:
                # The final recorded tie gives the lift participants. An answer
                # not recorded in the source remains unknown.
                result.lift_targets[number] = previous_leaders
            # В liftOnly обычный тур первого дня записан, но сам по себе не
            # подтверждает уход. Следующий день часто содержит того же лидера.
            ordinary_exit_allowed = number != 1 or zero_voting != "liftOnly"
            ended_after_vote = (manual_phase == phase and reviewed.last_completed_round is not None
                                and reviewed.exit_type in (P.Removed, P.RemovedPPK))
            if ((manual_phase != phase or ended_after_vote) and ordinary_exit_allowed and last_number and complete
                    and len(previous_leaders) == 1 and number not in lifts):
                leader = next(iter(previous_leaders))
                if all(leader != seat for seat, _ in deferred):
                    add_exit(leader, P.VotedOut, phase, "unique leader of complete final round")
            elif manual_phase != phase and complete and number in result.lift_targets:
                yes = {seat for seat, answer in lifts[number].items() if answer == 1}
                if yes <= alive and len(yes) * 2 > len(alive):
                    # Group exit is atomic. Do not leave a partial lift in the graph.
                    targets = result.lift_targets[number]
                    if targets & future_activity[phase]:
                        result.issues.add("lift_conflicts_with_later_activity")
                        for seat in sorted(targets & future_activity[phase]):
                            check_later_ballots(seat, P.LiftedOut, phase)
                        reliable = False
                    else:
                        for seat in sorted(targets):
                            add_exit(seat, P.LiftedOut, phase, "majority lift after complete tied round")
            if manual_phase == phase:
                add_exit(reviewed.exit_seat, reviewed.exit_type, phase, "reviewed", reviewed_exit=True)
            apply_removals(deferred, phase)

        if alive != alive_before_phase:
            infer_end(phase)

    if reviewed:
        result.end_phase = reviewed.end_phase
        result.end_reason = reviewed.end_reason
        if result.end_reason is None and last_supported_end and last_supported_end[0] == result.end_phase:
            result.end_reason = last_supported_end[1]
    elif reconstructed_day:
        result.end_phase = "day", reconstructed_day
        if last_supported_end and last_supported_end[0] == result.end_phase:
            result.end_reason = last_supported_end[1]
    elif last_supported_end:
        result.end_phase, result.end_reason = last_supported_end
    elif stop and stop.get("day"):
        result.end_phase = stage_phase(stop)
    else:
        result.issues.add("unknown_end_phase")

    # quitTime служит контрольным сигналом. Расхождение не переписывает выбывания.
    exit_times = []
    for event in result.exits.values():
        timestamp = players[event.seat].get("quitTime")
        if timestamp:
            try:
                time = datetime.fromisoformat(timestamp)
            except ValueError:
                result.issues.add("invalid_quit_time")
                continue
            if time.tzinfo is None:
                time = time.replace(tzinfo=timezone.utc)
            exit_times.append((phase_index(*event.phase), time))
    if any(a_phase < b_phase and a_time > b_time
           for a_phase, a_time in exit_times for b_phase, b_time in exit_times):
        result.issues.add("quit_time_order_differs")
    return result


def preserved_vote_outcomes(original, corrected, cancelled_days, timeline):
    """Сверить лидеров туров и результат подъёма после удаления отдельных рук."""
    def tally(votes):
        rounds, lifts = defaultdict(Counter), Counter()
        for vote in votes:
            day, number, candidate = vote["day"], vote.get("num"), vote["candidate"]
            if day in cancelled_days:
                continue
            if number is None and candidate == 1:
                lifts[day] += 1
            elif number is not None and number > 0:
                rounds[day, number][candidate] += 1
        leaders = {key: {seat for seat, count in counts.items() if count == max(counts.values())}
                   for key, counts in rounds.items()}
        return leaders, lifts

    old_leaders, old_lifts = tally(original)
    new_leaders, new_lifts = tally(corrected)
    if old_leaders != new_leaders:
        return False
    for day in old_lifts.keys() | new_lifts.keys():
        if old_lifts[day] == new_lifts[day]:
            continue
        last_round = max((number for vote_day, number in new_leaders if vote_day == day), default=0)
        alive = timeline.alive_in_round.get((day, last_round))
        if alive is None or (2 * old_lifts[day] > alive) != (2 * new_lifts[day] > alive):
            return False
    return True


def replay_protocol(game):
    """Убрать лишние голоса, если повторный прогон подтверждает выбытия и исход."""
    votes = actual_votes(game)
    shots = list(actual_night_records(game, "shots"))
    checks = list(actual_night_records(game, "checks"))
    original = reconstruct(game, votes, shots, checks)
    if not original.vote_conflicts:
        return votes, original, []

    removals = {player["position"]: player.get("disqual") for player in game["players"]}
    dropped = []
    expected_exits = {}
    all_cancelled_days = set()
    remaining, timeline = votes, original
    while timeline.vote_conflicts:
        after_exit = {}
        cancelled_days = set()
        followup_days = {vote["day"] for vote in remaining if vote.get("num") not in (0, 1)}
        for conflict in timeline.vote_conflicts:
            seat = conflict["seat"]
            kind = conflict["exit_type"]
            phase = tuple(conflict["exit_phase"])
            if kind in ("Killed", "LiftedOut"):
                # Полный согласованный отстрел или подъём с большинством дают
                # более сильное основание для выбытия, чем отдельная рука позже.
                after_exit[seat] = phase_index(*phase)
                expected_exits[seat] = (P[kind], phase)
            elif kind.startswith("Removed"):
                removal = removals[seat]
                if removal and removal["type"] == "speech" and phase == ("day", removal["day"]):
                    cancelled_days.add(removal["day"])
                    expected_exits[seat] = (P.Removed, phase)
            elif kind == "VotedOut" and phase[1] not in followup_days:
                # Если кого-то удалили внутри первого тура, его записанные
                # руки не подтверждают уход лидера. Проверяем отмену тура.
                for removed_seat, removal in removals.items():
                    if (removal and phase == ("day", removal["day"])
                            and removal["type"] == "voting" and removal.get("voting") == 1):
                        cancelled_days.add(removal["day"])
                        expected_exits[removed_seat] = (P.Removed, phase)

        all_cancelled_days.update(cancelled_days)
        supported_candidates = {(v["day"], v["candidate"]) for v in remaining if v.get("num", 0) > 0}
        kept = []
        for vote in remaining:
            is_ballot = vote.get("num") != 0
            exit_index = after_exit.get(vote["voter"])
            after_confirmed_exit = exit_index is not None and phase_index("day", vote["day"]) > exit_index
            unused_nomination = not is_ballot and (vote["day"], vote["candidate"]) not in supported_candidates
            if (is_ballot and vote["day"] in cancelled_days
                    or after_confirmed_exit and (is_ballot or unused_nomination)):
                dropped.append(vote)
            else:
                kept.append(vote)
        if len(kept) == len(remaining):
            return votes, original, []
        remaining = kept
        timeline = reconstruct(game, remaining, shots, checks)

    blocking_issues = {"voters_do_not_match_reconstructed_alive", "exit_conflicts_with_later_activity",
                       "lift_conflicts_with_later_activity", "phase_number_gap"}
    if (not timeline.end_phase or not timeline.end_reason or timeline.issues & blocking_issues
            or not preserved_vote_outcomes(votes, remaining, all_cancelled_days, timeline)):
        return votes, original, []
    removal_types = {P.Removed, P.RemovedFourFouls, P.RemovedTwoTechFouls, P.RemovedPPK}
    for seat, (kind, phase) in expected_exits.items():
        event = timeline.exits.get(seat)
        valid_types = removal_types if kind == P.Removed else {kind}
        if not event or event.kind not in valid_types or event.phase != phase:
            return votes, original, []
    return remaining, timeline, dropped
