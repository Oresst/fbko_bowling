"""Предпросмотр и атомарное подтверждение личного протокола."""

from uuid import uuid4

from django.core import signing
from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.utils import timezone

from .models import (
    Division, DivisionCode, Game, Grade, Member, Outcome, Protocol, Sportsman, Stage, StageCode, StageResult,
    Tournament, TournamentType,
)
from .singles import PLAYOFFS, Player, Side, SinglesDivision, calculate_singles
from .sportsman_matching import SportsmanName, preview_sportsmen

PREVIEW_SALT = 'panel.singles.v1'


def _match(divisions):
    players = [p for division in divisions for p in division.players]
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


def preview_import(data, title, user, *, protocol=None):
    divisions = calculate_singles(data)
    players, names, snapshot = _match(divisions)
    payload = {
        'id': uuid4().hex, 'user': user.pk, 'title': title, 'data': data, 'snapshot': snapshot,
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
        Member(division=division, sportsman=athletes[p.name], result_no=p.number, slot=1, grade=p.grade)
        for p in group.players
    ])
    by_number = {member.result_no: member for member in members}
    qualification = Stage.objects.create(division=division, code=StageCode.QUALIFICATION)
    results = StageResult.objects.bulk_create([
        StageResult(stage=qualification, result_no=p.number, official_total=p.total)
        for p in group.players
    ])
    games = [
        Game(stage_result=result, member=by_number[p.number], game_no=n, pins=pins)
        for p, result in zip(group.players, results, strict=True) for n, pins in enumerate(p.games, 1)
    ]
    for code, matches in group.stages.items():
        stage = Stage.objects.create(division=division, code=code)
        results = StageResult.objects.bulk_create([
            StageResult(
                stage=stage, result_no=side.player.number, match_no=n, side=i,
                outcome=Outcome.WON if side.won else Outcome.LOST, official_total=side.pins, rolof=side.rolof,
            )
            for n, match in enumerate(matches, 1) for i, side in enumerate(match, 1)
        ])
        games.extend(Game(stage_result=r, member=by_number[r.result_no], game_no=1, pins=r.official_total)
                     for r in results)
    Game.objects.bulk_create(games)
    StageResult.set_final_places(division, {p.number: p.place for p in group.players})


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
    divisions = calculate_singles(payload['data'])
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
    protocol.tournament_type = TournamentType.SINGLES
    protocol.save()
    for group in divisions:
        _save_division(protocol, group, athletes)
    return protocol


def saved_divisions(protocol):
    """Читаем сыгранные матчи и места из базы без повторного импорта."""
    if protocol.tournament_type != TournamentType.SINGLES:
        return []
    groups = []
    for division in protocol.divisions.prefetch_related('members__sportsman', 'stages__results__games'):
        members = {m.result_no: m for m in division.members.all()}
        stages = {s.code: s for s in division.stages.all()}
        if StageCode.QUALIFICATION not in stages:
            continue
        qualification = stages[StageCode.QUALIFICATION].results.all()
        # В старых записях может быть только итоговая сумма без состава и отдельных игр.
        if any(r.result_no not in members or len(r.games.all()) != 6 for r in qualification):
            continue
        players = {}
        for result in qualification:
            member = members[result.result_no]
            person = member.sportsman
            players[result.result_no] = Player(
                result.result_no, SportsmanName(person.first_name, person.last_name, person.gender),
                Grade(member.grade), [g.pins for g in sorted(result.games.all(), key=lambda g: g.game_no)],
                result.final_place, sportsman_id=person.pk,
            )
        playoffs = {}
        for code in PLAYOFFS:
            if code not in stages:
                continue
            sides = []
            for result in sorted(stages[code].results.all(), key=lambda r: (r.match_no, r.side)):
                player = players[result.result_no]
                if result.final_place:
                    player.place = result.final_place
                sides.append(Side(player, result.official_total, result.rolof, result.outcome == Outcome.WON))
            playoffs[code] = list(zip(sides[::2], sides[1::2], strict=True))
        ranked = sorted(players.values(), key=lambda p: (p.total, p.games[::-1]), reverse=True)
        groups.append(SinglesDivision(DivisionCode(division.div), ranked, playoffs))
    return groups
