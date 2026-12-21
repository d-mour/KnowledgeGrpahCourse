"""Поля протокола и подтверждённые выводы поверх предметной онтологии."""

from collections import Counter
from decimal import Decimal

from rdflib import Literal, Namespace, RDF, RDFS, XSD

from protocol_timeline import phase_index, replay_protocol, stage_phase
from rdf_probe import D, P, REVIEWED_STOPS, convert

S = Namespace("https://example.org/polemica/source/")

# Поля JSON с простым значением. Настройки храним как поля партии.
GAME_FIELDS = {
    "started": S.startedAt, "name": S.gameName, "version": S.protocolVersion,
    "scoringType": S.scoringType, "scoringVersion": S.scoringVersion,
    "num": S.gameNumber, "table": S.tableNumber, "phase": S.competitionPhase,
    "factor": S.scoreFactor, "winScores": S.winScores, "isLive": S.isLive,
    "zeroVoting": S.zeroVoting, "master": S.masterId,
}
CONFIG_FIELDS = {
    "dealingType": S.dealingType, "firstDayVoting": S.firstDayVoting,
    "lift3From9": S.lift3From9, "openVoting": S.openVoting,
    "refereeKnowRoles": S.refereeKnowsRoles, "speechTime": S.speechTime,
    "isLive": S.configIsLive, "scoringType": S.configScoringType,
    "scoringVersion": S.configScoringVersion, "zeroVoting": S.configZeroVoting,
}
SEAT_FIELDS = {
    "username": S.seatNick, "avatar": S.seatAvatar, "quitTime": S.quitAt,
    "award": S.award, "triple": S.reportedTriple,
}
REFEREE_FIELDS = {
    "id": S.refereeId, "username": S.refereeNick, "avatar": S.refereeAvatar,
    "region": S.refereeRegion, "city": S.refereeCity,
}
TIMER_FIELDS = {"duration": S.timerDuration, "max": S.timerMax, "started": S.timerStartedAt}
BONUS_FIELDS = {"scores": S.bonusScore, "text": S.bonusText, "basic": S.basicBonus}
PENALTY_FIELDS = {"alive": S.reportedAlive, "type": S.penaltyCode, "started": S.recordedAt}
DATE_PROPERTIES = {S.startedAt, S.quitAt, S.recordedAt, S.timerStartedAt, S.timingAt}
DECIMAL_PROPERTIES = {S.scoreFactor, S.winScores, S.award, S.bonusScore}


def literal_fields(graph, node, values, fields):
    """Перенести известные простые поля JSON как типизированные литералы."""
    for key, prop in fields.items():
        value = values.get(key)
        if value is None:
            continue
        if prop in DATE_PROPERTIES:
            term = Literal(value, datatype=XSD.dateTime)
        elif prop in DECIMAL_PROPERTIES:
            term = Literal(Decimal(str(value)))
        else:
            term = Literal(value)
        graph.add((node, prop, term))


def add_game_facts(graph, record, version, archive_path, stats, profiles, timeline_issues,
                   vote_conflicts, vote_repairs):
    """Преобразовать одну игру. Профили известных игроков собираются между играми."""
    gid = record["id"]
    game = D[f"game/{gid}"]
    stop = REVIEWED_STOPS.get(gid)
    # Сначала повторяем ход по правилам и согласованным поправкам. Затем базовый
    # конвертер добавляет события, а ниже функция связывает их с фазами и
    # атрибутами из онтологии импорта.
    votes, timeline, dropped = replay_protocol(record)
    convert(graph, record, stats, votes=votes, discarded_shots=timeline.discarded_shots)
    if dropped:
        vote_repairs[gid] = dropped
    stats["discarded_shots_after_exit"] += len(timeline.discarded_shots)
    if timeline.vote_conflicts:
        vote_conflicts[gid] = timeline.vote_conflicts
    for issue in timeline.issues:
        timeline_issues[issue].append(gid)

    def resource(suffix):
        return D[f"game/{gid}/{suffix}"]

    def seat(position):
        return resource(f"seat/{position}")

    def phase(kind, number):
        return resource(f"{kind}/{number}")

    def add(node, prop, value):
        graph.add((node, prop, value))

    def fact(node, prop, value):
        add(node, prop, Literal(value))

    def typed(node, kind):
        add(node, RDF.type, kind)

    def add_stage(node, stage):
        """Контекст состояния интерфейса, без присвоения точного времени фазе."""
        fact(node, S.stageCode, str(stage["type"]))
        fact(node, S.stageDay, stage["day"])
        if "voting" in stage:
            fact(node, S.stageRound, stage["voting"])
        if "player" in stage:
            add(node, S.stageSeat, seat(stage["player"]))

    def within_reviewed_stop(stage):
        if not stop:
            return True
        kind, day = stage_phase(stage)
        if day != stop.day:
            return day < stop.day
        if kind == "night":
            return stop.during_night
        # События в начале дня допустимы и при остановке на завещании.
        if stage["type"] in {"shooted", "guess", "toDay"}:
            return True
        if stop.exit_type == P.Killed:
            return False
        round_number = stage.get("voting")
        return round_number is None or (
            stop.last_completed_round is not None and round_number <= stop.last_completed_round
        )

    fact(game, S.gameId, gid)
    fact(game, S.archiveVersion, version)
    fact(game, S.archivePath, archive_path)
    literal_fields(graph, game, record, GAME_FIELDS)
    literal_fields(graph, game, record.get("config", {}), CONFIG_FIELDS)
    literal_fields(graph, game, record.get("referee", {}), REFEREE_FIELDS)
    literal_fields(graph, game, record.get("timer", {}), TIMER_FIELDS)
    for tag in record.get("tags", []):
        fact(game, S.tag, tag)
    for source_key, prop in (("stage", S.reportedStage), ("stop", S.reportedStop)):
        if source_key in record:
            node = resource(f"reported/{source_key}")
            typed(node, S.StageRecord)
            add(game, prop, node)
            add_stage(node, record[source_key])
    if "timing" in record:
        fact(game, S.timingCount, len(record["timing"]))
    for index, value in enumerate(record.get("timing", [])):
        if value is not None:
            node = resource(f"timing/{index}")
            typed(node, S.TimingMark)
            add(game, S.timingMark, node)
            fact(node, S.sourceIndex, index)
            literal_fields(graph, node, {"time": value}, {"time": S.timingAt})

    players = {p["position"]: p for p in record["players"]}
    reported_caller = record.get("comKiller")
    if reported_caller in players:
        add(game, S.reportedShotCaller, seat(reported_caller))
    black_seats = {pos for pos, player in players.items() if player["role"] < 2}
    don = next((pos for pos, player in players.items() if player["role"] == 0), None)
    caller = reported_caller if reported_caller in black_seats else don
    if caller is not None:
        add(game, P.shotCaller, seat(caller))

    # Хронология задаёт узлы фаз и связи before/after/next; исходный stage
    # сохраняется отдельно как наблюдение интерфейса, а не как точное время.
    phase_nodes = {}
    previous = None
    for kind, number in timeline.phases:
        key = kind, number
        node = phase(*key)
        phase_nodes[key] = node
        typed(node, {"day": P.Day, "night": P.Night, "setup": S.SetupPhase}[kind])
        add(game, P.hasPhase, node)
        fact(node, P.number, number)
        fact(node, P.globalNumber, phase_index(*key))
        if key in timeline.alive_at_start:
            fact(node, P.aliveAtStart, timeline.alive_at_start[key])
        if kind == "day" and number in timeline.critical:
            fact(node, P.critical, timeline.critical[number])
        if kind == "day" and number in timeline.first_speaker:
            add(node, P.firstSpeaker, seat(timeline.first_speaker[number]))
        if previous is not None:
            prev_key, prev_node = previous
            add(prev_node, P.before, node)
            add(node, P.after, prev_node)
            if phase_index(*key) == phase_index(*prev_key) + 1:
                add(prev_node, P.next, node)
                add(node, P.prev, prev_node)
        previous = key, node

    # Ссылки из исходных полей привязываем к фазам известной хронологии.
    def attach_context(node, stage, phase_property):
        add_stage(node, stage)
        key = stage_phase(stage)
        if key in phase_nodes:
            add(node, phase_property, phase_nodes[key])

    if timeline.end_phase and not graph.value(game, P.endsIn):
        add(game, P.endsIn, phase(*timeline.end_phase))
    if timeline.end_reason and not graph.value(game, P.endReason):
        add(game, P.endReason, timeline.end_reason)

    exit_nodes = {}
    for pos, event in timeline.exits.items():
        node = graph.value(seat(pos), P.exit)
        if node is None:
            node = resource(f"exit/{pos}")
            typed(node, event.kind)
            add(node, P.exitOf, seat(pos))
            add(seat(pos), P.exit, node)
            add(node, P.inPhase, phase(*event.phase))
        add(seat(pos), P.exitIn, phase(*event.phase))
        fact(node, S.evidence, event.evidence)
        exit_nodes[pos] = node
        if event.kind == P.RemovedPPK:
            penalty = resource(f"ppk/{pos}")
            typed(penalty, P.PPK)
            add(penalty, P.by, seat(pos))
            add(penalty, P.inPhase, phase(*event.phase))

    # Сохраняем порядок выставлений и состав кандидатур, включая ноль голосов.
    nominations = {}
    nomination_order = Counter()
    for index, vote in enumerate(votes):
        if vote.get("num") == 0:
            day, candidate = vote["day"], vote["candidate"]
            nomination_order[day] += 1
            node = resource(f"nomination/{index}")
            fact(node, P.order, nomination_order[day])
            nominations[day, candidate] = node

    for (day, number), candidates in timeline.round_candidates.items():
        voting = resource(f"day/{day}/voting/{number}")
        if (day, number) in timeline.alive_in_round:
            fact(voting, S.aliveInRound, timeline.alive_in_round[day, number])
        for candidate in candidates:
            node = resource(f"day/{day}/voting/{number}/candidate/{candidate}")
            typed(node, P.Candidacy)
            add(node, P.inVoting, voting)
            add(voting, P.hasCandidacy, node)
            add(node, S.candidateSeat, seat(candidate))
            if (day, candidate) in nominations:
                add(node, P.fromNomination, nominations[day, candidate])
    for day, targets in timeline.lift_targets.items():
        for target in targets:
            add(resource(f"day/{day}/lift"), P.concerns, seat(target))

    def add_penalty_vote(node, proposal):
        typed(node, S.PenaltyVote)
        literal_fields(graph, node, proposal, PENALTY_FIELDS)
        add(node, S.penaltyTarget, seat(proposal["player"]))
        add(node, S.penaltyInitiator, seat(proposal["initiator"]))
        attach_context(node, proposal["stage"], S.recordPhase)
        for pos, answer in proposal["votes"].items():
            add(node, S.penaltyYes if answer else S.penaltyNo, seat(int(pos)))

    if "penalty" in record and within_reviewed_stop(record["penalty"]["stage"]):
        node = resource("pending-penalty")
        add(game, S.pendingPenalty, node)
        add_penalty_vote(node, record["penalty"])

    for pos, player in players.items():
        player_seat = seat(pos)
        literal_fields(graph, player_seat, player, SEAT_FIELDS)
        identity = player.get("player")
        profile = identity if isinstance(identity, dict) else {}
        account_id = profile.get("id") if isinstance(identity, dict) else identity
        literal_fields(graph, player_seat, profile, {
            "username": S.profileNick, "avatar": S.profileAvatar
        })
        if type(account_id) is int:
            person = graph.value(player_seat, P.player)
            if person is None:
                raise ValueError(f"game {gid}: known account {account_id} has no Player link")
            # Один Player на аккаунт. Предпочитаем наиболее поздний ник профиля.
            nick = profile.get("username") or player["username"]
            rank = (bool(profile.get("username")), record["started"], gid, nick)
            if account_id not in profiles or rank > profiles[account_id]:
                profiles[account_id] = rank
            graph.remove((person, RDF.type, P.Player))  # Записываем один раз в конце выгрузки.

        guess = player.get("guess")
        if guess is not None:
            node = resource(f"testament/{pos}")
            add(node, P.author, player_seat)
            if "vice" in guess:
                typed(node, P.WheelTestament)
                add(node, P.wheel, seat(guess["vice"]))
            elif guess.get("mafs") or guess.get("civs"):
                typed(node, P.ColorTestament)
                for target in guess.get("mafs", []):
                    add(node, P.namesBlack, seat(target))
                for target in guess.get("civs", []):
                    add(node, P.namesRed, seat(target))
            else:
                typed(node, P.Testament)
            if "completed" in guess:
                fact(node, S.completed, guess["completed"])
            if pos in exit_nodes:
                add(node, S.testamentOfExit, exit_nodes[pos])

        for field_name, kind, count_prop in (
            ("fouls", P.Foul, S.foulCount), ("techs", P.TechFoul, S.techFoulCount),
        ):
            records = player[field_name]
            if isinstance(records, int):
                fact(player_seat, count_prop, records)
                continue
            kept = [(i, event) for i, event in enumerate(records) if within_reviewed_stop(event["stage"])]
            fact(player_seat, count_prop, len(kept))
            for index, event in kept:
                node = resource(f"seat/{pos}/{field_name}/{index}")
                typed(node, kind)
                add(node, P.by, player_seat)
                literal_fields(graph, node, event, {"time": S.recordedAt})
                stage = event["stage"]
                attach_context(node, stage, P.inPhase)
                if stage["type"] in {"speech", "reSpeech", "shooted", "voted"} and "player" in stage:
                    add(node, P.duringSpeechOf, seat(stage["player"]))
                if stage["type"] in {"voting", "voted", "reSpeech"} and "voting" in stage:
                    turn = resource(f"day/{stage['day']}/voting/{stage['voting']}")
                    if (turn, RDF.type, P.Voting) in graph:
                        add(node, P.duringVoting, turn)

        removal = player.get("disqual")
        is_stop_record = stop and pos == stop.exit_seat and removal and removal["day"] == stop.day
        if removal and (is_stop_record or within_reviewed_stop(removal)):
            node = resource(f"seat/{pos}/disqualification")
            typed(node, S.DisqualificationRecord)
            add(node, S.disqualifiedSeat, player_seat)
            attach_context(node, removal, S.recordPhase)
            if "stop" in removal:
                fact(node, S.stopsGame, removal["stop"])
        for index, stage in enumerate(player.get("pauses", [])):
            if within_reviewed_stop(stage):
                node = resource(f"seat/{pos}/pause/{index}")
                typed(node, S.Pause)
                add(node, S.pauseBy, player_seat)
                attach_context(node, stage, S.recordPhase)
        for index, proposal in enumerate(player.get("penalties", [])):
            if within_reviewed_stop(proposal["stage"]):
                node = resource(f"seat/{pos}/penalty-vote/{index}")
                add(player_seat, S.penaltyVote, node)
                add_penalty_vote(node, proposal)

    for index, bonus in enumerate(record.get("bonuses", [])):
        node = resource(f"bonus/{index}")
        typed(node, S.Bonus)
        add(game, S.bonus, node)
        add(node, S.bonusSeat, seat(bonus["position"]))
        literal_fields(graph, node, bonus, BONUS_FIELDS)

    stats["exits"] += len(exit_nodes)
    stats["games_with_end_phase"] += graph.value(game, P.endsIn) is not None
    stats["games_with_end_reason"] += graph.value(game, P.endReason) is not None


def add_player_profiles(graph, profiles):
    """Добавить общие профили аккаунтов, собранные при обходе всех игр."""
    for account_id, (_, _, _, nick) in profiles.items():
        person = D[f"player/{account_id}"]
        graph.add((person, RDF.type, P.Player))
        graph.add((person, S.accountId, Literal(account_id)))
        graph.add((person, P.nick, Literal(nick)))
