"""Общие правила очистки протоколов и преобразования фактов в RDF.

Основной вход для полного импорта — ``build_graph.py``. Здесь хранятся
согласованные исключения и точечные решения по ID, нормализуются записи,
а ``convert`` добавляет базовые игровые факты в RDFLib Graph. Имя файла
историческое: модуль больше не является только исследовательским пробником.
"""
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from rdflib import Graph, Literal, Namespace, RDF, RDFS, URIRef

ROOT = Path(__file__).resolve().parents[1]
P = Namespace("http://example.org/polemica/")
D = Namespace("https://example.org/polemica/data/")
ROLES = {0: P.DonSeat, 1: P.MafiaSeat, 2: P.CivSeat, 3: P.SheriffSeat}

# Исключения для учебных примеров задаются здесь.
EXCLUDED_GAMES = {}
IGNORED_VOTE_RECORD_DAYS = {}
CANCELLED_VOTING_DAYS = {}
# Партия и день → первый тур, прерванный удалением. Предыдущие туры сохраняем.
CANCELLED_FROM_ROUND = {}
# Ключ: партия, день, тур, голосующий, записанный кандидат. Значение: исправленный кандидат.
VOTE_TARGET_CORRECTIONS = {}
RECONSTRUCTED_END_DAYS = {}
IGNORED_NIGHTS = {}


@dataclass(frozen=True)
class ReviewedStop:
    day: int
    exit_seat: int
    last_completed_round: int | None = None
    exit_type: URIRef = P.Removed
    end_reason: URIRef | None = None
    during_night: bool = False

    @property
    def end_phase(self):
        return ("night" if self.during_night else "day", self.day)

    @property
    def exit_phase(self):
        if self.exit_type == P.Killed and not self.during_night:
            return "night", self.day - 1  # Остановка на утреннем объявлении или завещании.
        return self.end_phase

    def keeps_vote_record(self, day, round_number):
        """В день остановки оставить записи до последнего завершённого тура."""
        if day != self.day:
            return day < self.day
        # None у записи означает подъём. Без завершённых туров день не импортируем.
        return (self.last_completed_round is not None and round_number is not None
                and round_number <= self.last_completed_round)


# Согласованные границы. Значение тура 0 сохраняет только выставления.
REVIEWED_STOPS = {}


def exclusion_reason(game):
    """Вернуть причину исключения из выборки завершённых партий."""
    if game["id"] in EXCLUDED_GAMES:
        return EXCLUDED_GAMES[game["id"]]
    if game.get("result") not in (0, 1):
        return "нет записанного победителя"
    # Партия, остановленная ещё на этапе рассадки и без игровых действий,
    # не даёт событий для графа. Рассадки с удалениями обрабатываются отдельно.
    if (game.get("stage", {}).get("day") == 0
            and not any(game.get(field) for field in ("votes", "shots", "checks"))):
        return "остановка до начала игры"
    return None


def opening_lift_passed(game):
    """Подъём первого дня состоялся при большинстве голосов живого стола."""
    seats = {player["position"] for player in game["players"]}
    yes_voters = {record["voter"] for record in game.get("votes", [])
                  if record["day"] == 1 and "num" not in record and record["candidate"] == 1}
    # На первом дне до подъёма за столом весь состав. При удалении голосование отменяется.
    return len(yes_voters & seats) * 2 > len(seats)


def actual_votes(d):
    """Вернуть записи выставлений и голосований после нормализации протокола."""
    gid = d["id"]
    ignored_days = set(IGNORED_VOTE_RECORD_DAYS.get(gid, ()))
    cancelled_days = CANCELLED_VOTING_DAYS.get(gid, ())
    stop = REVIEWED_STOPS.get(gid)
    # В режиме respeech первый день заканчивается половиной речи игрока №1.
    config = d.get("config", {})
    zero_voting = d.get("zeroVoting", config.get("zeroVoting"))
    if zero_voting == "respeech":
        ignored_days.add(1)
    if zero_voting == "liftOnly" and not opening_lift_passed(d):
        ignored_days.add(1)
    if zero_voting is None and config.get("firstDayVoting") is False:
        ignored_days.add(1)

    # Сначала применяем отмены, остановки и проверенные исправления. Исходный
    # JSON остаётся нетронутым; на выходе только список событий для импорта.
    votes = []
    for record in d.get("votes", []):
        day, round_number = record["day"], record.get("num")
        if day in ignored_days or (day in cancelled_days and round_number != 0):
            continue
        interrupted_round = CANCELLED_FROM_ROUND.get((gid, day))
        if interrupted_round is not None and (round_number is None or round_number >= interrupted_round):
            continue
        if stop and not stop.keeps_vote_record(day, round_number):
            continue
        candidate = record["candidate"]
        key = gid, day, round_number, record["voter"], candidate
        votes.append(dict(record, candidate=VOTE_TARGET_CORRECTIONS.get(key, candidate)))
    # Экспертное правило: единственному выставленному засчитываются все голоса.
    # Нормализуем существующие записи; отсутствующие голоса не придумываем.
    nominees = {}
    for v in votes:
        if v.get("num") == 0:
            nominees.setdefault(v["day"], set()).add(v["candidate"])
    # Переголосование или подъём могут указывать на неполный список выставлений.
    days_with_followup_voting = {v["day"] for v in votes
                                 if "num" not in v or v["num"] > 1}
    for v in votes:
        if (v.get("num") == 1 and v["day"] not in days_with_followup_voting
                and len(nominees.get(v["day"], ())) == 1):
            v["candidate"] = next(iter(nominees[v["day"]]))
    return votes


def actual_night_records(game_record, field):
    """Вернуть ночные записи с исходными индексами в JSON."""
    gid = game_record["id"]
    stop = REVIEWED_STOPS.get(gid)
    ignored_nights = IGNORED_NIGHTS.get(gid, ())
    # Индекс сохраняет устойчивый URI события и позволяет отбросить конкретный
    # выстрел после выбытия, не сдвигая идентификаторы остальных записей.
    for index, record in enumerate(game_record.get(field, [])):
        night = record["night"]
        if night in ignored_nights:
            continue
        # Ночь N следует за днём N. Ночная остановка допускает записи той же ночи.
        if stop and (night > stop.day or (night == stop.day and not stop.during_night)):
            continue
        yield index, record


def convert(g, d, stats, *, votes=None, discarded_shots=()):
    """Добавить базовые сущности онтологии для одной уже отобранной игры.

    Реконструкция хронологии делается вызывающим кодом; здесь JSON-поля
    представляются как партии, места, фазы, номинации, туры и ночные действия.
    """
    gid = d["id"]
    stop = REVIEWED_STOPS.get(gid)
    if votes is None:
        votes = actual_votes(d)
    game = D[f"game/{gid}"]
    g.add((game, RDF.type, P.Game))
    players = {p["position"]: p for p in d["players"]}

    def seat(pos):
        if pos not in players:
            raise ValueError(f"game {gid}: unknown seat {pos}")
        return D[f"game/{gid}/seat/{pos}"]

    def phase(kind, number):
        node = D[f"game/{gid}/{kind}/{number}"]
        g.add((game, P.hasPhase, node))
        g.add((node, RDF.type, P.Day if kind == "day" else P.Night))
        g.add((node, P.number, Literal(number)))
        return node

    # Место за столом существует независимо от того, удалось ли определить
    # аккаунт. Общего Player связываем только по настоящему ID из источника.
    for pos, p in players.items():
        s = seat(pos)
        g.add((s, RDF.type, P.Seat))
        g.add((s, RDF.type, ROLES[p["role"]]))
        g.add((s, P.inGame, game))
        g.add((s, P.slot, Literal(pos)))
        # Ник в этой игре, без функционального :nick у глобального Player.
        g.add((s, RDFS.label, Literal(p["username"])))
        identity = p.get("player")
        uid = identity.get("id") if isinstance(identity, dict) else identity
        if type(uid) is int:
            person = D[f"player/{uid}"]
            g.add((person, RDF.type, P.Player))
            g.add((s, P.player, person))
        else:
            # Неизвестный аккаунт не является сущностью Player. Ник и номер
            # места уже сохранены на Seat и не должны попадать в статистику.
            stats["unresolved_players"] += 1

    if d.get("result") in (0, 1):
        g.add((game, P.winner, P.Red if d["result"] == 0 else P.Black))
    else:
        stats["unknown_result_games"] += 1

    if gid in RECONSTRUCTED_END_DAYS:
        g.add((game, P.endsIn, phase("day", RECONSTRUCTED_END_DAYS[gid])))
        stats["reconstructed_end_games"] += 1
    if stop:
        end_phase = phase(*stop.end_phase)
        exit_seat = seat(stop.exit_seat)
        is_removal = stop.exit_type in (P.Removed, P.RemovedPPK)
        event_kind = "removal" if is_removal else "exit"
        exit_event = D[f"game/{gid}/{event_kind}/{stop.exit_seat}"]
        exit_phase = phase(*stop.exit_phase)
        g.add((exit_event, RDF.type, stop.exit_type))
        g.add((exit_event, P.exitOf, exit_seat))
        g.add((exit_seat, P.exit, exit_event))
        g.add((exit_event, P.inPhase, exit_phase))
        g.add((game, P.endsIn, end_phase))
        if stop.end_reason:
            g.add((game, P.endReason, stop.end_reason))
        stats["games_truncated_at_reviewed_stop"] += 1

    # Выставление и кандидатура в конкретном туре — разные события в онтологии.
    nominations = {}
    for i, v in enumerate(votes):
        if v.get("num") != 0:
            continue
        key = v["day"], v["candidate"]
        if key in nominations:
            raise ValueError(f"game {gid}: repeated nomination {key}")
        n = D[f"game/{gid}/nomination/{i}"]
        nominations[key] = n
        g.add((n, RDF.type, P.Nomination))
        g.add((phase("day", v["day"]), P.hasNomination, n))
        g.add((n, P.nominatedBy, seat(v["voter"])))
        g.add((n, P.candidate, seat(v["candidate"])))

    candidates = set()

    def candidacy(day, num, candidate):
        voting = D[f"game/{gid}/day/{day}/voting/{num}"]
        c = D[f"game/{gid}/day/{day}/voting/{num}/candidate/{candidate}"]
        g.add((phase("day", day), P.hasVoting, voting))
        g.add((voting, RDF.type, P.Voting))
        g.add((voting, P.round, Literal(num)))
        g.add((c, RDF.type, P.Candidacy))
        g.add((c, P.inVoting, voting))
        g.add((voting, P.hasCandidacy, c))
        n = nominations.get((day, candidate))
        if n is not None:
            g.add((c, P.fromNomination, n))
        elif c not in candidates:
            stats["candidacies_without_nomination"] += 1
        candidates.add(c)
        return c

    # В первом туре сохраняем также выставленных с нулём голосов: отсутствие
    # голосов не означает, что кандидат не был выставлен.
    rounds = {(v["day"], v["num"]) for v in votes if v.get("num", 0) > 0}
    for day, candidate in nominations:
        if (day, 1) in rounds:
            candidacy(day, 1, candidate)
    for v in votes:
        if "num" not in v:
            # README не задаёт семантику; ТЗ и значения 0/1 указывают на подъём.
            # Состав попила тут не реконструируем.
            lift = D[f"game/{gid}/day/{v['day']}/lift"]
            g.add((phase("day", v["day"]), P.hasLift, lift))
            g.add((lift, RDF.type, P.Lift))
            if v["candidate"] not in (0, 1):
                raise ValueError(f"game {gid}: unexpected lift value")
            g.add((seat(v["voter"]), P.liftYes if v["candidate"] == 1 else P.liftNo, lift))
        elif v["num"] > 0:
            g.add((seat(v["voter"]), P.votesFor, candidacy(v["day"], v["num"], v["candidate"])))

    # Действия с ночными номерами хранят исходные индексы и привязываются
    # к фазе; проверки могут быть направлены на уже выбывшее место.
    for i, shot in actual_night_records(d, "shots"):
        if i in discarded_shots:
            continue
        node = D[f"game/{gid}/shot/{i}"]
        g.add((node, RDF.type, P.Shot))
        g.add((node, P.inNight, phase("night", shot["night"])))
        g.add((node, P.shooter, seat(shot["shooter"])))
        g.add((node, P.target, seat(shot["victim"])))
    for i, check in actual_night_records(d, "checks"):
        # Цель проверки может уже выбыть из игры.
        node = D[f"game/{gid}/check/{i}"]
        role = check["role"]
        g.add((node, RDF.type, P.DonCheck if role == 0 else P.SheriffCheck))
        g.add((node, P.inNight, phase("night", check["night"])))
        g.add((node, P.target, seat(check["player"])))
        checkers = [pos for pos, p in players.items() if p["role"] == role]
        if len(checkers) == 1:
            g.add((node, P.checker, seat(checkers[0])))
        else:
            stats["ambiguous_checkers"] += 1

