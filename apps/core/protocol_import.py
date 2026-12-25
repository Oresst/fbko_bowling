"""Предпросмотр и атомарное подтверждение протокола."""

from collections import defaultdict
from collections.abc import Callable
from typing import NamedTuple
from uuid import uuid4

from django.core import signing
from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.utils import timezone

from .doubles import calculate_doubles, read_doubles
from .models import (
    Division, DivisionCode, Game, Grade, Member, Outcome, Protocol, Sportsman, Stage, StageCode, StageResult,
    Tournament, TournamentType,
)
from .protocol_scores import PLAYOFFS, DivisionResults, Entry, Player, Side
from .singles import calculate_singles, read_singles
from .sportsman_matching import SportsmanName, preview_sportsmen

PREVIEW_SALT = 'panel.protocol.v2'


class ImportFormat(NamedTuple):
    read: Callable
    calculate: Callable


IMPORT_FORMATS = {
    TournamentType.SINGLES: ImportFormat(read_singles, calculate_singles),
    TournamentType.DOUBLES: ImportFormat(read_doubles, calculate_doubles),
}


def _match(divisions):
    players = [p for division in divisions for entry in division.entries for p in entry.players]
    names = preview_sportsmen(p.name for p in players)
    # Решения по похожим именам действуют только для показанных кандидатов.
    snapshot = [
        [names.existing.get(p.name), [
            [c.sportsman_id, c.name.first_name, c.name.last_name]
            for c in names.review.get(p.name, [])
        ]] for p in players
    ]
    return players, names, snapshot


def protocol_version(protocol):
    # При повторном импорте меняются оба зачёта, даже если название осталось прежним.
    state = (
        protocol.pk, protocol.title, str(protocol.tournament_type), protocol.tournament_id,
        protocol.tournament.updated_at if protocol.tournament_id else None,
        tuple(protocol.divisions.values_list('pk', flat=True)),
    )
    return signing.Signer(salt='panel.protocol_version').signature(str(state))


def preview_import(data, title, user, *, tournament_type=TournamentType.SINGLES, protocol=None):
    divisions = IMPORT_FORMATS[tournament_type].calculate(data)
    players, names, snapshot = _match(divisions)
    payload = {
        'id': uuid4().hex, 'user': user.pk, 'title': title, 'type': tournament_type, 'data': data, 'snapshot': snapshot,
    }
    if protocol:
        payload['edit'] = {
            'pk': protocol.pk, 'tournament': protocol.tournament_id, 'version': protocol_version(protocol),
        }
    token = signing.dumps(payload, salt=PREVIEW_SALT, compress=True)
    return {
        'divisions': divisions, 'token': token,
        'new_players': [p for p in players if p.name not in names.existing],
        'reviews': list(names.review.items()),
    }


def _save_division(protocol, group, athletes):
    division = Division.objects.create(protocol=protocol, div=group.code)
    members = Member.objects.bulk_create([
        Member(division=division, sportsman=athletes[p.name], result_no=entry.number, slot=slot, grade=p.grade)
        for entry in group.entries for slot, p in enumerate(entry.players, 1)
    ])
    by_slot = {(m.result_no, m.slot): m for m in members}
    qualification = Stage.objects.create(division=division, code=StageCode.QUALIFICATION)
    results = StageResult.objects.bulk_create([
        StageResult(stage=qualification, result_no=entry.number, official_total=entry.total)
        for entry in group.entries
    ])
    games = [
        Game(stage_result=result, member=by_slot[entry.number, slot], game_no=n, pins=pins)
        for entry, result in zip(group.entries, results, strict=True)
        for slot, player in enumerate(entry.players, 1) for n, pins in enumerate(player.games, 1)
    ]
    for code, matches in group.stages.items():
        stage = Stage.objects.create(division=division, code=code)
        results = StageResult.objects.bulk_create([
            StageResult(
                stage=stage, result_no=side.entry.number, match_no=n, side=i,
                outcome=Outcome.WON if side.won else Outcome.LOST, official_total=side.pins, rolof=side.rolof,
            )
            for n, match in enumerate(matches, 1) for i, side in enumerate(match, 1)
        ])
        for result in results:
            side = matches[result.match_no-1][result.side-1]
            games.extend(
                Game(stage_result=result, member=by_slot[result.result_no, slot], game_no=1, pins=pins)
                for slot, pins in enumerate(side.scores, 1)
            )
    Game.objects.bulk_create(games)
    StageResult.set_final_places(division, {entry.number: entry.place for entry in group.entries})


@transaction.atomic
def confirm_import(token, user, decisions):
    try:
        payload = signing.loads(token, salt=PREVIEW_SALT, max_age=3600)
    except signing.BadSignature as error:
        raise ValidationError('Предпросмотр устарел или изменён. Проверьте файл ещё раз.') from error
    if payload['user'] != user.pk:
        raise ValidationError('Загрузите файл под своей учётной записью.')
    protocol = None
    if edit := payload.get('edit'):
        # Порядок блокировок совпадает с редактором турнира.
        if edit['tournament']:
            Tournament.objects.select_for_update().get(pk=edit['tournament'])
        protocol = Protocol.objects.select_for_update().filter(pk=edit['pk']).first()
        if not protocol or protocol_version(protocol) != edit['version']:
            raise ValidationError('Протокол или турнир изменился. Проверьте файл ещё раз.')
    divisions = IMPORT_FORMATS[payload['type']].calculate(payload['data'])
    # В справочнике нет уникального ограничения на нормализованное имя.
    # Сериализуем записи, в том числе создание отсутствующих пока спортсменов.
    with connection.cursor() as cursor:
        cursor.execute('LOCK TABLE sportsmen IN SHARE ROW EXCLUSIVE MODE')
    if not protocol:
        saved = Protocol.objects.filter(import_id=payload['id']).first()
        if saved:
            return saved
    players, names, snapshot = _match(divisions)
    if snapshot != payload['snapshot']:
        raise ValidationError('Справочник спортсменов изменился. Проверьте файл ещё раз.')
    new = names.confirmed_new({name: decisions.get(f'review_{i}') for i, name in enumerate(names.review)})
    grades = {p.name: p.grade for p in players}
    existing = Sportsman.objects.in_bulk(names.existing.values())
    athletes = {name: existing[pk] for name, pk in names.existing.items()}
    changed = []
    for name, athlete in athletes.items():
        if athlete.grade < grades[name]:
            athlete.grade = grades[name]
            athlete.updated_at = timezone.now()
            changed.append(athlete)
    Sportsman.objects.bulk_update(changed, ['grade', 'updated_at'])
    created = Sportsman.objects.bulk_create([
        Sportsman(first_name=n.first_name, last_name=n.last_name, gender=n.gender, grade=grades[n])
        for n in new
    ])
    athletes.update(zip(new, created, strict=True))
    if protocol:
        protocol.divisions.all().delete()
    else:
        protocol = Protocol(import_id=payload['id'], created_by=user)
    protocol.title = payload['title']
    protocol.tournament_type = payload['type']
    protocol.save()
    for group in divisions:
        _save_division(protocol, group, athletes)
    return protocol


def _saved_group(division, size):
    # Старые протоколы с одними суммами без индивидуальных игр показываем в общих таблицах.
    members = defaultdict(list)
    for member in sorted(division.members.all(), key=lambda m: m.slot):
        members[member.result_no].append(member)
    stages = {s.code: s for s in division.stages.all()}
    if StageCode.QUALIFICATION not in stages:
        return None
    entries = {}
    for result in stages[StageCode.QUALIFICATION].results.all():
        lineup = members[result.result_no]
        if len(lineup) != size:
            return None
        games = defaultdict(list)
        for game in sorted(result.games.all(), key=lambda g: g.game_no):
            games[game.member_id].append(game.pins)
        players = []
        for member in lineup:
            if len(games[member.pk]) != 6:
                return None
            person = member.sportsman
            players.append(Player(
                SportsmanName(person.first_name, person.last_name, person.gender),
                Grade(member.grade), games[member.pk], sportsman_id=person.pk,
            ))
        entries[result.result_no] = Entry(result.result_no, players, result.final_place)

    playoffs = {}
    for code in PLAYOFFS:
        if code not in stages:
            continue
        sides = []
        results = stages[code].results.all()
        if len(results) != 2 * PLAYOFFS[code][1]:
            return None
        for result in sorted(results, key=lambda r: (r.match_no, r.side)):
            entry = entries.get(result.result_no)
            if entry is None:
                return None
            games = {g.member_id: g.pins for g in result.games.all()}
            lineup = members[result.result_no]
            if size == 1:
                scores = [result.official_total]
            elif any(m.pk not in games for m in lineup):
                return None
            else:
                scores = [games[m.pk] for m in lineup]
            if result.final_place:
                entry.place = result.final_place
            sides.append(Side(entry, scores, result.rolof, result.outcome == Outcome.WON))
        playoffs[code] = list(zip(sides[::2], sides[1::2], strict=True))
    ranked = sorted(entries.values(), key=lambda e: e.ranking_key, reverse=True)
    return DivisionResults(DivisionCode(division.div), ranked, playoffs)


def saved_divisions(protocol):
    """Читаем сыгранные матчи и места из базы без повторного импорта."""
    if protocol.tournament_type not in IMPORT_FORMATS:
        return []
    groups = []
    for division in protocol.divisions.prefetch_related('members__sportsman', 'stages__results__games'):
        group = _saved_group(division, protocol.team_size)
        if group is not None:
            groups.append(group)
    return groups
